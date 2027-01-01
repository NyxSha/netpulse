"""Active DNS benchmark with NXDOMAIN hijack, DNSSEC, and DoH probes."""

from __future__ import annotations

import ipaddress
import json
import os
import random
import re
import secrets
import socket
import struct
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from netpulse.checks._system import IS_MACOS, IS_WINDOWS, USER_AGENT, is_termux, run_command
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

_DOH_URL = "https://cloudflare-dns.com/dns-query"
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_DNS_HEADER_RE = re.compile(r"(?:dns\s+servers|dns\s*服务器|dns\s+sunucuları)", re.IGNORECASE)


def _run_cmd(args: list[str], timeout: float = 8.0) -> str:
    try:
        _, out, _ = run_command(args, timeout=timeout)
        return out
    except (OSError, subprocess.SubprocessError):
        return ""


def _is_valid_ipv4(value: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(value.strip())
    except ValueError:
        return False
    return not addr.is_unspecified


def build_dns_query(
    domain: str,
    tx_id: int | None = None,
    *,
    dnssec_ad: bool = False,
) -> tuple[int, bytes]:
    """Build a raw UDP DNS standard A-record query packet.

    Returns ``(tx_id, packet_bytes)``.
    """
    cleaned = domain.strip().strip(".")
    if not cleaned:
        raise ValueError("domain must not be empty")
    labels = cleaned.split(".")
    if any(not lbl or len(lbl) > 63 for lbl in labels):
        raise ValueError(f"invalid domain name: {domain!r}")

    qid = random.randint(0, 0xFFFF) if tx_id is None else (int(tx_id) & 0xFFFF)
    flags = 0x0120 if dnssec_ad else 0x0100
    header = struct.pack("!HHHHHH", qid, flags, 1, 0, 0, 0)
    qname = b"".join(bytes([len(lbl)]) + lbl.encode("ascii") for lbl in labels) + b"\x00"
    question = qname + struct.pack("!HH", 1, 1)  # QTYPE=A, QCLASS=IN
    return qid, header + question


def parse_dns_header(data: bytes, expected_tx_id: int) -> dict[str, Any] | None:
    """Parse a DNS response header matching `expected_tx_id`."""
    if len(data) < 12:
        return None
    tx_id, flags, _qdcount, ancount, _nscount, _arcount = struct.unpack("!HHHHHH", data[:12])
    if tx_id != (expected_tx_id & 0xFFFF):
        return None
    if not (flags & 0x8000):
        return None
    return {
        "rcode": flags & 0x000F,
        "ancount": ancount,
        "ad": bool(flags & 0x0020),
    }


def parse_dns_response(data: bytes, expected_tx_id: int) -> bool:
    """Validate that `data` is a NOERROR DNS response matching `expected_tx_id`."""
    hdr = parse_dns_header(data, expected_tx_id)
    return hdr is not None and hdr["rcode"] == 0


def _dedupe_ips(ips: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw_ip in ips:
        ip = raw_ip.strip()
        if ip and ip not in seen and _is_valid_ipv4(ip):
            seen.add(ip)
            result.append(ip)
    return result


def parse_scutil_dns(output: str) -> list[str]:
    """Parse macOS `scutil --dns` output and return deduplicated IPv4 resolver addresses."""
    found: list[str] = []
    for line in output.splitlines():
        m = re.search(r"nameserver\[\d+\]\s*:\s*((?:\d{1,3}\.){3}\d{1,3})", line)
        if m:
            found.append(m.group(1))
    return _dedupe_ips(found)


def parse_resolvectl_dns(output: str) -> list[str]:
    """Parse Linux `resolvectl status` output to extract real upstream DNS IPs."""
    found: list[str] = []
    in_dns_block = False
    for line in output.splitlines():
        if re.search(r"(?:Current\s+DNS\s+Server|DNS\s+Servers)\s*:", line, re.IGNORECASE):
            in_dns_block = True
            found.extend(_IPV4_RE.findall(line.split(":", 1)[1]))
            continue
        if in_dns_block:
            if ":" in line or not line.strip():
                in_dns_block = False
                continue
            found.extend(_IPV4_RE.findall(line))
    return _dedupe_ips(found)


def _read_resolv_conf(path: Path) -> list[str]:
    if not path.is_file():
        return []
    try:
        found: list[str] = []
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if stripped.startswith("nameserver"):
                parts = stripped.split()
                if len(parts) >= 2:
                    found.append(parts[1])
        return _dedupe_ips(found)
    except OSError:
        return []


def get_system_dns() -> list[str]:
    """Return configured IPv4 system DNS servers across Windows, Linux, macOS, and Termux."""
    if not IS_WINDOWS:
        if IS_MACOS:
            sc_out = _run_cmd(["scutil", "--dns"], timeout=5.0)
            ips = parse_scutil_dns(sc_out)
            if ips:
                return ips
            return _read_resolv_conf(Path("/etc/resolv.conf"))

        if is_termux():
            prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
            candidates: list[str] = []
            for p in (Path(prefix) / "etc" / "resolv.conf", Path("/etc/resolv.conf")):
                candidates.extend(_read_resolv_conf(p))
            for prop in ("net.dns1", "net.dns2", "dhcp.wlan0.dns1", "dhcp.wlan0.dns2"):
                val = _run_cmd(["getprop", prop], timeout=3.0).strip()
                if val:
                    candidates.append(val)
            return _dedupe_ips(candidates)

        # Linux: read resolv.conf, but bypass local loopback stubs (127.0.0.53) if upstream exists
        resolv_ips = _read_resolv_conf(Path("/etc/resolv.conf"))
        real_resolv = [ip for ip in resolv_ips if not ip.startswith("127.")]
        if real_resolv:
            return real_resolv

        rc_out = _run_cmd(["resolvectl", "status"], timeout=5.0)
        rc_ips = [ip for ip in parse_resolvectl_dns(rc_out) if not ip.startswith("127.")]
        if rc_ips:
            return rc_ips

        nm_out = _run_cmd(["nmcli", "-t", "-f", "IP4.DNS", "dev", "show"], timeout=5.0)
        if nm_out:
            nm_ips = [ip for ip in _dedupe_ips(_IPV4_RE.findall(nm_out)) if not ip.startswith("127.")]
            if nm_ips:
                return nm_ips

        return resolv_ips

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

    # Fallback: ipconfig /all (handles EN, ZH, and TR labels)
    ipconfig_out = _run_cmd(["ipconfig", "/all"], timeout=8.0)
    if ipconfig_out:
        found = []
        in_dns_block = False
        for line in ipconfig_out.splitlines():
            if _DNS_HEADER_RE.search(line):
                in_dns_block = True
                found.extend(_IPV4_RE.findall(line))
                continue
            if in_dns_block:
                if not line.strip() or ":" in line:
                    in_dns_block = False
                    continue
                found.extend(_IPV4_RE.findall(line))
        return _dedupe_ips(found)

    return []


def _query_udp_dns_raw(
    server_ip: str,
    domain: str,
    timeout: float = 2.0,
    *,
    dnssec_ad: bool = False,
) -> tuple[float | None, dict[str, Any] | None]:
    tx_id, packet = build_dns_query(domain, dnssec_ad=dnssec_ad)
    deadline = time.perf_counter() + timeout
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        t0 = time.perf_counter()
        sock.sendto(packet, (server_ip, 53))
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                return None, None
            sock.settimeout(remaining)
            try:
                data, _addr = sock.recvfrom(2048)
            except (socket.timeout, OSError):
                return None, None
            hdr = parse_dns_header(data, tx_id)
            if hdr is not None:
                return (time.perf_counter() - t0) * 1000.0, hdr
    except OSError:
        return None, None
    finally:
        sock.close()


def _query_udp_dns(server_ip: str, domain: str, timeout: float = 2.0) -> float | None:
    rtt, hdr = _query_udp_dns_raw(server_ip, domain, timeout=timeout)
    if hdr is not None and hdr["rcode"] == 0:
        return rtt
    return None


def _probe_nxdomain_hijack(server_ip: str) -> bool | None:
    """Return True if resolver falsely answers A records for a random non-existent domain."""
    fake_domain = f"np-{secrets.token_hex(8)}.invalid"
    _rtt, hdr = _query_udp_dns_raw(server_ip, fake_domain, timeout=1.5)
    if hdr is None:
        return None
    if hdr["rcode"] == 0 and hdr["ancount"] > 0:
        return True
    fake_com = f"np-{secrets.token_hex(10)}-nohost.com"
    _rtt2, hdr2 = _query_udp_dns_raw(server_ip, fake_com, timeout=1.5)
    if hdr2 is not None and hdr2["rcode"] == 0 and hdr2["ancount"] > 0:
        return True
    return False


def _probe_dnssec(server_ip: str) -> bool | None:
    """Return True if resolver sets the AD (Authenticated Data) flag on a signed domain."""
    _rtt, hdr = _query_udp_dns_raw(server_ip, "cloudflare.com", timeout=1.8, dnssec_ad=True)
    if hdr is None:
        return None
    return bool(hdr["ad"])


def _probe_doh_ms(domain: str = "cloudflare.com", timeout: float = 2.5) -> float | None:
    """Benchmark Cloudflare DNS-over-HTTPS (DoH) RFC 8484 wire query RTT in ms."""
    tx_id, packet = build_dns_query(domain)
    req = urllib.request.Request(
        _DOH_URL,
        data=packet,
        method="POST",
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/dns-message",
            "Accept": "application/dns-message",
        },
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(2048)
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if parse_dns_response(data, tx_id):
        return round((time.perf_counter() - t0) * 1000.0, 1)
    return None


def run_dns_bench(
    servers: list[tuple[str, str]] | None = None,
    domains: list[str] | None = None,
) -> CheckResult:
    """Benchmark system DNS against public resolvers plus hijack, DNSSEC, and DoH checks."""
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
            rtt = _query_udp_dns(ip, domain, timeout=1.6)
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

    results.sort(
        key=lambda r: (r["avg_ms"] is None, r["avg_ms"] if r["avg_ms"] is not None else float("inf"))
    )

    fastest = next((r for r in results if r["avg_ms"] is not None), None)
    fastest_label = fastest["label"] if fastest else None
    fastest_ip = fastest["ip"] if fastest else None
    fastest_ms = fastest["avg_ms"] if fastest else None
    sys_row = next((r for r in results if r["is_system"]), None)

    probe_ip = system_dns or fastest_ip
    nxdomain_hijacked = _probe_nxdomain_hijack(probe_ip) if probe_ip else None
    dnssec_validated = _probe_dnssec(probe_ip) if probe_ip else None
    doh_ms = _probe_doh_ms()

    details = [
        f"{r['label']} ({r['ip']}){' [system]' if r['is_system'] else ''}: "
        + (
            f"avg {r['avg_ms']:.1f} ms (min {r['min_ms']:.1f}, max {r['max_ms']:.1f}, failures {r['failures']})"
            if r["avg_ms"] is not None
            else f"failed ({r['failures']}/{len(target_domains)} timeouts)"
        )
        for r in results
    ]
    if nxdomain_hijacked is True:
        details.append("WARNING: NXDOMAIN hijacking detected (resolver returned A records for non-existent domains).")
    elif nxdomain_hijacked is False:
        details.append("NXDOMAIN hijack check: clean.")
    if dnssec_validated is True:
        details.append("DNSSEC validation: supported (AD flag returned).")
    elif dnssec_validated is False:
        details.append("DNSSEC validation: not signaled by resolver.")
    if doh_ms is not None:
        details.append(f"Encrypted DoH (Cloudflare HTTPS): {doh_ms:.1f} ms.")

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
        if nxdomain_hijacked is True:
            status = "warn"
            summary += "; NXDOMAIN hijacking detected!"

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
            "nxdomain_hijacked": nxdomain_hijacked,
            "dnssec_validated": dnssec_validated,
            "doh_ms": doh_ms,
        },
        duration_ms=duration_ms,
        details=details,
    )
