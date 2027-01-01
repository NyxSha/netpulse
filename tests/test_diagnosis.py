"""Unit tests for diagnosis rules, runner handoff/isolation, and exporters."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from netpulse.diagnosis import diagnose
from netpulse.exporters import export_html, export_json, export_markdown
from netpulse.models import CheckResult, DiagnosisItem, DiagnosticReport
from netpulse.runner import run_diagnostics


def _healthy_checks() -> list[CheckResult]:
    return [
        CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="ok",
            summary="Home_5G — 5 GHz, ch 36, ~80 MHz, 86%, Rx 866 / Tx 866 Mbps",
            metrics={
                "adapter": "Intel Wi-Fi 6",
                "state": "connected",
                "ssid": "Home_5G",
                "radio_type": "802.11ax",
                "band": "5 GHz",
                "channel": 36,
                "est_width_mhz": 80,
                "rx_mbps": 866.0,
                "tx_mbps": 866.0,
                "signal_pct": 86,
                "est_rssi_dbm": -57,
            },
        ),
        CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="ok",
            summary="3 AP(s) across 3 channel(s); ch 36: 0 co / 0 adj",
            metrics={
                "current_channel": 36,
                "co_channel_count": 0,
                "adjacent_count": 0,
                "recommended_channel": 36,
            },
        ),
        CheckResult(
            id="gateway_ping",
            name="Gateway Ping & Jitter",
            status="ok",
            summary="192.168.1.1: avg 1.5 ms, max 3 ms, jitter 0.4 ms, loss 0%",
            metrics={"loss_pct": 0.0, "avg_ms": 1.5, "max_ms": 3.0, "jitter_ms": 0.4, "spikes": 0},
        ),
        CheckResult(
            id="internet_ping",
            name="Internet Ping",
            status="ok",
            summary="1.1.1.1: avg 14 ms, jitter 1.2 ms, loss 0%",
            metrics={"loss_pct": 0.0, "avg_ms": 14.0, "max_ms": 18.0, "jitter_ms": 1.2},
        ),
        CheckResult(
            id="bufferbloat",
            name="Bufferbloat",
            status="ok",
            summary="Grade A: idle 14.0 ms -> loaded 21.0 ms (+7.0 ms)",
            metrics={"idle_avg_ms": 14.0, "loaded_avg_ms": 21.0, "delta_ms": 7.0, "bloat_grade": "A"},
        ),
        CheckResult(
            id="traceroute",
            name="Traceroute",
            status="ok",
            summary="6 hop(s) to 1.1.1.1",
            metrics={"router_ms": 1.5, "isp_entry_ms": 8.0, "max_jump_ms": 9.0, "max_jump_hop": 3},
        ),
        CheckResult(
            id="dns_bench",
            name="DNS Benchmark",
            status="ok",
            summary="Fastest DNS: Cloudflare (1.1.1.1) at 12.0 ms avg",
            metrics={
                "system_dns": "1.1.1.1",
                "fastest_label": "Cloudflare",
                "fastest_ip": "1.1.1.1",
                "fastest_ms": 12.0,
                "results": [{"label": "Cloudflare", "ip": "1.1.1.1", "avg_ms": 12.0, "is_system": True}],
            },
        ),
        CheckResult(
            id="speed_test",
            name="Speed Test",
            status="ok",
            summary="Down 420.0 Mbps / Up 50.0 Mbps / TTFB 22 ms",
            metrics={"download_mbps": 420.0, "upload_mbps": 50.0, "ttfb_ms": 22.0},
        ),
        CheckResult(
            id="bandwidth",
            name="Background Traffic",
            status="ok",
            summary="Wi-Fi: down 25.0 kbps / up 10.0 kbps",
            metrics={"down_kbps": 25.0, "up_kbps": 10.0, "top_processes": []},
        ),
    ]


class TestDiagnosisEngine(unittest.TestCase):
    def test_healthy_network_gets_grade_a(self) -> None:
        grade, score, headline, findings = diagnose(_healthy_checks())
        self.assertEqual(grade, "A")
        self.assertEqual(score, 100)
        self.assertEqual(findings, [])
        self.assertIn("healthy", headline.lower())

    def test_degraded_multi_bottleneck_network_sorted_findings(self) -> None:
        checks = [
            CheckResult(
                id="wifi_link",
                name="Wi-Fi Link",
                status="warn",
                summary="2.4 GHz narrow weak",
                metrics={
                    "state": "connected",
                    "radio_type": "802.11n",
                    "band": "2.4 GHz",
                    "channel": 6,
                    "est_width_mhz": 20,
                    "rx_mbps": 54.0,
                    "tx_mbps": 48.0,
                    "signal_pct": 35,
                    "est_rssi_dbm": -82,
                },
            ),
            CheckResult(
                id="channel_scan",
                name="Channel Overlap",
                status="warn",
                summary="congested",
                metrics={
                    "current_channel": 6,
                    "co_channel_count": 5,
                    "adjacent_count": 3,
                    "recommended_channel": 11,
                },
            ),
            CheckResult(
                id="gateway_ping",
                name="Gateway Ping & Jitter",
                status="fail",
                summary="loss and spikes",
                metrics={"loss_pct": 10.0, "avg_ms": 18.0, "max_ms": 95.0, "jitter_ms": 22.0},
            ),
            CheckResult(
                id="bufferbloat",
                name="Bufferbloat",
                status="fail",
                summary="severe bloat",
                metrics={"idle_avg_ms": 15.0, "loaded_avg_ms": 145.0, "delta_ms": 130.0, "bloat_grade": "F"},
            ),
            CheckResult(
                id="dns_bench",
                name="DNS Benchmark",
                status="warn",
                summary="slow system dns",
                metrics={
                    "system_dns": "192.168.1.1",
                    "fastest_label": "Cloudflare",
                    "fastest_ip": "1.1.1.1",
                    "fastest_ms": 14.0,
                    "results": [
                        {"label": "Cloudflare", "ip": "1.1.1.1", "avg_ms": 14.0, "is_system": False},
                        {"label": "System DNS", "ip": "192.168.1.1", "avg_ms": 50.0, "is_system": True},
                    ],
                },
            ),
            CheckResult(
                id="bandwidth",
                name="Background Traffic",
                status="warn",
                summary="busy",
                metrics={
                    "down_kbps": 1200.0,
                    "up_kbps": 300.0,
                    "top_processes": [{"name": "steam", "connections": 9}],
                },
            ),
        ]

        grade, score, headline, findings = diagnose(checks)
        self.assertEqual(grade, "F")
        self.assertLess(score, 40)
        self.assertIn("Primary bottleneck:", headline)
        self.assertGreaterEqual(len(findings), 6)

        sev_rank = {"high": 0, "medium": 1, "low": 2, "info": 3}
        ranks = [sev_rank[f.severity] for f in findings]
        self.assertEqual(ranks, sorted(ranks))

    def test_rule_24ghz_single_stream(self) -> None:
        check = CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="warn",
            summary="2.4 GHz",
            metrics={
                "state": "connected",
                "radio_type": "802.11n",
                "band": "2.4 GHz",
                "est_width_mhz": 20,
                "rx_mbps": 72.0,
                "tx_mbps": 65.0,
                "signal_pct": 80,
            },
        )
        grade, score, _headline, findings = diagnose([check])
        self.assertEqual(grade, "B")
        self.assertEqual(score, 86)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].category, "wifi_link")
        self.assertEqual(findings[0].severity, "medium")
        self.assertIn("2.4 GHz", findings[0].title)

    def test_rule_channel_congestion(self) -> None:
        check = CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="warn",
            summary="overlap",
            metrics={
                "current_channel": 6,
                "co_channel_count": 3,
                "adjacent_count": 2,
                "recommended_channel": 1,
            },
        )
        _grade, score, _headline, findings = diagnose([check])
        self.assertLess(score, 100)
        self.assertEqual(findings[0].category, "channel_scan")
        self.assertEqual(findings[0].severity, "high")
        self.assertIn("channel 1", findings[0].recommendation)

    def test_rule_gateway_loss_and_spikes(self) -> None:
        check = CheckResult(
            id="gateway_ping",
            name="Gateway Ping & Jitter",
            status="warn",
            summary="unstable",
            metrics={"loss_pct": 2.5, "avg_ms": 5.0, "max_ms": 55.0, "jitter_ms": 12.0},
        )
        _grade, score, _headline, findings = diagnose([check])
        self.assertEqual(len(findings), 2)
        titles = [f.title.lower() for f in findings]
        self.assertTrue(any("packet loss" in t for t in titles))
        self.assertTrue(any("unstable" in t for t in titles))
        self.assertLess(score, 85)

    def test_rule_bufferbloat_levels(self) -> None:
        for delta, expected_sev in [(20.0, "low"), (45.0, "medium"), (95.0, "high")]:
            check = CheckResult(
                id="bufferbloat",
                name="Bufferbloat",
                status="warn",
                summary="bloat",
                metrics={"idle_avg_ms": 12.0, "loaded_avg_ms": 12.0 + delta, "delta_ms": delta, "bloat_grade": "D"},
            )
            _grade, _score, _headline, findings = diagnose([check])
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].severity, expected_sev)

    def test_rule_slow_dns(self) -> None:
        check = CheckResult(
            id="dns_bench",
            name="DNS Benchmark",
            status="warn",
            summary="slow",
            metrics={
                "system_dns": "192.168.1.1",
                "fastest_label": "Cloudflare",
                "fastest_ip": "1.1.1.1",
                "fastest_ms": 11.0,
                "results": [
                    {"label": "Cloudflare", "ip": "1.1.1.1", "avg_ms": 11.0, "is_system": False},
                    {"label": "System DNS", "ip": "192.168.1.1", "avg_ms": 80.0, "is_system": True},
                ],
            },
        )
        _grade, _score, _headline, findings = diagnose([check])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].category, "dns_bench")
        self.assertEqual(findings[0].severity, "medium")
        self.assertIn("1.1.1.1", findings[0].recommendation)

    def test_rule_background_traffic(self) -> None:
        check = CheckResult(
            id="bandwidth",
            name="Background Traffic",
            status="warn",
            summary="busy",
            metrics={
                "down_kbps": 620.0,
                "up_kbps": 180.0,
                "top_processes": [{"name": "chrome", "connections": 12}],
            },
        )
        _grade, score, _headline, findings = diagnose([check])
        self.assertEqual(score, 94)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].category, "bandwidth")
        self.assertIn("kbps", findings[0].detail)
        self.assertIn("chrome", findings[0].detail)


class TestRunnerOrchestration(unittest.TestCase):
    def test_wifi_handoff_and_exception_isolation(self) -> None:
        captured_scan_kwargs: dict[str, object] = {}
        events: list[tuple[str, dict]] = []

        def fake_wifi() -> CheckResult:
            return CheckResult(
                id="wifi_link",
                name="Wi-Fi Link",
                status="ok",
                summary="Connected",
                metrics={"channel": 6, "ssid": "LabWiFi", "band": "2.4 GHz", "rx_mbps": 144.0, "signal_pct": 80},
            )

        def fake_scan(**kwargs: object) -> CheckResult:
            captured_scan_kwargs.update(kwargs)
            return CheckResult(
                id="channel_scan",
                name="Channel Overlap",
                status="ok",
                summary="Clean",
                metrics={"current_channel": kwargs.get("current_channel"), "co_channel_count": 0, "adjacent_count": 0},
            )

        def failing_dns() -> CheckResult:
            raise RuntimeError("simulated UDP socket failure")

        fake_map = {
            "wifi_link": fake_wifi,
            "channel_scan": fake_scan,
            "dns_bench": failing_dns,
        }

        with patch("netpulse.runner._resolve_check_fn", side_effect=lambda cid: fake_map[cid]):
            report = run_diagnostics(
                check_ids=["wifi_link", "channel_scan", "dns_bench"],
                quick=True,
                on_event=lambda name, payload: events.append((name, payload)),
            )

        self.assertEqual(captured_scan_kwargs, {"current_channel": 6, "current_ssid": "LabWiFi"})
        self.assertEqual([c.id for c in report.checks], ["wifi_link", "channel_scan", "dns_bench"])
        self.assertEqual(report.checks[0].status, "ok")
        self.assertEqual(report.checks[1].status, "ok")
        self.assertEqual(report.checks[2].status, "error")
        self.assertIn("simulated UDP socket failure", report.checks[2].error or "")

        event_names = [e[0] for e in events]
        self.assertEqual(
            event_names,
            [
                "check_start",
                "check_done",
                "check_start",
                "check_done",
                "check_start",
                "check_done",
                "report_done",
            ],
        )


class TestExporters(unittest.TestCase):
    def _sample_report(self) -> DiagnosticReport:
        return DiagnosticReport(
            timestamp="2027-01-01T12:00:00+00:00",
            hostname="host<script>alert(1)</script>",
            os_info="Windows 11",
            grade="C",
            score=72,
            headline="Primary bottleneck: High latency & <jitter>.",
            checks=[
                CheckResult(
                    id="wifi_link",
                    name="Wi-Fi | Link",
                    status="warn",
                    summary="SSID <bad> | 2.4 GHz",
                    duration_ms=42,
                    details=["Detail with <b>tag</b> & pipe |"],
                    error="Err <x>",
                )
            ],
            findings=[
                DiagnosisItem(
                    severity="high",
                    category="wifi_link",
                    title="Bad <signal> & noise",
                    detail="Signal < 40%",
                    recommendation="Switch to 5 GHz & test <wired>",
                )
            ],
        )

    def test_export_json(self) -> None:
        report = self._sample_report()
        raw = export_json(report)
        parsed = json.loads(raw)
        self.assertEqual(parsed["grade"], "C")
        self.assertEqual(parsed["score"], 72)
        self.assertEqual(len(parsed["checks"]), 1)
        self.assertEqual(len(parsed["findings"]), 1)

    def test_export_markdown(self) -> None:
        md = export_markdown(self._sample_report())
        self.assertIn("# NetPulse Diagnostic Report", md)
        self.assertIn("**C** (72/100)", md)
        self.assertIn("Wi-Fi \\| Link", md)
        self.assertIn("SSID <bad> \\| 2.4 GHz", md)
        self.assertIn("[HIGH] Bad <signal> & noise", md)

    def test_export_html_escapes_untrusted_text(self) -> None:
        doc = export_html(self._sample_report())
        self.assertIn("<!DOCTYPE html>", doc)
        self.assertNotIn("<script>alert(1)</script>", doc)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", doc)
        self.assertNotIn("<b>tag</b>", doc)
        self.assertIn("&lt;b&gt;tag&lt;/b&gt;", doc)
        self.assertIn("Err &lt;x&gt;", doc)
        self.assertIn("Bad &lt;signal&gt; &amp; noise", doc)


if __name__ == "__main__":
    unittest.main()
