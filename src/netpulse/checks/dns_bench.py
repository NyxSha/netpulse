"""Active DNS benchmark check using raw UDP A-record queries."""

from __future__ import annotations

import ipaddress
import json
import locale
import random
import re
import socket
import struct
import subprocess
import time
from typing import Any

from netpulse.models import CheckResult

DEFAULT_PUBLIC_SERVERS: list[tuple[str, str]] = [
    ("Cloudflare", "1.1.1.1"),
    ("Google", "8.8.8.8"),
    ("Quad9", "9.9.9.9"),
    ("AdGuard", "94.140.14.14"),
]

DEFAULT_DOMAINS: list[str] = [
    "google.com",
    "github.com",
    "wikipedia.org",
    "cloudflare.com",
    "mozilla.org",
]

_ENCODINGS = tuple(dict.fromkeys(("utf-8", locale.getpreferredencoding(False) or "utf-8", "gb18030", "cp437")))
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_DNS_HEADER_RE = re.compile(r"(?:dns\s+servers|dns\s*服务器)", re.IGNORECASE)


def _decode_output(raw: bytes | str | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    for enc in _ENCODINGS:
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _run_cmd(args: list[str], timeout: float = 8.0) -> str:
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            timeout=timeout,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return _decode_output(proc.stdout)


def _is_valid_ipv4(value: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(value.strip())
    except ValueError:
        return False
    return not addr.is_unspecified


def build_dns_query(domain: str, tx_id: int | None = None) -> tuple[int, bytes]:
    """Build a raw UDP DNS standard A-record query packet.

    Returns ``(tx_id, packet_bytes)``.
    """
    cleaned = domain.strip().strip(".")
    if not cleaned:
        raise ValueError("domain must not be empty")

    if tx_id is None:
        tx_id = random.randint(0, 0xFFFF)
    else:
        tx_id &= 0xFFFF

    # Flags: 0x0100 = standard query, recursion desired (RD=1).
    header = struct.pack("!HHHHHH", tx_id, 0x0100, 1, 0, 0, 0)

    qname = bytearray()
    for label in cleaned.split("."):
        if not label:
            raise ValueError(f"invalid empty label in domain: {domain!r}")
        try:
            encoded = label.encode("idna")
        except UnicodeError:
            encoded = label.encode("ascii", errors="ignore")
        if not encoded or len(encoded) > 63:
            raise ValueError(f"invalid DNS label length in domain: {domain!r}")
        qname.append(len(encoded))
        qname.extend(encoded)
    qname.append(0)

    question = bytes(qname) + struct.pack("!HH", 1, 1)  # QTYPE=A, QCLASS=IN
    return tx_id, header + question


def parse_dns_response(data: bytes, expected_tx_id: int) -> bool:
    """Validate that ``data`` is a successful DNS response matching ``expected_tx_id``."""
    if len(data) < 12:
        return False
    tx_id, flags, _qdcount, _ancount, _nscount, _arcount = struct.unpack("!HHHHHH", data[:12])
    if tx_id != (expected_tx_id & 0xFFFF):
        return False
    is_response = bool(flags & 0x8000)
    rcode = flags & 0x000F
    return is_response and rcode == 0


def _dedupe_ips(ips: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw_ip in ips:
        ip = raw_ip.strip()
        if ip and ip not in seen and _is_valid_ipv4(ip):
            seen.add(ip)
            result.append(ip)
    return result


def get_system_dns() -> list[str]:
    """Return configured IPv4 system DNS servers, preferring active Wi-Fi/default route."""
    ps_script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$ips = @();"
        "$route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' | "
        "Sort-Object RouteMetric, InterfaceMetric | Select-Object -First 1;"
        "if ($route) { "
        "$ips = @(Get-DnsClientServerAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 | "
        "Select-Object -ExpandProperty ServerAddresses) "
        "};"
        "if (-not $ips -or $ips.Count -eq 0) { "
        "$wifi = Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and "
        "($_.Name -match 'Wi-?Fi|Wireless' -or $_.InterfaceDescription -match 'Wi-?Fi|Wireless') } | "
        "Select-Object -First 1;"
        "if ($wifi) { "
        "$ips = @(Get-DnsClientServerAddress -InterfaceIndex $wifi.ifIndex -AddressFamily IPv4 | "
        "Select-Object -ExpandProperty ServerAddresses) "
        "} };"
        "if (-not $ips -or $ips.Count -eq 0) { "
        "$ips = @((Get-DnsClientServerAddress -AddressFamily IPv4 | "
        "Where-Object { $_.ServerAddresses.Count -gt 0 } | Select-Object -First 1).ServerAddresses) "
        "};"
        "$ips | ConvertTo-Json -Compress"
    )
    out = _run_cmd(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        timeout=15.0,
    ).strip()
    if out:
        try:
            parsed = json.loads(out)
            if isinstance(parsed, str):
                ips = _dedupe_ips([parsed])
                if ips:
                    return ips
            elif isinstance(parsed, list):
                ips = _dedupe_ips([str(x) for x in parsed if x])
                if ips:
                    return ips
        except json.JSONDecodeError:
            ips = _dedupe_ips(_IPV4_RE.findall(out))
            if ips:
                return ips

    # Fallback: ipconfig /all (handles EN and TR labels)
    ipconfig_out = _run_cmd(["ipconfig", "/all"], timeout=8.0)
    if ipconfig_out:
        found: list[str] = []
        in_dns_block = False
        for line in ipconfig_out.splitlines():
            if _DNS_HEADER_RE.search(line):
                in_dns_block = True
                found.extend(_IPV4_RE.findall(line))
                continue
            if in_dns_block:
                if not line.strip():
                    in_dns_block = False
                    continue
                if ":" in line:
                    in_dns_block = False
                    continue
                found.extend(_IPV4_RE.findall(line))
        return _dedupe_ips(found)

    return []


def _query_udp_dns(server_ip: str, domain: str, timeout: float = 2.0) -> float | None:
    tx_id, packet = build_dns_query(domain)
    deadline = time.perf_counter() + timeout
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        t0 = time.perf_counter()
        sock.sendto(packet, (server_ip, 53))
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                return None
            sock.settimeout(remaining)
            try:
                data, _addr = sock.recvfrom(2048)
            except (socket.timeout, OSError):
                return None
            if parse_dns_response(data, tx_id):
                return (time.perf_counter() - t0) * 1000.0
    except OSError:
        return None
    finally:
        sock.close()


def run_dns_bench(
    servers: list[tuple[str, str]] | None = None,
    domains: list[str] | None = None,
) -> CheckResult:
    """Benchmark system DNS against public resolvers using raw UDP A-record queries."""
    t_start = time.perf_counter()
    target_domains = list(domains) if domains else list(DEFAULT_DOMAINS)

    system_dns_list = get_system_dns()
    system_dns = system_dns_list[0] if system_dns_list else None

    server_entries: list[tuple[str, str, bool]] = []
    if servers is None:
        matched_system = False
        for label, ip in DEFAULT_PUBLIC_SERVERS:
            is_sys = bool(system_dns and ip == system_dns)
            if is_sys:
                matched_system = True
            server_entries.append((label, ip, is_sys))
        if system_dns and not matched_system:
            server_entries.insert(0, ("System DNS", system_dns, True))
    else:
        for label, ip in servers:
            is_sys = bool(system_dns and ip == system_dns)
            server_entries.append((label, ip, is_sys))

    results: list[dict[str, Any]] = []
    for label, ip, is_sys in server_entries:
        samples: list[float] = []
        failures = 0
        for domain in target_domains:
            rtt = _query_udp_dns(ip, domain, timeout=2.0)
            if rtt is None:
                failures += 1
            else:
                samples.append(rtt)

        if samples:
            avg_ms = round(sum(samples) / len(samples), 1)
            min_ms = round(min(samples), 1)
            max_ms = round(max(samples), 1)
        else:
            avg_ms = None
            min_ms = None
            max_ms = None

        results.append(
            {
                "label": label,
                "ip": ip,
                "avg_ms": avg_ms,
                "min_ms": min_ms,
                "max_ms": max_ms,
                "failures": failures,
                "is_system": is_sys,
            }
        )

    results.sort(key=lambda r: (r["avg_ms"] is None, r["avg_ms"] if r["avg_ms"] is not None else float("inf")))

    fastest = next((r for r in results if r["avg_ms"] is not None), None)
    fastest_label = fastest["label"] if fastest else None
    fastest_ip = fastest["ip"] if fastest else None
    fastest_ms = fastest["avg_ms"] if fastest else None

    sys_row = next((r for r in results if r["is_system"]), None)
    details = [
        f"{r['label']} ({r['ip']}){' [system]' if r['is_system'] else ''}: "
        + (
            f"avg {r['avg_ms']:.1f} ms (min {r['min_ms']:.1f}, max {r['max_ms']:.1f}, failures {r['failures']})"
            if r["avg_ms"] is not None
            else f"failed ({r['failures']}/{len(target_domains)} timeouts)"
        )
        for r in results
    ]

    if fastest is None:
        status = "fail"
        summary = "All DNS servers failed to respond to UDP queries."
    else:
        status = "ok"
        summary = f"Fastest DNS: {fastest_label} ({fastest_ip}) at {fastest_ms:.1f} ms avg"
        if sys_row is not None:
            if sys_row["avg_ms"] is None:
                status = "warn"
                summary += f"; System DNS ({sys_row['ip']}) failed."
            else:
                delta = sys_row["avg_ms"] - fastest_ms
                if delta >= 25.0:
                    status = "warn"
                    summary += f"; System DNS ({sys_row['ip']}) is {delta:.1f} ms slower."
                elif sys_row["failures"] >= 2:
                    status = "warn"
                    summary += f"; System DNS ({sys_row['ip']}) had {sys_row['failures']} failures."

    duration_ms = int((time.perf_counter() - t_start) * 1000)
    return CheckResult(
        id="dns_bench",
        name="DNS Benchmark",
        status=status,
        summary=summary,
        metrics={
            "system_dns": system_dns,
            "results": results,
            "fastest_label": fastest_label,
            "fastest_ip": fastest_ip,
            "fastest_ms": fastest_ms,
        },
        duration_ms=duration_ms,
        details=details,
    )
