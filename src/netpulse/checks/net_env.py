"""Dual-stack IPv6 readiness, CGNAT / Double-NAT detection, and Path MTU discovery."""

from __future__ import annotations

import ipaddress
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from netpulse.checks._system import IS_MACOS, IS_WINDOWS, run_command
from netpulse.checks.speed_test import fetch_cloudflare_trace
from netpulse.checks.traceroute import classify_ip_scope, parse_traceroute
from netpulse.models import CheckResult

_CGNAT_NET = ipaddress.IPv4Network("100.64.0.0/10")
_MTU_PAYLOADS = (1472, 1464, 1452, 1420, 1372)  # MTU = payload + 28 bytes (IPv4 + ICMP)
_FRAG_MARKERS = (
    "needs to be fragmented",
    "packet needs to be fragmented",
    "df set",
    "frag needed",
    "message too long",
    "需要拆分数据包",
    "parçalanması gerekiyor",
)


def _tcp_connect_rtt_ms(host: str, port: int, family: socket.AddressFamily, timeout: float = 2.0) -> float | None:
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    t0 = time.perf_counter()
    try:
        sock.connect((host, port))
        return round((time.perf_counter() - t0) * 1000.0, 1)
    except OSError:
        return None
    finally:
        sock.close()


def _detect_local_ipv4() -> str | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("1.1.1.1", 80))
        ip = sock.getsockname()[0]
        return str(ip) if ip else None
    except OSError:
        return None
    finally:
        sock.close()


def _short_hops(target: str = "1.1.1.1") -> list[dict[str, Any]]:
    cmds = (
        [["tracert", "-d", "-h", "3", "-w", "700", target]]
        if IS_WINDOWS
        else [
            ["traceroute", "-n", "-m", "3", "-w", "1", "-q", "1", target],
            ["tracepath", "-n", "-m", "3", target],
        ]
    )
    for cmd in cmds:
        try:
            _, out, err = run_command(cmd, timeout=7.0)
            text = out if out.strip() else err
            hops = parse_traceroute(text)
            if hops:
                return hops
        except (OSError, subprocess.SubprocessError):
            continue
    return []


def analyze_nat(
    local_ip: str | None,
    public_ip: str | None,
    hops: list[dict[str, Any]],
) -> dict[str, Any]:
    """Infer NAT topology (Public IP / Standard NAT / CGNAT / Double NAT) from IP & first 3 hops."""
    cgnat = False
    if local_ip:
        try:
            if ipaddress.IPv4Address(local_ip) in _CGNAT_NET:
                cgnat = True
        except ValueError:
            pass

    early_private_or_cgnat: set[str] = set()
    for hop in hops:
        hop_num = hop.get("hop", 99)
        if not isinstance(hop_num, int) or hop_num > 3:
            continue
        ip_str = hop.get("ip")
        if not ip_str:
            continue
        scope = hop.get("scope") or classify_ip_scope(ip_str)
        if scope == "cgnat":
            cgnat = True
            early_private_or_cgnat.add(ip_str)
        elif scope == "private":
            early_private_or_cgnat.add(ip_str)

    double_nat = len(early_private_or_cgnat) >= 2 and not (
        cgnat and all(classify_ip_scope(ip) == "cgnat" for ip in early_private_or_cgnat)
    )
    # Specifically, two distinct RFC1918 hops before public/CGNAT space means Double NAT.
    rfc1918_hops = [ip for ip in early_private_or_cgnat if classify_ip_scope(ip) == "private"]
    if len(rfc1918_hops) >= 2:
        double_nat = True
    elif cgnat and len(rfc1918_hops) == 1:
        # Router NAT + ISP CGNAT is reported cleanly as CGNAT (not user-fixable Double NAT).
        double_nat = False

    if local_ip and public_ip and local_ip == public_ip:
        nat_type = "Public IP"
    elif double_nat:
        nat_type = "Double NAT"
    elif cgnat:
        nat_type = "CGNAT"
    elif local_ip:
        nat_type = "Standard NAT"
    else:
        nat_type = "Unknown"

    return {
        "nat_type": nat_type,
        "cgnat_detected": cgnat,
        "double_nat_detected": double_nat,
        "early_hops": [h.get("ip") for h in hops if h.get("hop", 99) <= 3 and h.get("ip")],
    }


def probe_df_ping(target: str, payload_size: int) -> bool | None:
    """Send one Don't-Fragment ICMP ping. Returns True (ok), False (fragmented/dropped), or None (unavailable)."""
    if IS_WINDOWS:
        cmd = ["ping", "-n", "1", "-f", "-l", str(payload_size), "-w", "900", target]
    elif IS_MACOS:
        cmd = ["ping", "-c", "1", "-D", "-s", str(payload_size), "-W", "900", target]
    else:
        cmd = ["ping", "-c", "1", "-M", "do", "-s", str(payload_size), "-W", "1", target]
    try:
        rc, out, err = run_command(cmd, timeout=3.0)
    except FileNotFoundError:
        return None
    except (OSError, subprocess.SubprocessError):
        return False

    combined = f"{out}\n{err}".lower()
    if any(marker in combined for marker in _FRAG_MARKERS):
        return False
    return rc == 0


def discover_path_mtu(target: str = "1.1.1.1") -> tuple[int | None, bool]:
    """Probe standard Ethernet/PPPoE/VPN MTU thresholds. Returns (mtu_or_none, fragmented_hint)."""
    saw_reply = False
    for payload in _MTU_PAYLOADS:
        ok = probe_df_ping(target, payload)
        if ok is None:
            return None, False
        if ok:
            saw_reply = True
            return payload + 28, payload < 1472
    return (None, False) if not saw_reply else (None, True)


def run_net_env(target: str = "1.1.1.1") -> CheckResult:
    """Inspect dual-stack IPv6 readiness, NAT/CGNAT/Double-NAT topology, and Path MTU."""
    t0 = time.perf_counter()

    with ThreadPoolExecutor(max_workers=5) as pool:
        f_v4 = pool.submit(_tcp_connect_rtt_ms, "1.1.1.1", 443, socket.AF_INET, 2.0)
        f_v6 = pool.submit(_tcp_connect_rtt_ms, "2606:4700:4700::1111", 443, socket.AF_INET6, 2.0)
        f_trace = pool.submit(fetch_cloudflare_trace, 2.5)
        f_hops = pool.submit(_short_hops, target)
        f_mtu = pool.submit(discover_path_mtu, target)

        ipv4_rtt_ms = f_v4.result()
        ipv6_rtt_ms = f_v6.result()
        trace = f_trace.result()
        hops = f_hops.result()
        path_mtu, mtu_reduced = f_mtu.result()

    local_ip = _detect_local_ipv4()
    public_ip = trace.get("ip")
    edge_colo = trace.get("colo")
    nat_info = analyze_nat(local_ip, public_ip, hops)

    ipv4_ok = ipv4_rtt_ms is not None
    ipv6_ok = ipv6_rtt_ms is not None
    preferred_stack = "IPv6" if ipv6_ok and (not ipv4_ok or (ipv6_rtt_ms or 999) <= (ipv4_rtt_ms or 999) + 5.0) else ("IPv4" if ipv4_ok else "Offline")

    metrics: dict[str, Any] = {
        "ipv4_available": ipv4_ok,
        "ipv4_rtt_ms": ipv4_rtt_ms,
        "ipv6_available": ipv6_ok,
        "ipv6_rtt_ms": ipv6_rtt_ms,
        "preferred_stack": preferred_stack,
        "local_ip": local_ip,
        "public_ip": public_ip,
        "edge_colo": edge_colo,
        "nat_type": nat_info["nat_type"],
        "cgnat_detected": nat_info["cgnat_detected"],
        "double_nat_detected": nat_info["double_nat_detected"],
        "early_hops": nat_info["early_hops"],
        "path_mtu": path_mtu,
        "mtu_reduced": mtu_reduced,
    }

    duration_ms = int((time.perf_counter() - t0) * 1000)
    details = [
        f"IPv4: {'reachable' if ipv4_ok else 'unreachable'}"
        + (f" ({ipv4_rtt_ms:.1f} ms TCP/443)" if ipv4_rtt_ms is not None else ""),
        f"IPv6: {'reachable' if ipv6_ok else 'unavailable'}"
        + (f" ({ipv6_rtt_ms:.1f} ms TCP/443)" if ipv6_rtt_ms is not None else ""),
        f"NAT type: {nat_info['nat_type']}",
        f"Path MTU: {path_mtu} bytes" if path_mtu is not None else "Path MTU: ICMP DF probe blocked or unavailable",
    ]
    if edge_colo:
        details.append(f"Nearest edge PoP: {edge_colo}")

    if not ipv4_ok and not ipv6_ok:
        status = "fail"
        summary = "Offline — neither IPv4 nor IPv6 reached 1.1.1.1:443."
    elif nat_info["double_nat_detected"] or (path_mtu is not None and path_mtu < 1492):
        status = "warn"
        parts = [f"IPv6 {'OK' if ipv6_ok else 'off'}", nat_info["nat_type"]]
        if path_mtu is not None:
            parts.append(f"MTU {path_mtu}")
        summary = " / ".join(parts)
    else:
        status = "ok"
        parts = [f"IPv6 {'OK' if ipv6_ok else 'off'}", nat_info["nat_type"]]
        if path_mtu is not None:
            parts.append(f"MTU {path_mtu}")
        summary = " / ".join(parts)

    return CheckResult(
        id="net_env",
        name="IPv6, NAT & Path MTU",
        status=status,
        summary=summary,
        metrics=metrics,
        details=details,
        duration_ms=duration_ms,
    )
