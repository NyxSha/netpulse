"""Integration tests for the NetPulse local HTTP + SSE web UI server."""

from __future__ import annotations

import http.client
import json
import threading
import time
import unittest
from typing import Any

from netpulse.models import CheckResult, DiagnosisItem, DiagnosticReport
from netpulse.ui.server import create_server


def _mock_runner(
    check_ids: list[str] | None = None,
    quick: bool = False,
    on_event: Any = None,
) -> DiagnosticReport:
    selected = list(check_ids) if check_ids else ["wifi_link", "dns_bench"]
    checks: list[CheckResult] = []
    for idx, cid in enumerate(selected, start=1):
        if on_event is not None:
            on_event(
                "check_start",
                {"id": cid, "name": cid, "index": idx, "total": len(selected)},
            )
        time.sleep(0.02)
        res = CheckResult(
            id=cid,
            name=cid,
            status="ok",
            summary=f"Mock result for {cid} (quick={quick})",
            metrics={"quick": quick},
            duration_ms=20,
        )
        checks.append(res)
        if on_event is not None:
            on_event("check_done", res.to_dict())

    report = DiagnosticReport(
        timestamp="2027-01-01T12:00:00+00:00",
        hostname="test-host",
        os_info="Windows 11",
        grade="A",
        score=98,
        headline="Connection looks healthy — no major bottlenecks detected.",
        checks=checks,
        findings=[
            DiagnosisItem(
                severity="info",
                category="wifi_link",
                title="Mock info note",
                detail="All checks passed in mock mode.",
                recommendation="No action required.",
            )
        ],
    )
    if on_event is not None:
        on_event("report_done", report.to_dict())
    return report


def _parse_sse_frames(raw_text: str) -> list[tuple[str, dict[str, Any]]]:
    frames: list[tuple[str, dict[str, Any]]] = []
    for block in raw_text.split("\n\n"):
        block = block.strip()
        if not block or block.startswith(":"):
            continue
        event_name = ""
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if event_name and data_lines:
            frames.append((event_name, json.loads("\n".join(data_lines))))
    return frames


class TestUiServer(unittest.TestCase):
    def setUp(self) -> None:
        self.server = create_server(host="127.0.0.1", port=0, runner_fn=_mock_runner)
        self.host, self.port = self.server.server_address[:2]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3.0)

    def _request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 5.0,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, resp_headers, data
        finally:
            conn.close()

    def test_index_and_static_assets(self) -> None:
        status, headers, body = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("content-type", ""))
        self.assertIn(b"NetPulse", body)
        self.assertIn(b'lang="en"', body)
        self.assertIn(b"lang-toggle", body)

        status, headers, body = self._request("GET", "/static/app.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", headers.get("content-type", ""))
        self.assertIn(b"I18N", body)
        self.assertIn(b"en: {", body)
        self.assertIn(b"tr: {", body)
        self.assertIn(b"zh: {", body)

        status, _headers, _body = self._request("GET", "/static/does-not-exist.js")
        self.assertEqual(status, 404)

        status, headers, body = self._request("GET", "/favicon.ico")
        self.assertEqual(status, 200)
        self.assertIn("image/svg+xml", headers.get("content-type", ""))
        self.assertIn(b"<svg", body)

    def test_static_path_traversal_rejected(self) -> None:
        for bad_path in (
            "/static/../server.py",
            "/static/%2e%2e/server.py",
            "/static/..%5cserver.py",
        ):
            status, _headers, _body = self._request("GET", bad_path)
            self.assertEqual(status, 403, f"Expected 403 for {bad_path}, got {status}")

    def test_health_and_checks_endpoints(self) -> None:
        status, _headers, body = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        health = json.loads(body.decode("utf-8"))
        self.assertEqual(health["status"], "ok")
        self.assertIn("version", health)

        status, _headers, body = self._request("GET", "/api/checks")
        self.assertEqual(status, 200)
        checks = json.loads(body.decode("utf-8"))
        self.assertEqual(len(checks), 10)
        ids = {c["id"] for c in checks}
        self.assertIn("wifi_link", ids)
        self.assertIn("net_env", ids)
        self.assertIn("bufferbloat", ids)
        self.assertIn("bandwidth", ids)

        status, _headers, body = self._request("GET", "/api/runs")
        self.assertEqual(status, 200)
        runs_payload = json.loads(body.decode("utf-8"))
        self.assertIn("runs", runs_payload)
        self.assertIsInstance(runs_payload["runs"], list)

    def test_unknown_run_id_returns_404(self) -> None:
        status, _headers, _body = self._request("GET", "/api/stream?run_id=does-not-exist")
        self.assertEqual(status, 404)

        status, _headers, _body = self._request("GET", "/api/report?run_id=does-not-exist&format=json")
        self.assertEqual(status, 404)

    def test_run_sse_stream_replay_and_exports(self) -> None:
        payload = json.dumps({"checks": ["wifi_link", "dns_bench"], "quick": True}).encode("utf-8")
        status, _headers, body = self._request(
            "POST",
            "/api/run",
            body=payload,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        run_id = json.loads(body.decode("utf-8"))["run_id"]
        self.assertTrue(run_id)

        # First stream connection receives live events and closes cleanly on report_done.
        status, headers, raw_sse = self._request("GET", f"/api/stream?run_id={run_id}", timeout=5.0)
        self.assertEqual(status, 200)
        self.assertIn("text/event-stream", headers.get("content-type", ""))
        frames = _parse_sse_frames(raw_sse.decode("utf-8"))
        names = [name for name, _ in frames]
        self.assertEqual(
            names,
            ["check_start", "check_done", "check_start", "check_done", "report_done"],
        )
        self.assertEqual(frames[-1][1]["grade"], "A")

        # Second stream connection after completion replays all events from index 0 and closes cleanly.
        status2, _headers2, raw_sse_replay = self._request("GET", f"/api/stream?run_id={run_id}", timeout=5.0)
        self.assertEqual(status2, 200)
        replay_frames = _parse_sse_frames(raw_sse_replay.decode("utf-8"))
        self.assertEqual([name for name, _ in replay_frames], names)

        # Report exports: JSON, Markdown, HTML
        st_json, hdr_json, body_json = self._request("GET", f"/api/report?run_id={run_id}&format=json")
        self.assertEqual(st_json, 200)
        self.assertIn("application/json", hdr_json.get("content-type", ""))
        self.assertEqual(json.loads(body_json.decode("utf-8"))["score"], 98)

        st_md, hdr_md, body_md = self._request("GET", f"/api/report?run_id={run_id}&format=md")
        self.assertEqual(st_md, 200)
        self.assertIn("text/markdown", hdr_md.get("content-type", ""))
        self.assertIn("# NetPulse Diagnostic Report", body_md.decode("utf-8"))

        st_html, hdr_html, body_html = self._request("GET", f"/api/report?run_id={run_id}&format=html")
        self.assertEqual(st_html, 200)
        self.assertIn("text/html", hdr_html.get("content-type", ""))
        self.assertIn("<!DOCTYPE html>", body_html.decode("utf-8"))

        st_bad, _hdr_bad, _body_bad = self._request("GET", f"/api/report?run_id={run_id}&format=xml")
        self.assertEqual(st_bad, 400)


if __name__ == "__main__":
    unittest.main()
