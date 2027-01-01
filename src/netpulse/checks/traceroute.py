"""Short traceroute probe via `tracert -d` (with POSIX traceroute/tracepath fallback)."""

from __future__ import annotations

import ipaddress
import re
import subprocess
import time
from typing import Any

from netpulse.checks._system import IS_WINDOWS, is_termux, run_command
from netpulse.models import CheckResult

_HOP_LINE_RE = re.compile(r"^\s*(\d+)\s+(.+)$")
_RTT_RE = re.compile(r"<?(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE)
_IPV4_RE = re.compile(r"\b((?:\d{1,3}\.){3}\d{1,3})\b")
_TIMEOUT_TEXT_RE = re.compile(
    r"(?:request\s+timed\s+out|请求超时|istek\s+zaman\s+aşımına\s+uğradı)",
    re.IGNORECASE,
)
_CGNAT_NET = ipaddress.IPv4Network("100.64.0.0/10")


def classify_ip_scope(ip_str: str | None) -> str | None:
    """Classify an IPv4 address as 'private', 'cgnat', or 'public'."""
    if not ip_str:
        return None
    try:
        addr = ipaddress.IPv4Address(ip_str.strip())
    except ValueError:
        return None
    if addr in _CGNAT_NET:
        return "cgnat"
    if addr.is_private or addr.is_link_local or addr.is_loopback:
        return "private"
    return "public"


def parse_traceroute(output: str) -> list[dict[str, Any]]:
    """Parse Windows `tracert -d` (EN/ZH/TR) and POSIX `traceroute -n` output."""
    hops: list[dict[str, Any]] = []

    for line in output.splitlines():
        match = _HOP_LINE_RE.match(line)
        if not match:
            continue

        hop_num = int(match.group(1))
        rest = match.group(2).strip()

        if "*" not in rest and "ms" not in rest.lower() and not _TIMEOUT_TEXT_RE.search(rest):
            continue

        rtts_ms = [round(float(val.replace(",", ".")), 2) for val in _RTT_RE.findall(rest)]
        ip_match = _IPV4_RE.search(rest)
        ip_addr = ip_match.group(1) if ip_match else None

        is_timeout = len(rtts_ms) == 0 and (
            ip_addr is None or bool(_TIMEOUT_TEXT_RE.search(rest)) or "*" in rest
        )
        avg_ms = round(sum(rtts_ms) / len(rtts_ms), 2) if rtts_ms else None

        hops.append(
            {
                "hop": hop_num,
                "ip": ip_addr,
                "scope": classify_ip_scope(ip_addr),
                "rtts_ms": rtts_ms,
                "avg_ms": avg_ms,
                "timeout": is_timeout,
            }
        )

    return hops


def _exec_traceroute(target: str, max_hops: int, timeout: float) -> str:
    if IS_WINDOWS:
        _, out, err = run_command(
            ["tracert", "-d", "-h", str(max_hops), "-w", "1000", target],
            timeout=timeout,
        )
        return out if out.strip() else err

    # Try POSIX traceroute first, then tracepath
    binary_found = False
    last_text = ""
    for cmd in (
        ["traceroute", "-n", "-m", str(max_hops), "-w", "1", "-q", "2", target],
        ["tracepath", "-n", "-m", str(max_hops), target],
    ):
        try:
            _, out, err = run_command(cmd, timeout=timeout)
            binary_found = True
            text = out if out.strip() else err
            if text.strip():
                return text
            last_text = text
        except FileNotFoundError:
            continue
    if not binary_found:
        raise FileNotFoundError("No traceroute utility found")
    return last_text


def run_traceroute(target: str = "1.1.1.1", max_hops: int = 12) -> CheckResult:
    """Run a short numeric traceroute separating router, CGNAT, ISP entry, and upstream hops."""
    t0 = time.perf_counter()
    timeout = max(30.0, max_hops * 4.0)

    try:
        output = _exec_traceroute(target, max_hops, timeout)
    except FileNotFoundError:
        if IS_WINDOWS:
            msg = "tracert utility is not available on this system."
        elif is_termux():
            msg = "traceroute is not installed — run 'pkg install traceroute' in Termux."
        else:
            msg = "traceroute/tracepath utility is not installed on this system."
        return CheckResult(
            id="traceroute",
            name="Traceroute",
            status="skipped",
            summary=msg,
            metrics={"target": target, "hops": []},
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
    except subprocess.TimeoutExpired:
        return CheckResult(
            id="traceroute",
            name="Traceroute",
            status="error",
            summary=f"Traceroute to {target} timed out.",
            metrics={"target": target, "hops": []},
            error="traceroute timed out",
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
    except OSError as exc:
        return CheckResult(
            id="traceroute",
            name="Traceroute",
            status="error",
            summary=f"Traceroute failed: {exc}",
            metrics={"target": target, "hops": []},
            error=str(exc),
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    duration_ms = int((time.perf_counter() - t0) * 1000)
    hops = parse_traceroute(output)

    router_ms: float | None = None
    isp_entry_ms: float | None = None
    max_jump_ms: float | None = None
    max_jump_hop: int | None = None

    for hop in hops:
        if hop["hop"] == 1 and hop["avg_ms"] is not None:
            router_ms = hop["avg_ms"]
            break

    for hop in hops:
        if hop["hop"] == 2 and hop["avg_ms"] is not None:
            isp_entry_ms = hop["avg_ms"]
            break
    if isp_entry_ms is None:
        for hop in hops:
            if hop["hop"] > 1 and hop["avg_ms"] is not None:
                isp_entry_ms = hop["avg_ms"]
                break

    prev_avg: float | None = None
    for hop in hops:
        avg = hop["avg_ms"]
        if avg is None:
            continue
        if prev_avg is not None:
            jump = round(avg - prev_avg, 2)
            if max_jump_ms is None or jump > max_jump_ms:
                max_jump_ms = jump
                max_jump_hop = hop["hop"]
        prev_avg = avg

    cgnat_hops = [h["hop"] for h in hops if h.get("scope") == "cgnat"]
    metrics: dict[str, Any] = {
        "target": target,
        "hops": hops,
        "router_ms": router_ms,
        "isp_entry_ms": isp_entry_ms,
        "max_jump_ms": max_jump_ms,
        "max_jump_hop": max_jump_hop,
        "cgnat_hops": cgnat_hops,
    }

    if not hops:
        return CheckResult(
            id="traceroute",
            name="Traceroute",
            status="fail",
            summary=f"No traceroute hops captured for {target}.",
            metrics=metrics,
            duration_ms=duration_ms,
        )

    status = "ok"
    details: list[str] = []
    if router_ms is not None and router_ms >= 10:
        status = "warn"
        details.append(f"High first-hop router latency: {router_ms:g} ms.")
    if max_jump_ms is not None and max_jump_ms >= 40:
        status = "warn"
        details.append(f"Large latency jump of +{max_jump_ms:g} ms at hop {max_jump_hop}.")
    if cgnat_hops:
        details.append(f"CGNAT address space (100.64.0.0/10) detected at hop(s): {cgnat_hops}.")

    parts = [f"{len(hops)} hop(s) to {target}"]
    if router_ms is not None:
        parts.append(f"router {router_ms:g} ms")
    if isp_entry_ms is not None:
        parts.append(f"ISP {isp_entry_ms:g} ms")
    if max_jump_ms is not None and max_jump_hop is not None:
        parts.append(f"max jump +{max_jump_ms:g} ms @ hop {max_jump_hop}")

    return CheckResult(
        id="traceroute",
        name="Traceroute",
        status=status,
        summary=", ".join(parts),
        metrics=metrics,
        details=details,
        duration_ms=duration_ms,
    )
