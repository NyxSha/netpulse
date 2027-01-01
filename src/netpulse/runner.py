"""Diagnostic orchestration runner for NetPulse."""

from __future__ import annotations

import importlib
import platform
import socket
import time
from datetime import datetime, timezone
from typing import Any, Callable

from .diagnosis import diagnose
from .models import CHECK_META_BY_ID, CHECK_REGISTRY_META, CheckResult, DiagnosticReport

EventCallback = Callable[[str, dict[str, Any]], None]

_FALLBACK_IMPORTS: dict[str, tuple[str, str]] = {
    "wifi_link": ("netpulse.checks.wifi_link", "run_wifi_link"),
    "channel_scan": ("netpulse.checks.channel_scan", "run_channel_scan"),
    "gateway_ping": ("netpulse.checks.ping_jitter", "run_gateway_ping"),
    "internet_ping": ("netpulse.checks.ping_jitter", "run_internet_ping"),
    "bufferbloat": ("netpulse.checks.bufferbloat", "run_bufferbloat"),
    "traceroute": ("netpulse.checks.traceroute", "run_traceroute"),
    "dns_bench": ("netpulse.checks.dns_bench", "run_dns_bench"),
    "speed_test": ("netpulse.checks.speed_test", "run_speed_test"),
    "bandwidth": ("netpulse.checks.bandwidth", "run_bandwidth"),
}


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


def _build_kwargs(
    check_id: str,
    quick: bool,
    wifi_metrics: dict[str, Any] | None,
) -> dict[str, Any]:
    if check_id == "gateway_ping":
        return {"count": 8 if quick else 20}
    if check_id == "internet_ping":
        return {"count": 8 if quick else 15}
    if check_id == "bufferbloat":
        return {"idle_count": 5, "loaded_count": 6} if quick else {"idle_count": 8, "loaded_count": 10}
    if check_id == "traceroute":
        return {"max_hops": 10 if quick else 12}
    if check_id == "speed_test":
        return (
            {"download_bytes": 3_000_000, "upload_bytes": 1_000_000}
            if quick
            else {"download_bytes": 8_000_000, "upload_bytes": 2_000_000}
        )
    if check_id == "bandwidth":
        return {"sample_seconds": 2.0 if quick else 3.0}
    if check_id == "channel_scan" and wifi_metrics:
        kwargs: dict[str, Any] = {}
        channel = wifi_metrics.get("channel")
        ssid = wifi_metrics.get("ssid")
        if channel is not None:
            kwargs["current_channel"] = channel
        if ssid:
            kwargs["current_ssid"] = ssid
        return kwargs
    return {}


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


def run_diagnostics(
    check_ids: list[str] | None = None,
    quick: bool = False,
    on_event: EventCallback | None = None,
) -> DiagnosticReport:
    """Execute selected diagnostic checks, interpret results, and return a report."""
    if check_ids is None:
        selected = [item["id"] for item in CHECK_REGISTRY_META]
    else:
        selected = _dedupe_ids(list(check_ids))

    total = len(selected)
    results: list[CheckResult] = []
    wifi_metrics: dict[str, Any] | None = None

    for index, cid in enumerate(selected, start=1):
        meta = CHECK_META_BY_ID.get(cid)
        cname = meta["name"] if meta else cid

        if on_event is not None:
            on_event(
                "check_start",
                {"id": cid, "name": cname, "index": index, "total": total},
            )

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
                kwargs = _build_kwargs(cid, quick=quick, wifi_metrics=wifi_metrics)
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

        if cid == "wifi_link" and result.status not in ("error", "skipped"):
            wifi_metrics = result.metrics or None

        results.append(result)

        if on_event is not None:
            on_event("check_done", result.to_dict())

    grade, score, headline, findings = diagnose(results)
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
    )

    if on_event is not None:
        on_event("report_done", report.to_dict())

    return report
