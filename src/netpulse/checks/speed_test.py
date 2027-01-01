"""Lightweight HTTP speed test using Cloudflare speed endpoints."""

from __future__ import annotations

import time
import urllib.error
import urllib.request

from netpulse.models import CheckResult

_USER_AGENT = "NetPulse/0.1"
_DOWN_URL = "https://speed.cloudflare.com/__down?bytes={bytes_count}"
_UP_URL = "https://speed.cloudflare.com/__up"
_CHUNK_SIZE = 65536
_TIMEOUT = 15.0


def _measure_download(download_bytes: int) -> tuple[float, float, int]:
    """Return ``(download_mbps, ttfb_ms, actual_bytes)``."""
    url = _DOWN_URL.format(bytes_count=max(1, int(download_bytes)))
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    t0 = time.perf_counter()
    t_first: float | None = None
    total = 0

    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        while True:
            chunk = resp.read(_CHUNK_SIZE)
            if not chunk:
                break
            if t_first is None:
                t_first = time.perf_counter()
            total += len(chunk)

    t_end = time.perf_counter()
    if total == 0 or t_first is None:
        raise RuntimeError("Download returned 0 bytes")

    ttfb_ms = round((t_first - t0) * 1000.0, 1)
    transfer_elapsed = t_end - t_first
    # Fall back to total elapsed if payload arrived in a single instant read.
    if transfer_elapsed <= 0.005:
        transfer_elapsed = max(t_end - t0, 1e-6)
    mbps = round((total * 8.0) / (transfer_elapsed * 1_000_000.0), 2)
    return mbps, ttfb_ms, total


def _measure_upload(upload_bytes: int) -> tuple[float, int]:
    """Return ``(upload_mbps, sent_bytes)``."""
    size = max(1, int(upload_bytes))
    payload = b"\x00" * size
    req = urllib.request.Request(
        _UP_URL,
        data=payload,
        method="POST",
        headers={
            "User-Agent": _USER_AGENT,
            "Content-Type": "application/octet-stream",
            "Content-Length": str(size),
        },
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        resp.read()
    elapsed = max(time.perf_counter() - t0, 1e-6)
    mbps = round((size * 8.0) / (elapsed * 1_000_000.0), 2)
    return mbps, size


def run_speed_test(
    download_bytes: int = 8_000_000,
    upload_bytes: int = 2_000_000,
) -> CheckResult:
    """Measure HTTP download Mbps, upload Mbps, and TTFB against Cloudflare endpoints."""
    t_start = time.perf_counter()
    dl_mbps: float | None = None
    ul_mbps: float | None = None
    ttfb_ms: float | None = None
    actual_down = 0
    actual_up = 0
    errors: list[str] = []
    details: list[str] = []

    try:
        dl_mbps, ttfb_ms, actual_down = _measure_download(download_bytes)
        details.append(f"Download: {dl_mbps:.2f} Mbps ({actual_down:,} bytes, TTFB {ttfb_ms:.1f} ms)")
    except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
        msg = f"Download failed: {exc}"
        errors.append(msg)
        details.append(msg)

    try:
        ul_mbps, actual_up = _measure_upload(upload_bytes)
        details.append(f"Upload: {ul_mbps:.2f} Mbps ({actual_up:,} bytes)")
    except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
        msg = f"Upload failed: {exc}"
        errors.append(msg)
        details.append(msg)

    duration_ms = int((time.perf_counter() - t_start) * 1000)

    if dl_mbps is None and ul_mbps is None:
        return CheckResult(
            id="speed_test",
            name="Speed Test",
            status="error",
            summary="Speed test failed (offline or blocked).",
            metrics={
                "download_mbps": None,
                "upload_mbps": None,
                "ttfb_ms": None,
                "download_bytes": 0,
                "upload_bytes": 0,
            },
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
        metrics={
            "download_mbps": dl_mbps,
            "upload_mbps": ul_mbps,
            "ttfb_ms": ttfb_ms,
            "download_bytes": actual_down,
            "upload_bytes": actual_up,
        },
        duration_ms=duration_ms,
        details=details,
        error="; ".join(errors) if errors else None,
    )
