"""NetPulse: Zero-dependency Wi-Fi and home network bottleneck diagnostics."""

from __future__ import annotations

from .diagnosis import build_report_insights, diagnose
from .models import (
    CHECK_META_BY_ID,
    CHECK_REGISTRY_META,
    RUN_PROFILES,
    CheckResult,
    DiagnosisItem,
    DiagnosticReport,
)
from .runner import run_diagnostics

__version__ = "0.2.0"

__all__ = [
    "__version__",
    "CHECK_META_BY_ID",
    "CHECK_REGISTRY_META",
    "RUN_PROFILES",
    "CheckResult",
    "DiagnosisItem",
    "DiagnosticReport",
    "build_report_insights",
    "diagnose",
    "run_diagnostics",
]
