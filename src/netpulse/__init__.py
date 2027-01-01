"""NetPulse: Zero-dependency Windows Wi-Fi and network bottleneck diagnostics."""

from __future__ import annotations

from .diagnosis import diagnose
from .models import (
    CHECK_META_BY_ID,
    CHECK_REGISTRY_META,
    CheckResult,
    DiagnosisItem,
    DiagnosticReport,
)
from .runner import run_diagnostics

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "CHECK_META_BY_ID",
    "CHECK_REGISTRY_META",
    "CheckResult",
    "DiagnosisItem",
    "DiagnosticReport",
    "diagnose",
    "run_diagnostics",
]
