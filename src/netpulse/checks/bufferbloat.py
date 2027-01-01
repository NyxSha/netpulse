"""Bufferbloat test comparing idle vs download-loaded ping latency."""

from __future__ import annotations

import locale
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request

from netpulse.models import CheckResult

_ENCODINGS = tuple(dict.fromkeys(("utf-8", locale.getpreferredencoding(False) or "utf-8", "gb18030", "cp437")))
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_USER_AGENT = "NetPulse/0.1"
# Cloudflare's speed endpoint rejects requests > 10 MB with HTTP 403.
_LOAD_URL = "https://speed.cloudflare.com/__down?bytes=10000000"
_MAX_LOAD_SECONDS = 8.0

_PING_RTT_RES = (
    re.compile(r"(?:time|时间)\s*([=<])\s*(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE),
    re.compile(r"([=<])\s*(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE),
    re.compile(r"(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE),
)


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


def compute_bloat_grade(delta_ms: float) -> str:
    """Map loaded-minus-idle latency delta (ms) to a bufferbloat grade."""
    if delta_ms <= 5.0:
        return "A+"
    if delta_ms <= 15.0:
        return "A"
    if delta_ms <= 30.0:
        return "B"
    if delta_ms <= 60.0:
        return "C"
    if delta_ms <= 120.0:
        return "D"
    return "F"


def _parse_single_ping_ms(output: str) -> float | None:
    for line in output.splitlines():
        if "ms" not in line.lower():
            continue
        # Prefer lines with TTL or explicit time= tokens to avoid stats lines.
        for pattern in _PING_RTT_RES[:2]:
            match = pattern.search(line)
            if match:
                op, raw_num = match.group(1), match.group(2)
                val = float(raw_num.replace(",", "."))
                return 0.5 if (op == "<" and val <= 1.0) else val
        if "ttl=" in line.lower():
            match = _PING_RTT_RES[2].search(line)
            if match:
                return float(match.group(1).replace(",", "."))
    return None


def _ping_once(target: str, timeout_ms: int = 1000) -> float | None:
    try:
        proc = subprocess.run(
            ["ping", "-n", "1", "-w", str(timeout_ms), target],
            capture_output=True,
            timeout=max(2.0, timeout_ms / 1000.0 + 1.5),
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return _parse_single_ping_ms(_decode_output(proc.stdout))


def _download_load_worker(
    stop_event: threading.Event,
    started_event: threading.Event,
    errors: list[str],
    stats: dict[str, int],
    max_seconds: float = _MAX_LOAD_SECONDS,
) -> None:
    deadline = time.monotonic() + max_seconds
    try:
        while not stop_event.is_set() and time.monotonic() < deadline:
            remaining = max(2.0, deadline - time.monotonic())
            req = urllib.request.Request(_LOAD_URL, headers={"User-Agent": _USER_AGENT})
            with urllib.request.urlopen(req, timeout=remaining) as resp:
                while not stop_event.is_set() and time.monotonic() < deadline:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    stats["bytes"] += len(chunk)
                    if not started_event.is_set():
                        started_event.set()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if not stop_event.is_set():
            errors.append(str(exc))
    finally:
        started_event.set()


def run_bufferbloat(
    target: str = "1.1.1.1",
    idle_count: int = 8,
    loaded_count: int = 10,
) -> CheckResult:
    """Measure idle vs download-loaded ping RTT to estimate bufferbloat."""
    t_start = time.perf_counter()

    idle_samples: list[float] = []
    for idx in range(max(1, idle_count)):
        rtt = _ping_once(target, timeout_ms=1000)
        if rtt is not None:
            idle_samples.append(round(rtt, 1))
        if idx + 1 < idle_count:
            time.sleep(0.05)

    if not idle_samples:
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        return CheckResult(
            id="bufferbloat",
            name="Bufferbloat",
            status="error",
            summary=f"No idle ping replies from {target}.",
            metrics={
                "target": target,
                "idle_avg_ms": None,
                "loaded_avg_ms": None,
                "delta_ms": None,
                "bloat_grade": None,
                "idle_samples_ms": [],
                "loaded_samples_ms": [],
            },
            duration_ms=duration_ms,
            error="All idle ping attempts timed out or failed.",
        )

    stop_event = threading.Event()
    started_event = threading.Event()
    load_errors: list[str] = []
    load_stats: dict[str, int] = {"bytes": 0}
    worker = threading.Thread(
        target=_download_load_worker,
        args=(stop_event, started_event, load_errors, load_stats, _MAX_LOAD_SECONDS),
        daemon=True,
    )
    worker.start()

    # Wait briefly for the download stream to start carrying traffic before probing.
    started_event.wait(timeout=2.5)
    time.sleep(0.25)

    loaded_samples: list[float] = []
    try:
        for idx in range(max(1, loaded_count)):
            rtt = _ping_once(target, timeout_ms=1000)
            if rtt is not None:
                loaded_samples.append(round(rtt, 1))
            if idx + 1 < loaded_count:
                time.sleep(0.12)
    finally:
        stop_event.set()
        worker.join(timeout=2.0)

    idle_avg = round(sum(idle_samples) / len(idle_samples), 1)
    duration_ms = int((time.perf_counter() - t_start) * 1000)

    if load_stats["bytes"] == 0 and load_errors:
        return CheckResult(
            id="bufferbloat",
            name="Bufferbloat",
            status="error",
            summary=f"Download load failed ({load_errors[0]}); could not measure bufferbloat.",
            metrics={
                "target": target,
                "idle_avg_ms": idle_avg,
                "loaded_avg_ms": None,
                "delta_ms": None,
                "bloat_grade": None,
                "idle_samples_ms": idle_samples,
                "loaded_samples_ms": [],
            },
            duration_ms=duration_ms,
            details=[
                f"Idle avg: {idle_avg:.1f} ms ({len(idle_samples)}/{idle_count} replies)",
                f"Load error: {load_errors[0]}",
            ],
            error=load_errors[0],
        )

    if not loaded_samples:
        return CheckResult(
            id="bufferbloat",
            name="Bufferbloat",
            status="warn",
            summary=f"Idle {idle_avg:.1f} ms; loaded pings to {target} all timed out.",
            metrics={
                "target": target,
                "idle_avg_ms": idle_avg,
                "loaded_avg_ms": None,
                "delta_ms": None,
                "bloat_grade": "F",
                "idle_samples_ms": idle_samples,
                "loaded_samples_ms": [],
            },
            duration_ms=duration_ms,
            details=[f"Idle avg: {idle_avg:.1f} ms ({len(idle_samples)}/{idle_count} replies)"]
            + ([f"Load error: {load_errors[0]}"] if load_errors else []),
            error=load_errors[0] if load_errors else "All loaded pings timed out.",
        )

    loaded_avg = round(sum(loaded_samples) / len(loaded_samples), 1)
    delta_ms = round(max(0.0, loaded_avg - idle_avg), 1)
    grade = compute_bloat_grade(delta_ms)

    if grade in ("A+", "A", "B"):
        status = "ok"
    elif grade in ("C", "D"):
        status = "warn"
    else:
        status = "fail"

    details = [
        f"Target: {target}",
        f"Idle avg: {idle_avg:.1f} ms ({len(idle_samples)}/{idle_count} replies)",
        f"Loaded avg: {loaded_avg:.1f} ms ({len(loaded_samples)}/{loaded_count} replies)",
        f"Delta: +{delta_ms:.1f} ms (grade {grade})",
    ]
    if load_errors:
        details.append(f"Download load warning: {load_errors[0]}")

    summary = f"Grade {grade}: idle {idle_avg:.1f} ms -> loaded {loaded_avg:.1f} ms (+{delta_ms:.1f} ms)"

    return CheckResult(
        id="bufferbloat",
        name="Bufferbloat",
        status=status,
        summary=summary,
        metrics={
            "target": target,
            "idle_avg_ms": idle_avg,
            "loaded_avg_ms": loaded_avg,
            "delta_ms": delta_ms,
            "bloat_grade": grade,
            "idle_samples_ms": idle_samples,
            "loaded_samples_ms": loaded_samples,
        },
        duration_ms=duration_ms,
        details=details,
        error=load_errors[0] if load_errors else None,
    )
