"""Shared data models and registry metadata for NetPulse."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

VALID_STATUSES = ("ok", "warn", "fail", "error", "skipped")
VALID_SEVERITIES = ("high", "medium", "low", "info")


@dataclass
class CheckResult:
    """Structured result emitted by a single diagnostic check."""

    id: str
    name: str
    status: str  # "ok" | "warn" | "fail" | "error" | "skipped"
    summary: str
    metrics: dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0
    details: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DiagnosisItem:
    """A single interpreted bottleneck finding and recommendation."""

    severity: str  # "high" | "medium" | "low" | "info"
    category: str
    title: str
    detail: str
    recommendation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DiagnosticReport:
    """Complete diagnostic report aggregating checks, insights, and findings."""

    timestamp: str
    hostname: str
    os_info: str
    grade: str  # "A" | "B" | "C" | "D" | "F"
    score: int  # 0..100
    headline: str
    checks: list[CheckResult] = field(default_factory=list)
    findings: list[DiagnosisItem] = field(default_factory=list)
    subscores: dict[str, int] = field(default_factory=dict)
    workloads: list[dict[str, Any]] = field(default_factory=list)
    topology: list[dict[str, Any]] = field(default_factory=list)
    profile: str = "full"

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "hostname": self.hostname,
            "os_info": self.os_info,
            "grade": self.grade,
            "score": self.score,
            "headline": self.headline,
            "profile": self.profile,
            "subscores": dict(self.subscores),
            "workloads": [dict(w) for w in self.workloads],
            "topology": [dict(n) for n in self.topology],
            "checks": [c.to_dict() for c in self.checks],
            "findings": [f.to_dict() for f in self.findings],
        }


CHECK_REGISTRY_META: list[dict[str, Any]] = [
    {
        "id": "wifi_link",
        "name": "Wi-Fi Link",
        "description": "Adapter, radio standard, band, channel, estimated width, signal, and link rates.",
        "default_enabled": True,
    },
    {
        "id": "channel_scan",
        "name": "Channel Overlap",
        "description": "Nearby Wi-Fi networks, RF spectrum overlap, and cleanest channel suggestion.",
        "default_enabled": True,
    },
    {
        "id": "gateway_ping",
        "name": "Gateway Ping & Jitter",
        "description": "Local router latency, p50/p95, packet loss, jitter, and spike analysis.",
        "default_enabled": True,
    },
    {
        "id": "internet_ping",
        "name": "Internet Ping",
        "description": "Latency, p50/p95, jitter, and loss to Cloudflare (1.1.1.1) and Google (8.8.8.8).",
        "default_enabled": True,
    },
    {
        "id": "bufferbloat",
        "name": "Bufferbloat",
        "description": "Bidirectional download/upload loaded latency, culprit segment, and SQM limits.",
        "default_enabled": True,
    },
    {
        "id": "traceroute",
        "name": "Traceroute",
        "description": "Short hop-by-hop route separating home router, CGNAT, ISP entry, and upstream latency.",
        "default_enabled": True,
    },
    {
        "id": "net_env",
        "name": "IPv6, NAT & Path MTU",
        "description": "Dual-stack IPv6 readiness, CGNAT / Double-NAT detection, and Path MTU fragmentation probe.",
        "default_enabled": True,
    },
    {
        "id": "dns_bench",
        "name": "DNS Benchmark",
        "description": "UDP query speed, NXDOMAIN hijack test, DNSSEC validation, and DoH comparison.",
        "default_enabled": True,
    },
    {
        "id": "speed_test",
        "name": "Speed Test",
        "description": "Multi-stream HTTP download/upload throughput curve, p90 speed, and edge PoP info.",
        "default_enabled": True,
    },
    {
        "id": "bandwidth",
        "name": "Background Traffic",
        "description": "Active adapter throughput sample and top processes by active connections.",
        "default_enabled": True,
    },
]

CHECK_META_BY_ID: dict[str, dict[str, Any]] = {
    item["id"]: item for item in CHECK_REGISTRY_META
}

RUN_PROFILES: dict[str, dict[str, Any]] = {
    "full": {
        "id": "full",
        "name": "Full Audit",
        "quick": False,
        "checks": None,
    },
    "quick": {
        "id": "quick",
        "name": "Quick Check",
        "quick": True,
        "checks": None,
    },
    "gaming": {
        "id": "gaming",
        "name": "Gaming & Calls",
        "quick": False,
        "checks": [
            "wifi_link",
            "gateway_ping",
            "internet_ping",
            "bufferbloat",
            "traceroute",
            "net_env",
        ],
    },
    "wifi": {
        "id": "wifi",
        "name": "Wi-Fi & Radio",
        "quick": False,
        "checks": [
            "wifi_link",
            "channel_scan",
            "gateway_ping",
            "speed_test",
        ],
    },
    "isp": {
        "id": "isp",
        "name": "ISP & WAN Evidence",
        "quick": False,
        "checks": [
            "gateway_ping",
            "internet_ping",
            "traceroute",
            "net_env",
            "bufferbloat",
            "dns_bench",
            "speed_test",
        ],
    },
}
