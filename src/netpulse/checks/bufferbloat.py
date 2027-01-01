"""Bidirectional bufferbloat test (idle vs download vs upload) with culprit segment detection."""

from __future__ import annotations

import threading
import time
import urllib.error
import urllib.request

from netpulse.checks._system import USER_AGENT
from netpulse.checks.ping_jitter import get_default_gateway, ping_once_rtt
from netpulse.models import CheckResult

# Cloudflare rejects requests > 10 MB with HTTP 403.
_LOAD_URL = "https://speed.cloudflare.com/__down?bytes=10000000"
_UP_URL = "https://speed.cloudflare.com/__up"
_MAX_LOAD_SECONDS = 8.0
_UPLOAD_PAYLOAD = b"\x00" * 524_288  # 512 KiB chunks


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


def _download_load_worker(
    stop_event: threading.Event,
    started_event: threading.Event,
    errors: list[str],
    stats: dict[str, int],
    lock: threading.Lock,
    max_seconds: float = _MAX_LOAD_SECONDS,
) -> None:
    deadline = time.monotonic() + max_seconds
    try:
        while not stop_event.is_set() and time.monotonic() < deadline:
            remaining = max(2.0, deadline - time.monotonic())
            req = urllib.request.Request(_LOAD_URL, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=remaining) as resp:
                while not stop_event.is_set() and time.monotonic() < deadline:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    with lock:
                        stats["bytes"] += len(chunk)
                    if not started_event.is_set():
                        started_event.set()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if not stop_event.is_set():
            with lock:
                errors.append(str(exc))
    finally:
        started_event.set()


def _upload_load_worker(
    stop_event: threading.Event,
    started_event: threading.Event,
    errors: list[str],
    stats: dict[str, int],
    lock: threading.Lock,
    max_seconds: float = _MAX_LOAD_SECONDS,
) -> None:
    deadline = time.monotonic() + max_seconds
    try:
        while not stop_event.is_set() and time.monotonic() < deadline:
            started_event.set()
            remaining = max(2.0, deadline - time.monotonic())
            req = urllib.request.Request(
                _UP_URL,
                data=_UPLOAD_PAYLOAD,
                method="POST",
                headers={
                    "User-Agent": USER_AGENT,
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(len(_UPLOAD_PAYLOAD)),
                },
            )
            with urllib.request.urlopen(req, timeout=remaining) as resp:
                resp.read()
            with lock:
                stats["bytes"] += len(_UPLOAD_PAYLOAD)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if not stop_event.is_set():
            with lock:
                errors.append(str(exc))
    finally:
        started_event.set()


def _run_load_phase(
    worker_fn: object,
    target: str,
    gateway: str | None,
    sample_count: int,
    cancel_event: threading.Event | None = None,
) -> tuple[list[float], list[float], int, list[str]]:
    stop_event = threading.Event()
    started_event = threading.Event()
    lock = threading.Lock()
    errors: list[str] = []
    stats: dict[str, int] = {"bytes": 0}

    workers = [
        threading.Thread(
            target=worker_fn,  # type: ignore[arg-type]
            args=(stop_event, started_event, errors, stats, lock, _MAX_LOAD_SECONDS),
            daemon=True,
        )
        for _ in range(2)
    ]
    for w in workers:
        w.start()

    started_event.wait(timeout=2.0)
    time.sleep(0.2)

    wan_samples: list[float] = []
    gw_samples: list[float] = []
    try:
        for idx in range(max(1, sample_count)):
            if cancel_event is not None and cancel_event.is_set():
                break
            rtt = ping_once_rtt(target, timeout_ms=1000)
            if rtt is not None:
                wan_samples.append(round(rtt, 1))
            if gateway and idx in (1, max(2, sample_count // 2)):
                gw_rtt = ping_once_rtt(gateway, timeout_ms=800)
                if gw_rtt is not None:
                    gw_samples.append(round(gw_rtt, 1))
            if idx + 1 < sample_count:
                time.sleep(0.08)
    finally:
        stop_event.set()
        for w in workers:
            w.join(timeout=1.5)

    return wan_samples, gw_samples, int(stats["bytes"]), errors


def run_bufferbloat(
    target: str = "1.1.1.1",
    idle_count: int = 8,
    loaded_count: int = 10,
    cancel_event: threading.Event | None = None,
) -> CheckResult:
    """Measure idle vs download-loaded vs upload-loaded RTT and identify culprit segment."""
    t_start = time.perf_counter()
    gateway = get_default_gateway()

    idle_samples: list[float] = []
    for idx in range(max(1, idle_count)):
        if cancel_event is not None and cancel_event.is_set():
            break
        rtt = ping_once_rtt(target, timeout_ms=1000)
        if rtt is not None:
            idle_samples.append(round(rtt, 1))
        if idx + 1 < idle_count:
            time.sleep(0.04)

    gw_idle_samples: list[float] = []
    if gateway and not (cancel_event is not None and cancel_event.is_set()):
        for _ in range(3):
            grtt = ping_once_rtt(gateway, timeout_ms=800)
            if grtt is not None:
                gw_idle_samples.append(round(grtt, 1))

    if not idle_samples:
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        return CheckResult(
            id="bufferbloat",
            name="Bufferbloat",
            status="error",
            summary=f"No idle ping replies from {target}.",
            metrics={
                "target": target,
                "gateway": gateway,
                "idle_avg_ms": None,
                "loaded_avg_ms": None,
                "delta_ms": None,
                "bloat_grade": None,
                "download_loaded_avg_ms": None,
                "download_delta_ms": None,
                "download_grade": None,
                "upload_loaded_avg_ms": None,
                "upload_delta_ms": None,
                "upload_grade": None,
                "worst_direction": "unknown",
                "culprit_segment": "unknown",
                "gw_idle_avg_ms": None,
                "gw_dl_delta_ms": None,
                "gw_ul_delta_ms": None,
                "idle_samples_ms": [],
                "download_samples_ms": [],
                "upload_samples_ms": [],
                "loaded_samples_ms": [],
            },
            duration_ms=duration_ms,
            error="All idle ping attempts timed out or failed.",
        )

    idle_avg = round(sum(idle_samples) / len(idle_samples), 1)
    gw_idle_avg = round(sum(gw_idle_samples) / len(gw_idle_samples), 1) if gw_idle_samples else None

    phase_count = max(4, loaded_count)
    dl_samples, gw_dl_samples, dl_bytes, dl_errors = _run_load_phase(
        _download_load_worker, target, gateway, phase_count, cancel_event=cancel_event
    )

    ul_samples: list[float] = []
    gw_ul_samples: list[float] = []
    ul_bytes = 0
    ul_errors: list[str] = []
    if not (cancel_event is not None and cancel_event.is_set()):
        ul_samples, gw_ul_samples, ul_bytes, ul_errors = _run_load_phase(
            _upload_load_worker, target, gateway, max(4, phase_count - 2), cancel_event=cancel_event
        )

    all_errors = dl_errors + ul_errors
    duration_ms = int((time.perf_counter() - t_start) * 1000)

    if dl_bytes == 0 and ul_bytes == 0 and all_errors:
        return CheckResult(
            id="bufferbloat",
            name="Bufferbloat",
            status="error",
            summary=f"Load streams failed ({all_errors[0]}); could not measure bufferbloat.",
            metrics={
                "target": target,
                "gateway": gateway,
                "idle_avg_ms": idle_avg,
                "loaded_avg_ms": None,
                "delta_ms": None,
                "bloat_grade": None,
                "download_loaded_avg_ms": None,
                "download_delta_ms": None,
                "download_grade": None,
                "upload_loaded_avg_ms": None,
                "upload_delta_ms": None,
                "upload_grade": None,
                "worst_direction": "unknown",
                "culprit_segment": "unknown",
                "idle_samples_ms": idle_samples,
                "download_samples_ms": [],
                "upload_samples_ms": [],
                "loaded_samples_ms": [],
            },
            duration_ms=duration_ms,
            details=[f"Idle avg: {idle_avg:.1f} ms", f"Load error: {all_errors[0]}"],
            error=all_errors[0],
        )

    dl_avg = round(sum(dl_samples) / len(dl_samples), 1) if dl_samples else None
    ul_avg = round(sum(ul_samples) / len(ul_samples), 1) if ul_samples else None
    dl_delta = round(max(0.0, dl_avg - idle_avg), 1) if dl_avg is not None else None
    ul_delta = round(max(0.0, ul_avg - idle_avg), 1) if ul_avg is not None else None
    dl_grade = compute_bloat_grade(dl_delta) if dl_delta is not None else None
    ul_grade = compute_bloat_grade(ul_delta) if ul_delta is not None else None

    if dl_delta is None and ul_delta is None:
        return CheckResult(
            id="bufferbloat",
            name="Bufferbloat",
            status="warn",
            summary=f"Idle {idle_avg:.1f} ms; loaded pings to {target} all timed out.",
            metrics={
                "target": target,
                "gateway": gateway,
                "idle_avg_ms": idle_avg,
                "loaded_avg_ms": None,
                "delta_ms": None,
                "bloat_grade": "F",
                "download_loaded_avg_ms": None,
                "download_delta_ms": None,
                "download_grade": None,
                "upload_loaded_avg_ms": None,
                "upload_delta_ms": None,
                "upload_grade": None,
                "worst_direction": "unknown",
                "culprit_segment": "unknown",
                "idle_samples_ms": idle_samples,
                "download_samples_ms": [],
                "upload_samples_ms": [],
                "loaded_samples_ms": [],
            },
            duration_ms=duration_ms,
            details=[f"Idle avg: {idle_avg:.1f} ms ({len(idle_samples)}/{idle_count} replies)"],
            error=all_errors[0] if all_errors else "All loaded pings timed out.",
        )

    # Worst-case phase defines overall bufferbloat grade so upload bloat is never hidden.
    if ul_delta is not None and (dl_delta is None or ul_delta > dl_delta):
        delta_ms = ul_delta
        loaded_avg = ul_avg
        loaded_samples = ul_samples
    else:
        delta_ms = dl_delta if dl_delta is not None else 0.0
        loaded_avg = dl_avg
        loaded_samples = dl_samples

    if dl_delta is not None and ul_delta is not None:
        if ul_delta > dl_delta + 5.0:
            worst_direction = "upload"
        elif dl_delta > ul_delta + 5.0:
            worst_direction = "download"
        else:
            worst_direction = "balanced"
    else:
        worst_direction = "upload" if ul_delta is not None else "download"

    gw_dl_delta: float | None = None
    gw_ul_delta: float | None = None
    if gw_idle_avg is not None:
        if gw_dl_samples:
            gw_dl_delta = round(max(0.0, (sum(gw_dl_samples) / len(gw_dl_samples)) - gw_idle_avg), 1)
        if gw_ul_samples:
            gw_ul_delta = round(max(0.0, (sum(gw_ul_samples) / len(gw_ul_samples)) - gw_idle_avg), 1)

    gw_deltas = [d for d in (gw_dl_delta, gw_ul_delta) if d is not None]
    gw_worst_delta = max(gw_deltas) if gw_deltas else None
    if delta_ms < 20.0:
        culprit_segment = "none"
    elif gw_worst_delta is not None:
        if gw_worst_delta >= max(15.0, delta_ms * 0.5):
            culprit_segment = "local_wifi_or_router"
        else:
            culprit_segment = "isp_wan_modem"
    else:
        culprit_segment = "unknown"

    grade = compute_bloat_grade(delta_ms)
    if grade in ("A+", "A", "B"):
        status = "ok"
    elif grade in ("C", "D"):
        status = "warn"
    else:
        status = "fail"

    details = [
        f"Target: {target} (idle avg {idle_avg:.1f} ms)",
    ]
    if dl_avg is not None and dl_delta is not None:
        details.append(f"Download load: {dl_avg:.1f} ms (+{dl_delta:.1f} ms, grade {dl_grade})")
    if ul_avg is not None and ul_delta is not None:
        details.append(f"Upload load: {ul_avg:.1f} ms (+{ul_delta:.1f} ms, grade {ul_grade})")
    if gw_idle_avg is not None:
        details.append(
            f"Gateway delta: idle {gw_idle_avg:.1f} ms, DL +{gw_dl_delta or 0:.1f} ms, UL +{gw_ul_delta or 0:.1f} ms"
        )
    if culprit_segment == "local_wifi_or_router":
        details.append("Likely culprit: local Wi-Fi / router queue.")
    elif culprit_segment == "isp_wan_modem":
        details.append("Likely culprit: ISP modem / WAN uplink queue.")

    dl_txt = f"DL +{dl_delta:.0f} ms" if dl_delta is not None else "DL n/a"
    ul_txt = f"UL +{ul_delta:.0f} ms" if ul_delta is not None else "UL n/a"
    summary = f"Grade {grade}: idle {idle_avg:.1f} ms ({dl_txt} / {ul_txt})"

    return CheckResult(
        id="bufferbloat",
        name="Bufferbloat",
        status=status,
        summary=summary,
        metrics={
            "target": target,
            "gateway": gateway,
            "idle_avg_ms": idle_avg,
            "loaded_avg_ms": loaded_avg,
            "delta_ms": delta_ms,
            "bloat_grade": grade,
            "download_loaded_avg_ms": dl_avg,
            "download_delta_ms": dl_delta,
            "download_grade": dl_grade,
            "upload_loaded_avg_ms": ul_avg,
            "upload_delta_ms": ul_delta,
            "upload_grade": ul_grade,
            "worst_direction": worst_direction,
            "culprit_segment": culprit_segment,
            "gw_idle_avg_ms": gw_idle_avg,
            "gw_dl_delta_ms": gw_dl_delta,
            "gw_ul_delta_ms": gw_ul_delta,
            "idle_samples_ms": idle_samples,
            "download_samples_ms": dl_samples,
            "upload_samples_ms": ul_samples,
            "loaded_samples_ms": loaded_samples,
        },
        duration_ms=duration_ms,
        details=details,
        error=all_errors[0] if all_errors else None,
    )
