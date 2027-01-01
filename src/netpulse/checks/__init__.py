"""Network diagnostic check registry and exports."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any

from netpulse.checks.channel_scan import run_channel_scan
from netpulse.checks.ping_jitter import (
    get_default_gateway,
    run_gateway_ping,
    run_internet_ping,
)
from netpulse.checks.traceroute import run_traceroute
from netpulse.checks.wifi_link import run_wifi_link

try:
    from netpulse.checks.dns_bench import run_dns_bench
except ImportError:
    run_dns_bench = None  # type: ignore[assignment]

try:
    from netpulse.checks.speed_test import run_speed_test
except ImportError:
    run_speed_test = None  # type: ignore[assignment]

try:
    from netpulse.checks.bufferbloat import run_bufferbloat
except ImportError:
    run_bufferbloat = None  # type: ignore[assignment]

try:
    from netpulse.checks.bandwidth import run_bandwidth
except ImportError:
    run_bandwidth = None  # type: ignore[assignment]

try:
    from netpulse.checks.net_env import run_net_env
except ImportError:
    run_net_env = None  # type: ignore[assignment]

_CHECK_IMPORT_SPECS: dict[str, tuple[str, str]] = {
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

CHECKS_MAP: dict[str, Callable[..., Any]] = {
    "wifi_link": run_wifi_link,
    "channel_scan": run_channel_scan,
    "gateway_ping": run_gateway_ping,
    "internet_ping": run_internet_ping,
    "traceroute": run_traceroute,
}
if run_bufferbloat is not None:
    CHECKS_MAP["bufferbloat"] = run_bufferbloat
if run_net_env is not None:
    CHECKS_MAP["net_env"] = run_net_env
if run_dns_bench is not None:
    CHECKS_MAP["dns_bench"] = run_dns_bench
if run_speed_test is not None:
    CHECKS_MAP["speed_test"] = run_speed_test
if run_bandwidth is not None:
    CHECKS_MAP["bandwidth"] = run_bandwidth


def get_check_fn(check_id: str) -> Callable[..., Any]:
    """Return the runner callable for `check_id`, lazily importing sibling modules."""
    if check_id in CHECKS_MAP:
        return CHECKS_MAP[check_id]
    if check_id not in _CHECK_IMPORT_SPECS:
        raise KeyError(f"Unknown check ID: {check_id!r}")
    module_name, attr_name = _CHECK_IMPORT_SPECS[check_id]
    module = importlib.import_module(module_name)
    fn = getattr(module, attr_name)
    CHECKS_MAP[check_id] = fn
    return fn


__all__ = [
    "CHECKS_MAP",
    "get_check_fn",
    "get_default_gateway",
    "run_wifi_link",
    "run_channel_scan",
    "run_gateway_ping",
    "run_internet_ping",
    "run_traceroute",
    "run_net_env",
    "run_dns_bench",
    "run_speed_test",
    "run_bufferbloat",
    "run_bandwidth",
]
