"""Multi-stream HTTP speed test using Cloudflare speed endpoints."""

from __future__ import annotations

import math
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from netpulse.checks._system import USER_AGENT
from netpulse.models import CheckResult

_DOWN_URL = "https://speed.cloudflare.com/__down?bytes={bytes_count}"
_UP_URL = "https://speed.cloudflare.com/__up"
_TRACE_URL = "https://speed.cloudflare.com/cdn-cgi/trace"
_CHUNK_SIZE = 65536
_TIMEOUT = 12.0


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return round(s[0], 2)
    rank = (pct / 100.0) * (len(s) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return round(s[low], 2)
    return round(s[low] + (s[high] - s[low]) * (rank - low), 2)


def fetch_cloudflare_trace(timeout: float = 2.5) -> dict[str, str]:
    """Fetch edge PoP, public IP, and HTTP/IP metadata from Cloudflare trace endpoint."""
    req = urllib.request.Request(_TRACE_URL, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read(4096).decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return {}
    info: dict[str, str] = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            info[k.strip()] = v.strip()
    return info


def _measure_ttfb(timeout: float = 5.0) -> float | None:
    req = urllib.request.Request(_DOWN_URL.format(bytes_count=1024), headers={"User-Agent": USER_AGENT})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            chunk = resp.read(1024)
            if not chunk:
                return None
            return round((time.perf_counter() - t0) * 1000.0, 1)
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def _run_parallel_download(
    per_stream_bytes: int,
    streams: int,
    max_seconds: float,
    cancel_event: threading.Event | None = None,
) -> tuple[float, float | None, float | None, int, list[float]]:
    """Run parallel HTTP GET downloads and return (avg_mbps, p90_mbps, peak_mbps, total_bytes, curve)."""
    lock = threading.Lock()
    state = {"bytes": 0, "first_byte_at": None, "errors": 0, "last_err": ""}
    stop_evt = threading.Event()
    deadline = time.monotonic() + max_seconds
    # Cloudflare rejects requests > 10 MB with HTTP 403.
    req_bytes = max(1, min(int(per_stream_bytes), 10_000_000))

    def _worker() -> None:
        while not stop_evt.is_set() and time.monotonic() < deadline:
            if cancel_event is not None and cancel_event.is_set():
                return
            url = _DOWN_URL.format(bytes_count=req_bytes)
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                    while not stop_evt.is_set() and time.monotonic() < deadline:
                        if cancel_event is not None and cancel_event.is_set():
                            return
                        chunk = resp.read(_CHUNK_SIZE)
                        if not chunk:
                            break
                        now = time.perf_counter()
                        with lock:
                            if state["first_byte_at"] is None:
                                state["first_byte_at"] = now
                            state["bytes"] += len(chunk)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                with lock:
                    state["errors"] += 1
                    state["last_err"] = str(exc)
                return

    curve: list[float] = []
    t_start = time.perf_counter()
    prev_t = t_start
    prev_bytes = 0

    with ThreadPoolExecutor(max_workers=max(1, streams)) as pool:
        futs = [pool.submit(_worker) for _ in range(max(1, streams))]
        while any(not f.done() for f in futs):
            if cancel_event is not None and cancel_event.is_set():
                stop_evt.set()
                break
            time.sleep(0.25)
            now = time.perf_counter()
            with lock:
                cur_bytes = int(state["bytes"])
            dt = max(now - prev_t, 1e-6)
            delta_b = max(0, cur_bytes - prev_bytes)
            inst_mbps = round((delta_b * 8.0) / (dt * 1_000_000.0), 2)
            if cur_bytes > 0:
                curve.append(inst_mbps)
            prev_t = now
            prev_bytes = cur_bytes
        stop_evt.set()

    t_end = time.perf_counter()
    total_bytes = int(state["bytes"])
    if total_bytes == 0:
        raise RuntimeError(str(state["last_err"] or "Download returned 0 bytes"))

    first_at = state["first_byte_at"]
    elapsed = (t_end - first_at) if isinstance(first_at, float) else (t_end - t_start)
    if elapsed <= 0.01:
        elapsed = max(t_end - t_start, 1e-6)
    avg_mbps = round((total_bytes * 8.0) / (elapsed * 1_000_000.0), 2)
    nonzero_curve = [v for v in curve if v > 0]
    p90 = _percentile(nonzero_curve, 90.0) or avg_mbps
    peak = round(max(nonzero_curve), 2) if nonzero_curve else avg_mbps
    return avg_mbps, p90, peak, total_bytes, curve[-20:]


def _run_parallel_upload(
    per_stream_bytes: int,
    streams: int,
    max_seconds: float,
    cancel_event: threading.Event | None = None,
) -> tuple[float, float | None, float | None, int, list[float]]:
    """Run parallel HTTP POST uploads and return (avg_mbps, p90_mbps, peak_mbps, total_bytes, curve)."""
    lock = threading.Lock()
    state = {"bytes": 0, "errors": 0, "last_err": ""}
    stop_evt = threading.Event()
    deadline = time.monotonic() + max_seconds
    chunk_size = max(65536, min(int(per_stream_bytes), 2_000_000))
    payload = b"\x00" * chunk_size

    def _worker() -> None:
        while not stop_evt.is_set() and time.monotonic() < deadline:
            if cancel_event is not None and cancel_event.is_set():
                return
            req = urllib.request.Request(
                _UP_URL,
                data=payload,
                method="POST",
                headers={
                    "User-Agent": USER_AGENT,
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(chunk_size),
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                    resp.read()
                with lock:
                    state["bytes"] += chunk_size
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                with lock:
                    state["errors"] += 1
                    state["last_err"] = str(exc)
                return

    curve: list[float] = []
    t_start = time.perf_counter()
    prev_t = t_start
    prev_bytes = 0

    with ThreadPoolExecutor(max_workers=max(1, streams)) as pool:
        futs = [pool.submit(_worker) for _ in range(max(1, streams))]
        while any(not f.done() for f in futs):
            if cancel_event is not None and cancel_event.is_set():
                stop_evt.set()
                break
            time.sleep(0.25)
            now = time.perf_counter()
            with lock:
                cur_bytes = int(state["bytes"])
            dt = max(now - prev_t, 1e-6)
            delta_b = max(0, cur_bytes - prev_bytes)
            inst_mbps = round((delta_b * 8.0) / (dt * 1_000_000.0), 2)
            if cur_bytes > 0:
                curve.append(inst_mbps)
            prev_t = now
            prev_bytes = cur_bytes
        stop_evt.set()

    elapsed = max(time.perf_counter() - t_start, 1e-6)
    total_bytes = int(state["bytes"])
    if total_bytes == 0:
        raise RuntimeError(str(state["last_err"] or "Upload sent 0 bytes"))

    avg_mbps = round((total_bytes * 8.0) / (elapsed * 1_000_000.0), 2)
    nonzero_curve = [v for v in curve if v > 0]
    p90 = _percentile(nonzero_curve, 90.0) or avg_mbps
    peak = round(max(nonzero_curve), 2) if nonzero_curve else avg_mbps
    return avg_mbps, p90, peak, total_bytes, curve[-20:]


def run_speed_test(
    download_bytes: int = 8_000_000,
    upload_bytes: int = 2_000_000,
    streams: int = 4,
    cancel_event: threading.Event | None = None,
) -> CheckResult:
    """Measure multi-stream HTTP download/upload Mbps, curve, p90, TTFB, and edge PoP."""
    t_start = time.perf_counter()
    dl_streams = max(1, min(6, int(streams)))
    ul_streams = max(1, min(3, dl_streams))
    is_quick = download_bytes <= 4_000_000
    dl_max_s = 2.0 if is_quick else 3.8
    ul_max_s = 1.8 if is_quick else 3.0

    dl_mbps: float | None = None
    dl_p90: float | None = None
    dl_peak: float | None = None
    dl_curve: list[float] = []
    ul_mbps: float | None = None
    ul_p90: float | None = None
    ul_peak: float | None = None
    ul_curve: list[float] = []
    actual_down = 0
    actual_up = 0
    errors: list[str] = []
    details: list[str] = []

    ttfb_ms = _measure_ttfb()
    trace = fetch_cloudflare_trace()
    edge_colo = trace.get("colo")
    client_ip = trace.get("ip")
    ip_version = "IPv6" if (client_ip and ":" in client_ip) else ("IPv4" if client_ip else None)

    if cancel_event is not None and cancel_event.is_set():
        return CheckResult(
            id="speed_test",
            name="Speed Test",
            status="skipped",
            summary="Cancelled before throughput test started.",
            duration_ms=int((time.perf_counter() - t_start) * 1000),
        )

    try:
        dl_mbps, dl_p90, dl_peak, actual_down, dl_curve = _run_parallel_download(
            download_bytes, dl_streams, dl_max_s, cancel_event=cancel_event
        )
        details.append(
            f"Download ({dl_streams} streams): avg {dl_mbps:.2f} Mbps, p90 {dl_p90:.2f} Mbps, "
            f"peak {dl_peak:.2f} Mbps ({actual_down:,} bytes)"
        )
    except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
        msg = f"Download failed: {exc}"
        errors.append(msg)
        details.append(msg)

    if not (cancel_event is not None and cancel_event.is_set()):
        try:
            ul_mbps, ul_p90, ul_peak, actual_up, ul_curve = _run_parallel_upload(
                min(upload_bytes, 1_000_000), ul_streams, ul_max_s, cancel_event=cancel_event
            )
            details.append(
                f"Upload ({ul_streams} streams): avg {ul_mbps:.2f} Mbps, p90 {ul_p90:.2f} Mbps, "
                f"peak {ul_peak:.2f} Mbps ({actual_up:,} bytes)"
            )
        except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
            msg = f"Upload failed: {exc}"
            errors.append(msg)
            details.append(msg)

    if edge_colo:
        details.append(f"Cloudflare edge PoP: {edge_colo}{f' ({ip_version})' if ip_version else ''}")

    duration_ms = int((time.perf_counter() - t_start) * 1000)

    metrics = {
        "download_mbps": dl_mbps,
        "download_p90_mbps": dl_p90,
        "download_peak_mbps": dl_peak,
        "download_curve_mbps": dl_curve,
        "upload_mbps": ul_mbps,
        "upload_p90_mbps": ul_p90,
        "upload_peak_mbps": ul_peak,
        "upload_curve_mbps": ul_curve,
        "ttfb_ms": ttfb_ms,
        "download_bytes": actual_down,
        "upload_bytes": actual_up,
        "streams": dl_streams,
        "edge_colo": edge_colo,
        "client_ip": client_ip,
        "ip_version": ip_version,
    }

    if dl_mbps is None and ul_mbps is None:
        return CheckResult(
            id="speed_test",
            name="Speed Test",
            status="error",
            summary="Speed test failed (offline or blocked).",
            metrics=metrics,
            duration_ms=duration_ms,
            details=details,
            error="; ".join(errors),
        )

    parts: list[str] = []
    if dl_mbps is not None:
        parts.append(f"Down {dl_mbps:.1f} Mbps")
    if ul_mbps is not None:
        parts.append(f"Up {ul_mbps:.1f} Mbps")
    if ttfb_ms is not None:
        parts.append(f"TTFB {ttfb_ms:.0f} ms")
    if edge_colo:
        parts.append(f"Edge {edge_colo}")
    summary = " / ".join(parts)

    if errors:
        status = "warn"
    elif dl_mbps is not None and dl_mbps < 10.0:
        status = "warn"
    else:
        status = "ok"

    return CheckResult(
        id="speed_test",
        name="Speed Test",
        status=status,
        summary=summary,
        metrics=metrics,
        duration_ms=duration_ms,
        details=details,
        error="; ".join(errors) if errors else None,
    )
