"""Diagnostic orchestration runner for NetPulse (sequential or staged parallel)."""

from __future__ import annotations

import importlib
import inspect
import platform
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Callable

from .diagnosis import build_report_insights, diagnose
from .models import CHECK_META_BY_ID, CHECK_REGISTRY_META, CheckResult, DiagnosticReport

EventCallback = Callable[[str, dict[str, Any]], None]

_FALLBACK_IMPORTS: dict[str, tuple[str, str]] = {
    "wifi_link": ("netpulse.checks.wifi_link", "run_wifi_link"),
    "channel_scan": ("netpulse.checks.channel_scan", "run_channel_scan"),
    "gateway_ping": ("netpulse.checks.ping_jitter", "run_gateway_ping"),
    "internet_ping": ("netpulse.checks.ping_jitter", "run_internet_ping"),
    "bufferbloat": ("netpulse.checks.bufferbloat", "run_bufferbloat"),
    "traceroute": ("netpulse.checks.traceroute", "run_traceroute"),
    "net_env": ("netpulse.checks.net_env", "run_net_env"),
    "dns_bench": ("netpulse.checks.dns_bench", "run_dns_bench"),
    "speed_test": ("netpulse.checks.speed_test", "run_speed_test"),
    "bandwidth": ("netpulse.checks.bandwidth", "run_bandwidth"),
}

_PARALLEL_STAGE2_IDS = frozenset(
    {"channel_scan", "gateway_ping", "internet_ping", "traceroute", "net_env", "dns_bench"}
)
_ISOLATED_STAGE3_ORDER = ("bandwidth", "speed_test", "bufferbloat")


def _resolve_check_fn(check_id: str) -> Callable[..., CheckResult]:
    """Dynamically resolve a check runner callable by check ID."""
    try:
        checks_pkg = importlib.import_module("netpulse.checks")
        getter = getattr(checks_pkg, "get_check_fn", None)
        if callable(getter):
            fn = getter(check_id)
            if callable(fn):
                return fn
    except Exception:
        pass

    target = _FALLBACK_IMPORTS.get(check_id)
    if target is None:
        raise ValueError(f"Unknown check ID: {check_id}")

    module_name, func_name = target
    mod = importlib.import_module(module_name)
    fn = getattr(mod, func_name, None)
    if not callable(fn):
        raise AttributeError(f"Callable '{func_name}' not found in '{module_name}'")
    return fn


def _accepts_kwarg(fn: Callable[..., Any], kwarg_name: str) -> bool:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    return kwarg_name in sig.parameters or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )


def _build_kwargs(
    check_id: str,
    quick: bool,
    wifi_metrics: dict[str, Any] | None,
    fn: Callable[..., Any] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    if check_id == "gateway_ping":
        kwargs = {"count": 8 if quick else 20}
    elif check_id == "internet_ping":
        kwargs = {"count": 8 if quick else 15}
    elif check_id == "bufferbloat":
        kwargs = {"idle_count": 5, "loaded_count": 6} if quick else {"idle_count": 8, "loaded_count": 10}
    elif check_id == "traceroute":
        kwargs = {"max_hops": 10 if quick else 12}
    elif check_id == "speed_test":
        kwargs = (
            {"download_bytes": 3_000_000, "upload_bytes": 1_000_000, "streams": 3}
            if quick
            else {"download_bytes": 8_000_000, "upload_bytes": 2_000_000, "streams": 4}
        )
    elif check_id == "bandwidth":
        kwargs = {"sample_seconds": 1.8 if quick else 3.0}
    elif check_id == "channel_scan" and wifi_metrics:
        channel = wifi_metrics.get("channel")
        ssid = wifi_metrics.get("ssid")
        band = wifi_metrics.get("band")
        if channel is not None:
            kwargs["current_channel"] = channel
        if ssid:
            kwargs["current_ssid"] = ssid
        if band == "6 GHz":
            kwargs["current_band"] = band

    if cancel_event is not None and fn is not None and _accepts_kwarg(fn, "cancel_event"):
        kwargs["cancel_event"] = cancel_event
    return kwargs


def _dedupe_ids(check_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for cid in check_ids:
        key = str(cid).strip()
        if not key or key in seen:
            continue
        seen.add(key)
        ordered.append(key)
    return ordered


def _execute_single(
    cid: str,
    index: int,
    total: int,
    quick: bool,
    wifi_metrics: dict[str, Any] | None,
    cancel_event: threading.Event | None,
    emit: Callable[[str, dict[str, Any]], None],
) -> CheckResult:
    meta = CHECK_META_BY_ID.get(cid)
    cname = meta["name"] if meta else cid

    if cancel_event is not None and cancel_event.is_set():
        res = CheckResult(
            id=cid,
            name=cname,
            status="skipped",
            summary="Cancelled by user.",
            duration_ms=0,
        )
        emit("check_done", res.to_dict())
        return res

    emit("check_start", {"id": cid, "name": cname, "index": index, "total": total})
    t0 = time.perf_counter()

    if meta is None:
        result = CheckResult(
            id=cid,
            name=cname,
            status="error",
            summary=f"Unknown check ID: {cid}",
            error=f"Unknown check ID: {cid}",
            duration_ms=0,
        )
    else:
        try:
            fn = _resolve_check_fn(cid)
            kwargs = _build_kwargs(
                cid,
                quick=quick,
                wifi_metrics=wifi_metrics,
                fn=fn,
                cancel_event=cancel_event,
            )
            result = fn(**kwargs)
            if not isinstance(result, CheckResult):
                raise TypeError(f"Check '{cid}' returned {type(result).__name__}, expected CheckResult")
            if not result.duration_ms:
                result.duration_ms = int(round((time.perf_counter() - t0) * 1000))
        except Exception as exc:
            elapsed = int(round((time.perf_counter() - t0) * 1000))
            result = CheckResult(
                id=cid,
                name=cname,
                status="error",
                summary=str(exc) or exc.__class__.__name__,
                duration_ms=elapsed,
                error=str(exc) or exc.__class__.__name__,
            )

    emit("check_done", result.to_dict())
    return result


def run_diagnostics(
    check_ids: list[str] | None = None,
    quick: bool = False,
    on_event: EventCallback | None = None,
    *,
    profile: str = "full",
    parallel: bool = False,
    cancel_event: threading.Event | None = None,
) -> DiagnosticReport:
    """Execute selected diagnostic checks, interpret results, and return a report."""
    if check_ids is None:
        selected = [item["id"] for item in CHECK_REGISTRY_META]
    else:
        selected = _dedupe_ids(list(check_ids))

    total = len(selected)
    emit_lock = threading.Lock()

    def emit(event_name: str, payload: dict[str, Any]) -> None:
        if on_event is None:
            return
        with emit_lock:
            on_event(event_name, payload)

    results_by_id: dict[str, CheckResult] = {}
    wifi_metrics: dict[str, Any] | None = None

    if not parallel:
        for index, cid in enumerate(selected, start=1):
            res = _execute_single(cid, index, total, quick, wifi_metrics, cancel_event, emit)
            results_by_id[cid] = res
            if cid == "wifi_link" and res.status not in ("error", "skipped"):
                wifi_metrics = res.metrics or None
    else:
        seq_counter = 0
        # Stage 1: wifi_link first so channel_scan receives channel/SSID/band
        if "wifi_link" in selected:
            seq_counter += 1
            res = _execute_single("wifi_link", seq_counter, total, quick, None, cancel_event, emit)
            results_by_id["wifi_link"] = res
            if res.status not in ("error", "skipped"):
                wifi_metrics = res.metrics or None

        # Stage 2: non-interfering probes in parallel
        stage2 = [cid for cid in selected if cid in _PARALLEL_STAGE2_IDS and cid not in results_by_id]
        if stage2:
            with ThreadPoolExecutor(max_workers=min(4, len(stage2))) as pool:
                futs = {}
                for cid in stage2:
                    seq_counter += 1
                    futs[
                        pool.submit(
                            _execute_single,
                            cid,
                            seq_counter,
                            total,
                            quick,
                            wifi_metrics,
                            cancel_event,
                            emit,
                        )
                    ] = cid
                for fut in as_completed(futs):
                    cid = futs[fut]
                    results_by_id[cid] = fut.result()

        # Stage 3: isolated bandwidth / speed / bufferbloat probes sequentially
        stage3 = [cid for cid in _ISOLATED_STAGE3_ORDER if cid in selected and cid not in results_by_id]
        stage3.extend(cid for cid in selected if cid not in results_by_id and cid not in stage3)
        for cid in stage3:
            seq_counter += 1
            results_by_id[cid] = _execute_single(
                cid, seq_counter, total, quick, wifi_metrics, cancel_event, emit
            )

    results = [results_by_id[cid] for cid in selected]
    grade, score, headline, findings = diagnose(results)
    subscores, workloads, topology = build_report_insights(results, score)

    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    hostname = socket.gethostname()
    os_info = f"{platform.system()} {platform.release()} ({platform.version()})"

    report = DiagnosticReport(
        timestamp=timestamp,
        hostname=hostname,
        os_info=os_info,
        grade=grade,
        score=score,
        headline=headline,
        checks=results,
        findings=findings,
        subscores=subscores,
        workloads=workloads,
        topology=topology,
        profile=profile,
    )

    emit("report_done", report.to_dict())
    return report
