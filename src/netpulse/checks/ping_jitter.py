"""Gateway and internet ping / jitter probes."""

from __future__ import annotations

import ipaddress
import locale
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from netpulse.models import CheckResult

_ENCODINGS = tuple(dict.fromkeys(("utf-8", locale.getpreferredencoding(False) or "utf-8", "gb18030", "cp437")))
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_RTT_LABELED_RE = re.compile(r"(?:time|时间)\s*[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE)
_RTT_GENERIC_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE)
_SUMMARY_PACKETS_RE = re.compile(
    r"(?:Sent|已发送)\s*=\s*(\d+).*?(?:Received|已接收)\s*=\s*(\d+)",
    re.IGNORECASE,
)
_REPLY_HINT_RE = re.compile(r"\b(?:ttl=|reply\s+from|bytes=)|来自|字节=", re.IGNORECASE)
_SUMMARY_LINE_RE = re.compile(
    r"(?:minimum|maximum|average|approximate|packets|最短|最长|平均|数据包)",
    re.IGNORECASE,
)
_TIMEOUT_LINE_RE = re.compile(
    r"(?:timed\s+out|unreachable|general\s+failure|请求超时|无法访问|一般故障)",
    re.IGNORECASE,
)
_IPV4_RE = re.compile(r"\b((?:\d{1,3}\.){3}\d{1,3})\b")


def _decode_bytes(raw: bytes) -> str:
    for enc in _ENCODINGS:
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _run_command(cmd: list[str], timeout: int = 30) -> tuple[int, str]:
    proc = subprocess.run(
        cmd,
        capture_output=True,
        timeout=timeout,
        creationflags=_CREATE_NO_WINDOW,
    )
    out = _decode_bytes(proc.stdout or b"")
    err = _decode_bytes(proc.stderr or b"")
    return proc.returncode, out if out.strip() else err


def _is_valid_gateway_ip(candidate: str | None) -> bool:
    if not candidate:
        return False
    try:
        addr = ipaddress.IPv4Address(candidate.strip())
    except ValueError:
        return False
    return str(addr) != "0.0.0.0"


def get_default_gateway() -> str | None:
    """Detect the system's IPv4 default gateway."""
    # 1. PowerShell Get-NetRoute
    try:
        rc, out = _run_command(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "(Get-NetRoute -DestinationPrefix 0.0.0.0/0 | "
                "Sort-Object RouteMetric | Select-Object -First 1).NextHop",
            ],
            timeout=8,
        )
        if rc == 0:
            for line in out.splitlines():
                val = line.strip()
                if _is_valid_gateway_ip(val):
                    return val
    except (OSError, subprocess.TimeoutExpired):
        pass

    # 2. Fallback: ipconfig
    try:
        _, out = _run_command(["ipconfig"], timeout=8)
        for line in out.splitlines():
            low = line.lower()
            if "default gateway" in low or "默认网关" in low:
                for match in _IPV4_RE.findall(line):
                    if _is_valid_gateway_ip(match):
                        return match
    except (OSError, subprocess.TimeoutExpired):
        pass

    # 3. Fallback: route print 0.0.0.0
    try:
        _, out = _run_command(["route", "print", "0.0.0.0"], timeout=8)
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[0] == "0.0.0.0" and parts[1] == "0.0.0.0":
                if _is_valid_gateway_ip(parts[2]):
                    return parts[2]
    except (OSError, subprocess.TimeoutExpired):
        pass

    return None


def parse_ping_output(output: str) -> dict[str, Any]:
    """Parse Windows ping output (EN/TR) into latency, loss, jitter, and spike stats."""
    samples_ms: list[float] = []
    timeout_lines = 0
    sent: int | None = None
    received: int | None = None

    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        pkt_match = _SUMMARY_PACKETS_RE.search(stripped)
        if pkt_match:
            sent = int(pkt_match.group(1))
            received = int(pkt_match.group(2))
            continue

        if _SUMMARY_LINE_RE.search(stripped):
            continue

        labeled = _RTT_LABELED_RE.search(stripped)
        if labeled:
            val = float(labeled.group(1).replace(",", "."))
            samples_ms.append(round(val, 2))
            continue

        if _REPLY_HINT_RE.search(stripped):
            generic = _RTT_GENERIC_RE.search(stripped)
            if generic:
                val = float(generic.group(1).replace(",", "."))
                samples_ms.append(round(val, 2))
                continue

        if _TIMEOUT_LINE_RE.search(stripped):
            timeout_lines += 1

    if received is None:
        received = len(samples_ms)
    if sent is None:
        sent = received + timeout_lines

    loss_pct = round(((sent - received) / sent) * 100.0, 1) if sent > 0 else 100.0
    loss_pct = max(0.0, min(100.0, loss_pct))

    if samples_ms:
        min_ms = round(min(samples_ms), 2)
        max_ms = round(max(samples_ms), 2)
        avg_ms = round(sum(samples_ms) / len(samples_ms), 2)
        if len(samples_ms) > 1:
            diffs = [abs(samples_ms[i] - samples_ms[i - 1]) for i in range(1, len(samples_ms))]
            jitter_ms = round(sum(diffs) / len(diffs), 2)
        else:
            jitter_ms = 0.0
        spike_threshold = max(20.0, avg_ms * 3.0)
        spikes = sum(1 for s in samples_ms if s > spike_threshold)
    else:
        min_ms = None
        max_ms = None
        avg_ms = None
        jitter_ms = None
        spikes = 0

    return {
        "sent": sent,
        "received": received,
        "loss_pct": loss_pct,
        "min_ms": min_ms,
        "avg_ms": avg_ms,
        "max_ms": max_ms,
        "jitter_ms": jitter_ms,
        "spikes": spikes,
        "samples_ms": samples_ms,
    }


def _ping_host(target: str, count: int) -> dict[str, Any]:
    timeout = max(15, count * 2 + 5)
    _, out = _run_command(["ping", "-n", str(count), "-w", "1000", target], timeout=timeout)
    stats = parse_ping_output(out)
    stats["target"] = target
    return stats


def run_gateway_ping(count: int = 20) -> CheckResult:
    """Measure local router latency, jitter, packet loss, and spikes."""
    t0 = time.perf_counter()
    gateway = get_default_gateway()
    if not gateway:
        return CheckResult(
            id="gateway_ping",
            name="Gateway Ping & Jitter",
            status="error",
            summary="Could not detect default gateway.",
            error="No IPv4 default gateway found",
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    try:
        metrics = _ping_host(gateway, count)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return CheckResult(
            id="gateway_ping",
            name="Gateway Ping & Jitter",
            status="error",
            summary=f"Ping to gateway {gateway} failed: {exc}",
            metrics={"target": gateway},
            error=str(exc),
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    duration_ms = int((time.perf_counter() - t0) * 1000)
    loss_pct = metrics["loss_pct"]
    avg_ms = metrics["avg_ms"]
    max_ms = metrics["max_ms"]
    jitter_ms = metrics["jitter_ms"]
    spikes = metrics["spikes"]

    details: list[str] = []
    if metrics["received"] == 0:
        status = "fail"
        summary = f"Gateway {gateway} unreachable (100% loss)."
    else:
        if loss_pct >= 5.0:
            status = "fail"
            details.append(f"High packet loss to router: {loss_pct}%.")
        elif loss_pct > 0 or (max_ms is not None and max_ms >= 40) or (jitter_ms is not None and jitter_ms >= 10) or spikes > 0:
            status = "warn"
            if loss_pct > 0:
                details.append(f"Packet loss to router: {loss_pct}%.")
            if max_ms is not None and max_ms >= 40:
                details.append(f"High max router latency: {max_ms:g} ms.")
            if jitter_ms is not None and jitter_ms >= 10:
                details.append(f"Elevated router jitter: {jitter_ms:g} ms.")
            if spikes > 0:
                details.append(f"Detected {spikes} latency spike(s).")
        else:
            status = "ok"

        summary = (
            f"{gateway}: avg {avg_ms:g} ms, max {max_ms:g} ms, "
            f"jitter {jitter_ms:g} ms, loss {loss_pct:g}%"
        )

    return CheckResult(
        id="gateway_ping",
        name="Gateway Ping & Jitter",
        status=status,
        summary=summary,
        metrics=metrics,
        details=details,
        duration_ms=duration_ms,
    )


def run_internet_ping(targets: list[str] | None = None, count: int = 15) -> CheckResult:
    """Measure internet latency, jitter, and loss to public targets in parallel."""
    t0 = time.perf_counter()
    target_list = list(targets) if targets else ["1.1.1.1", "8.8.8.8"]

    results_by_target: dict[str, dict[str, Any]] = {}
    errors: list[str] = []

    with ThreadPoolExecutor(max_workers=max(1, min(2, len(target_list)))) as pool:
        future_map = {pool.submit(_ping_host, host, count): host for host in target_list}
        for future, host in future_map.items():
            try:
                results_by_target[host] = future.result()
            except (OSError, subprocess.TimeoutExpired) as exc:
                errors.append(f"{host}: {exc}")
                results_by_target[host] = {
                    "target": host,
                    "sent": count,
                    "received": 0,
                    "loss_pct": 100.0,
                    "min_ms": None,
                    "avg_ms": None,
                    "max_ms": None,
                    "jitter_ms": None,
                    "spikes": 0,
                    "samples_ms": [],
                }

    per_target = [results_by_target[host] for host in target_list]
    primary = per_target[0]
    duration_ms = int((time.perf_counter() - t0) * 1000)

    metrics: dict[str, Any] = {
        "targets": per_target,
        "avg_ms": primary["avg_ms"],
        "max_ms": primary["max_ms"],
        "jitter_ms": primary["jitter_ms"],
        "loss_pct": primary["loss_pct"],
        "samples_ms": primary["samples_ms"],
    }

    details: list[str] = []
    for t in per_target:
        if t["received"] == 0:
            details.append(f"{t['target']}: unreachable (100% loss).")
        else:
            details.append(
                f"{t['target']}: avg {t['avg_ms']:g} ms, max {t['max_ms']:g} ms, "
                f"jitter {t['jitter_ms']:g} ms, loss {t['loss_pct']:g}%"
            )

    if all(t["received"] == 0 for t in per_target):
        status = "fail"
        summary = "All internet ping targets unreachable."
    elif any(t["loss_pct"] >= 10.0 for t in per_target):
        status = "fail"
        summary = f"High internet packet loss (primary {primary['target']}: {primary['loss_pct']:g}%)."
    elif (
        any(t["loss_pct"] > 0 for t in per_target)
        or (primary["avg_ms"] is not None and primary["avg_ms"] >= 80)
        or (primary["jitter_ms"] is not None and primary["jitter_ms"] >= 15)
    ):
        status = "warn"
        avg_str = f"{primary['avg_ms']:g} ms" if primary["avg_ms"] is not None else "n/a"
        jit_str = f"{primary['jitter_ms']:g} ms" if primary["jitter_ms"] is not None else "n/a"
        summary = f"{primary['target']}: avg {avg_str}, jitter {jit_str}, loss {primary['loss_pct']:g}%"
    else:
        status = "ok"
        summary = (
            f"{primary['target']}: avg {primary['avg_ms']:g} ms, "
            f"jitter {primary['jitter_ms']:g} ms, loss {primary['loss_pct']:g}%"
        )

    return CheckResult(
        id="internet_ping",
        name="Internet Ping",
        status=status,
        summary=summary,
        metrics=metrics,
        details=details,
        error="; ".join(errors) if errors else None,
        duration_ms=duration_ms,
    )
