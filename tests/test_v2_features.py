"""Unit and integration tests for NetPulse v0.2.0 features."""

from __future__ import annotations

import http.client
import json
import threading
import unittest
from io import StringIO
from unittest.mock import patch

from netpulse.checks.channel_scan import _pick_recommended_channel, parse_channel_scan
from netpulse.checks.net_env import analyze_nat
from netpulse.checks.ping_jitter import parse_ping_output
from netpulse.checks.traceroute import classify_ip_scope, parse_traceroute
from netpulse.checks.wifi_link import parse_wifi_interface
from netpulse.cli import main as cli_main
from netpulse.diagnosis import build_report_insights, diagnose
from netpulse.exporters import export_html, export_isp_ticket, export_json, export_markdown
from netpulse.history import HistoryDB, compare_report_dicts
from netpulse.models import CheckResult, DiagnosisItem, DiagnosticReport
from netpulse.privacy import redact_report
from netpulse.runner import run_diagnostics
from netpulse.ui.server import create_server
from netpulse.watch import WatchSession, render_sparkline


def _sample_v2_report(score: int = 84, grade: str = "B", dl: float = 120.0, ping: float = 18.0) -> DiagnosticReport:
    checks = [
        CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="ok",
            summary="MySecretHomeWiFi — 5 GHz, ch 36, 86%",
            metrics={
                "ssid": "MySecretHomeWiFi",
                "bssid": "aa:bb:cc:dd:ee:ff",
                "band": "5 GHz",
                "channel": 36,
                "signal_pct": 86,
                "est_rssi_dbm": -57,
                "rx_mbps": 1201.0,
                "tx_mbps": 866.0,
                "radio_type": "802.11ax",
                "wifi_gen": "Wi-Fi 6",
            },
        ),
        CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="ok",
            summary="2 APs",
            metrics={
                "current_channel": 36,
                "current_ssid": "MySecretHomeWiFi",
                "networks": [
                    {"ssid": "MySecretHomeWiFi", "bssid": "11:22:33:44:55:66", "channel": 36, "signal_pct": 86, "band": "5 GHz"},
                    {"ssid": "BobNextDoor", "bssid": "99:88:77:66:55:44", "channel": 44, "signal_pct": 55, "band": "5 GHz"},
                ],
            },
        ),
        CheckResult(
            id="gateway_ping",
            name="Gateway Ping & Jitter",
            status="ok",
            summary="192.168.1.1: avg 2.0 ms",
            metrics={"target": "192.168.1.1", "avg_ms": 2.0, "p95_ms": 4.0, "jitter_ms": 0.5, "loss_pct": 0.0, "samples_ms": [2.0, 2.0, 3.0]},
        ),
        CheckResult(
            id="internet_ping",
            name="Internet Ping",
            status="ok",
            summary=f"1.1.1.1: avg {ping} ms",
            metrics={"avg_ms": ping, "p95_ms": ping + 6, "jitter_ms": 1.2, "loss_pct": 0.0, "samples_ms": [ping, ping + 1, ping - 1]},
        ),
        CheckResult(
            id="bufferbloat",
            name="Bufferbloat",
            status="warn",
            summary="Grade C (+42 ms)",
            metrics={
                "gateway": "192.168.1.1",
                "idle_avg_ms": ping,
                "loaded_avg_ms": ping + 42.0,
                "delta_ms": 42.0,
                "bloat_grade": "C",
                "download_delta_ms": 18.0,
                "download_grade": "B",
                "upload_delta_ms": 42.0,
                "upload_grade": "C",
                "worst_direction": "upload",
                "culprit_segment": "isp_wan_modem",
            },
        ),
        CheckResult(
            id="net_env",
            name="IPv6, NAT & Path MTU",
            status="ok",
            summary="IPv6 OK / CGNAT / MTU 1500",
            metrics={
                "local_ip": "192.168.1.55",
                "public_ip": "203.0.113.42",
                "ipv4_available": True,
                "ipv6_available": True,
                "nat_type": "CGNAT",
                "cgnat_detected": True,
                "double_nat_detected": False,
                "path_mtu": 1500,
                "mtu_reduced": False,
            },
        ),
        CheckResult(
            id="speed_test",
            name="Speed Test",
            status="ok",
            summary=f"Down {dl} Mbps / Up 30.0 Mbps",
            metrics={"download_mbps": dl, "upload_mbps": 30.0, "ttfb_ms": 22.0, "client_ip": "203.0.113.42", "edge_colo": "IST"},
        ),
    ]
    subscores, workloads, topology = build_report_insights(checks, score)
    return DiagnosticReport(
        timestamp="2027-01-01T12:00:00+00:00",
        hostname="NYX-GAMING-PC",
        os_info="Windows 11",
        grade=grade,
        score=score,
        headline="Primary bottleneck: Moderate bufferbloat under load.",
        checks=checks,
        findings=[
            DiagnosisItem(
                severity="medium",
                category="bufferbloat",
                title="Moderate bufferbloat under load (grade C)",
                detail="Latency jumped +42.0 ms during upload.",
                recommendation="Enable SQM/QoS.",
            )
        ],
        subscores=subscores,
        workloads=workloads,
        topology=topology,
        profile="full",
    )


class TestTurkishAndMultiAdapterParsers(unittest.TestCase):
    def test_turkish_wifi_link_and_6ghz_priority(self) -> None:
        sample = """
Sistemde 2 arabirim var:

    Ad                      : Sanal Wi-Fi
    Açıklama                : Virtual Adapter
    Durum                   : bağlantı kesildi

    Ad                      : Wi-Fi
    Açıklama                : Intel(R) Wi-Fi 6E AX211
    Durum                   : bağlı
    SSID                    : Ev_6G
    BSSID                   : 11:22:33:44:55:66
    Radyo türü              : 802.11ax
    Kimlik doğrulama        : WPA3-Kişisel
    Bant                    : 6 GHz
    Kanal                   : 5
    Alma hızı (Mbps)        : 2402
    Gönderme hızı (Mbps)    : 1201
    Sinyal                  : 90%
"""
        parsed = parse_wifi_interface(sample)
        self.assertEqual(parsed["adapter"], "Intel(R) Wi-Fi 6E AX211")
        self.assertEqual(parsed["ssid"], "Ev_6G")
        self.assertEqual(parsed["band"], "6 GHz")  # Channel 5 must NOT misclassify as 2.4 GHz!
        self.assertEqual(parsed["channel"], 5)
        self.assertEqual(parsed["wifi_gen"], "Wi-Fi 6")
        self.assertEqual(parsed["auth"], "WPA3-Kişisel")
        self.assertEqual(parsed["est_width_mhz"], 160)
        self.assertEqual(parsed["signal_pct"], 90)

    def test_turkish_channel_scan_and_6ghz_recommendation(self) -> None:
        sample = """
SSID 1 : Komsu_6G
    BSSID 1                 : 00:11:22:33:44:55
         Sinyal             : 80%
         Radyo türü         : 802.11ax
         Bant               : 6 GHz
         Kanal              : 5
"""
        nets = parse_channel_scan(sample)
        self.assertEqual(len(nets), 1)
        self.assertEqual(nets[0]["band"], "6 GHz")
        self.assertEqual(nets[0]["est_rssi_dbm"], -60)
        rec = _pick_recommended_channel(nets, current_channel=5, current_band="6 GHz")
        self.assertIsNotNone(rec)
        self.assertNotEqual(rec, 5)

    def test_turkish_and_posix_ping_percentiles(self) -> None:
        tr_out = """
1.1.1.1 hedefleniyor: 32 bayt veri ile:
1.1.1.1 yanıtı: bayt=32 süre=12ms TTL=56
1.1.1.1 yanıtı: bayt=32 süre=14ms TTL=56
İstek zaman aşımına uğradı.
1.1.1.1 yanıtı: bayt=32 süre=28ms TTL=56
Paketler: Gönderilen = 4, Alınan = 3, Kaybolan = 1 (%25 kayıp),
"""
        st = parse_ping_output(tr_out)
        self.assertEqual(st["sent"], 4)
        self.assertEqual(st["received"], 3)
        self.assertEqual(st["loss_pct"], 25.0)
        self.assertEqual(st["samples_ms"], [12.0, 14.0, 28.0])
        self.assertEqual(st["p50_ms"], 14.0)
        self.assertIsNotNone(st["p95_ms"])
        self.assertIsNotNone(st["stddev_ms"])

        linux_out = """
PING 1.1.1.1 (1.1.1.1) 56(84) bytes of data.
64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=10.2 ms
64 bytes from 1.1.1.1: icmp_seq=2 ttl=57 time=11.8 ms
--- 1.1.1.1 ping statistics ---
2 packets transmitted, 2 received, 0% packet loss, time 200ms
rtt min/avg/max/mdev = 10.2/11.0/11.8/0.8 ms
"""
        stl = parse_ping_output(linux_out)
        self.assertEqual(stl["samples_ms"], [10.2, 11.8])
        self.assertEqual(stl["loss_pct"], 0.0)

    def test_turkish_traceroute_and_ip_scope(self) -> None:
        sample = """
  1     1 ms     1 ms     2 ms  192.168.1.1
  2     5 ms     6 ms     7 ms  100.64.10.1
  3     *        *        *     İstek zaman aşımına uğradı.
  4    18 ms    19 ms    20 ms  1.1.1.1
"""
        hops = parse_traceroute(sample)
        self.assertEqual(len(hops), 4)
        self.assertEqual(hops[0]["scope"], "private")
        self.assertEqual(hops[1]["scope"], "cgnat")
        self.assertTrue(hops[2]["timeout"])
        self.assertEqual(hops[3]["scope"], "public")
        self.assertEqual(classify_ip_scope("10.0.0.1"), "private")


class TestNetEnvAndDiagnosisV2(unittest.TestCase):
    def test_nat_analysis(self) -> None:
        double = analyze_nat("192.168.0.10", "203.0.113.5", [{"hop": 1, "ip": "192.168.0.1"}, {"hop": 2, "ip": "192.168.1.1"}])
        self.assertTrue(double["double_nat_detected"])
        self.assertEqual(double["nat_type"], "Double NAT")

        cgnat = analyze_nat("192.168.1.5", "203.0.113.5", [{"hop": 1, "ip": "192.168.1.1"}, {"hop": 2, "ip": "100.64.5.1"}])
        self.assertTrue(cgnat["cgnat_detected"])
        self.assertFalse(cgnat["double_nat_detected"])
        self.assertEqual(cgnat["nat_type"], "CGNAT")

    def test_diagnosis_v2_rules_and_sqm(self) -> None:
        checks = [
            CheckResult(
                id="bufferbloat",
                name="Bufferbloat",
                status="warn",
                summary="upload bloat",
                metrics={
                    "idle_avg_ms": 12.0,
                    "loaded_avg_ms": 57.0,
                    "delta_ms": 45.0,
                    "bloat_grade": "C",
                    "worst_direction": "upload",
                    "culprit_segment": "isp_wan_modem",
                },
            ),
            CheckResult(id="speed_test", name="Speed Test", status="ok", summary="fast", metrics={"download_mbps": 100.0, "upload_mbps": 20.0}),
            CheckResult(id="net_env", name="Net Env", status="warn", summary="double nat", metrics={"double_nat_detected": True, "path_mtu": 1440}),
            CheckResult(id="dns_bench", name="DNS", status="warn", summary="hijack", metrics={"nxdomain_hijacked": True, "results": []}),
        ]
        _grade, score, _headline, findings = diagnose(checks)
        self.assertLess(score, 75)
        joined = " ".join(f.title + " " + f.detail + " " + f.recommendation for f in findings)
        self.assertIn("upload", joined.lower())
        self.assertIn("90.0 Mbps", joined)
        self.assertIn("18.0 Mbps", joined)
        self.assertIn("Double NAT", joined)
        self.assertIn("1440", joined)
        self.assertIn("NXDOMAIN", joined)

        subscores, workloads, topology = build_report_insights(checks, score)
        self.assertIn("responsiveness", subscores)
        self.assertEqual(len(workloads), 4)
        self.assertEqual(len(topology), 4)

    def test_parallel_runner_stage_order(self) -> None:
        executed: list[str] = []

        def fake(cid: str):
            def _fn(**_kw):
                executed.append(cid)
                return CheckResult(id=cid, name=cid, status="ok", summary="ok")
            return _fn

        with patch("netpulse.runner._resolve_check_fn", side_effect=fake):
            rep = run_diagnostics(["wifi_link", "gateway_ping", "dns_bench", "speed_test", "bufferbloat"], parallel=True)

        self.assertEqual([c.id for c in rep.checks], ["wifi_link", "gateway_ping", "dns_bench", "speed_test", "bufferbloat"])
        self.assertEqual(executed[0], "wifi_link")
        self.assertEqual(executed[-2:], ["speed_test", "bufferbloat"])


class TestPrivacyHistoryWatch(unittest.TestCase):
    def test_privacy_redaction_and_isp_ticket(self) -> None:
        rep = _sample_v2_report()
        red = redact_report(rep)
        raw = export_json(red)
        self.assertNotIn("MySecretHomeWiFi", raw)
        self.assertNotIn("NYX-GAMING-PC", raw)
        self.assertNotIn("203.0.113.42", raw)
        self.assertNotIn("aa:bb:cc:dd:ee:ff", raw)
        self.assertNotIn("BobNextDoor", raw)

        ticket = export_isp_ticket(rep, redact=True)
        self.assertIn("ISP Network Quality Evidence Report", ticket)
        self.assertNotIn("203.0.113.42", ticket)
        self.assertIn("REDACTED", export_markdown(rep, redact=True))
        self.assertIn("End-to-End Network Path", export_html(rep, redact=True))

    def test_history_db_and_comparison(self) -> None:
        db = HistoryDB(":memory:")
        try:
            r1 = _sample_v2_report(score=72, grade="C", dl=80.0, ping=28.0)
            r2 = _sample_v2_report(score=90, grade="A", dl=150.0, ping=15.0)
            db.save_report("run-1", r1)
            db.save_report("run-2", r2)

            runs = db.list_runs()
            self.assertEqual(len(runs), 2)
            self.assertTrue(db.pin_run("run-1"))
            self.assertEqual(db.get_pinned_run_id(), "run-1")

            diff = compare_report_dicts(db.get_report_dict("run-2") or {}, db.get_report_dict("run-1") or {})
            self.assertEqual(diff["score_delta"], 18)
            dl_m = next(m for m in diff["metrics"] if m["key"] == "download_mbps")
            self.assertTrue(dl_m["improved"])
            self.assertTrue(db.delete_run("run-2"))
            self.assertEqual(len(db.list_runs()), 1)
        finally:
            db.close()

    def test_watch_session_incidents_and_sparkline(self) -> None:
        seq = iter([None, None, None, 15.0, 250.0, 260.0, 270.0, 12.0])
        ws = WatchSession(probe_fn=lambda _host: next(seq, 12.0), gateway_fn=lambda: "192.168.1.1")
        with ws._lock:
            for i in range(4):
                ws._record_sample_unlocked(f"2027-01-01T12:00:0{i}+00:00", None if i < 3 else 2.0, None if i < 3 else 15.0)
            for i in range(3):
                ws._record_sample_unlocked(f"2027-01-01T12:00:1{i}+00:00", 2.0, 250.0 + i * 10)
            snap = ws._snapshot_unlocked()
        self.assertGreaterEqual(len(snap["incidents"]), 2)
        self.assertEqual(len(render_sparkline([10.0, 20.0, None, 40.0], width=10, ascii_only=True)), 4)

    def test_server_v2_endpoints_and_origin_guard(self) -> None:
        db = HistoryDB(":memory:")
        db.save_report("hist-1", _sample_v2_report(score=75, grade="C"))
        db.save_report("hist-2", _sample_v2_report(score=92, grade="A"))
        db.pin_run("hist-1")
        server = create_server(host="127.0.0.1", port=0, history_db=db)
        host, port = server.server_address[:2]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def req(method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None):
                c = http.client.HTTPConnection(host, port, timeout=5)
                try:
                    c.request(method, path, body=body, headers=headers or {})
                    r = c.getresponse()
                    return r.status, r.read()
                finally:
                    c.close()

            st, b = req("GET", "/api/profiles")
            self.assertEqual(st, 200)
            self.assertGreaterEqual(len(json.loads(b)), 5)

            st, b = req("GET", "/api/history")
            self.assertEqual(st, 200)
            self.assertEqual(len(json.loads(b)["runs"]), 2)

            st, b = req("GET", "/api/compare?current=hist-2&baseline=pinned")
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(b)["score_delta"], 17)

            st, b = req("GET", "/api/report?run_id=hist-1&format=isp&redact=1")
            self.assertEqual(st, 200)
            self.assertNotIn(b"203.0.113.42", b)

            st, _ = req("POST", "/api/watch/stop", headers={"Origin": "https://evil.example"})
            self.assertEqual(st, 403)

            st, _ = req("GET", "/api/watch/status")
            self.assertEqual(st, 200)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
            db.close()

    def test_cli_list_output(self) -> None:
        buf = StringIO()
        with patch("sys.stdout", buf):
            rc = cli_main(["list"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("net_env", out)
        self.assertIn("gaming", out)


if __name__ == "__main__":
    unittest.main()
