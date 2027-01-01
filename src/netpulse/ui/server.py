"""Zero-dependency local HTTP + SSE server for the NetPulse v0.2.0 web dashboard."""

from __future__ import annotations

import inspect
import json
import mimetypes
import queue
import shutil
import sys
import threading
import time
import uuid
import webbrowser
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlparse

from netpulse import __version__
from netpulse.checks._system import is_termux, run_command
from netpulse.exporters import export_html, export_isp_ticket, export_json, export_markdown
from netpulse.history import HistoryDB, compare_report_dicts
from netpulse.models import (
    CHECK_REGISTRY_META,
    RUN_PROFILES,
    CheckResult,
    DiagnosisItem,
    DiagnosticReport,
)
from netpulse.runner import run_diagnostics
from netpulse.watch import WatchSession


def _resolve_static_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "netpulse" / "ui" / "static"
        if bundled.is_dir():
            return bundled
    return Path(__file__).resolve().parent / "static"


STATIC_DIR = _resolve_static_dir()
SERVER_VERSION = __version__
MAX_STORED_RUNS = 50
SSE_KEEPALIVE_SECONDS = 15.0
MAX_POST_BODY_BYTES = 1_048_576  # 1 MiB

ALLOWED_STATIC_TYPES: dict[str, str] = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".html": "text/html; charset=utf-8",
    ".png": "image/png",
}

REPORT_FORMATS: dict[str, tuple[str, str, Callable[..., str]]] = {
    "json": ("application/json; charset=utf-8", "json", export_json),
    "md": ("text/markdown; charset=utf-8", "md", export_markdown),
    "markdown": ("text/markdown; charset=utf-8", "md", export_markdown),
    "html": ("text/html; charset=utf-8", "html", export_html),
    "isp": ("text/plain; charset=utf-8", "txt", export_isp_ticket),
}

_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})

FAVICON_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    b'<rect width="32" height="32" rx="6" fill="#18181b"/>'
    b'<path d="M5 17h5l3-8 5 15 3-9 2 2h4" fill="none" stroke="#fafafa" '
    b'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)

# Short aliases used by the web client. The original routes remain the canonical API.
_ROUTE_ALIASES: tuple[tuple[str, str], ...] = (
    ("/api/runs", "/api/history"),
    ("/api/diff", "/api/compare"),
)


def _normalize_api_path(path: str) -> str:
    """Map short client aliases onto canonical API routes."""
    for alias, canonical in _ROUTE_ALIASES:
        if path == alias or path.startswith(alias + "/"):
            return canonical + path[len(alias) :]
    return path


@dataclass
class RunState:
    """Thread-safe event buffer, cancellation token, and completion state for a run."""

    run_id: str
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    done: bool = False
    cancelled: bool = False
    report: dict[str, Any] | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    condition: threading.Condition = field(default_factory=threading.Condition)
    created_at: float = field(default_factory=time.time)

    def append_event(self, event_name: str, payload: dict[str, Any]) -> None:
        with self.condition:
            self.events.append((event_name, payload))
            if event_name == "report_done":
                self.report = payload
                self.done = True
            elif event_name == "run_cancelled":
                self.cancelled = True
                self.done = True
            self.condition.notify_all()

    def mark_done(self, report: dict[str, Any] | None = None) -> None:
        with self.condition:
            if report is not None and self.report is None:
                self.report = report
            if not self.done:
                self.done = True
            self.condition.notify_all()


class RunStore:
    """Bounded thread-safe registry of live and recent diagnostic runs."""

    def __init__(self, max_runs: int = MAX_STORED_RUNS) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, RunState] = {}
        self._max_runs = max_runs

    def create(self) -> RunState:
        run_id = str(uuid.uuid4())
        state = RunState(run_id=run_id)
        with self._lock:
            self._runs[run_id] = state
            if len(self._runs) > self._max_runs:
                completed = sorted(
                    (r for r in self._runs.values() if r.done),
                    key=lambda r: r.created_at,
                )
                candidates = completed or sorted(
                    self._runs.values(), key=lambda r: r.created_at
                )
                for old in candidates:
                    if len(self._runs) <= self._max_runs:
                        break
                    if old.run_id != run_id:
                        self._runs.pop(old.run_id, None)
        return state

    def get(self, run_id: str) -> RunState | None:
        with self._lock:
            return self._runs.get(run_id)


def _dict_to_report(data: dict[str, Any]) -> DiagnosticReport:
    """Rebuild a DiagnosticReport instance from a serialized report dictionary."""
    raw_checks = data.get("checks") or []
    checks: list[CheckResult] = []
    for item in raw_checks:
        if isinstance(item, CheckResult):
            checks.append(item)
        elif isinstance(item, dict):
            checks.append(
                CheckResult(
                    id=str(item.get("id", "unknown")),
                    name=str(item.get("name", item.get("id", "Unknown"))),
                    status=str(item.get("status", "ok")),
                    summary=str(item.get("summary", "")),
                    metrics=dict(item.get("metrics") or {}),
                    duration_ms=int(item.get("duration_ms") or 0),
                    details=[str(d) for d in (item.get("details") or [])],
                    error=item.get("error"),
                )
            )

    raw_findings = data.get("findings") or []
    findings: list[DiagnosisItem] = []
    for item in raw_findings:
        if isinstance(item, DiagnosisItem):
            findings.append(item)
        elif isinstance(item, dict):
            findings.append(
                DiagnosisItem(
                    severity=str(item.get("severity", "info")),
                    category=str(item.get("category", "general")),
                    title=str(item.get("title", "")),
                    detail=str(item.get("detail", "")),
                    recommendation=str(item.get("recommendation", "")),
                )
            )

    return DiagnosticReport(
        timestamp=str(data.get("timestamp", "")),
        hostname=str(data.get("hostname", "")),
        os_info=str(data.get("os_info", "")),
        grade=str(data.get("grade", "F")),
        score=int(data.get("score") or 0),
        headline=str(data.get("headline", "")),
        checks=checks,
        findings=findings,
        subscores=dict(data.get("subscores") or {}),
        workloads=[dict(w) for w in (data.get("workloads") or []) if isinstance(w, dict)],
        topology=[dict(n) for n in (data.get("topology") or []) if isinstance(n, dict)],
        profile=str(data.get("profile", "full")),
    )


def _format_sse(event_name: str, payload: dict[str, Any]) -> bytes:
    """Encode a single Server-Sent Event frame."""
    data_str = json.dumps(payload, ensure_ascii=False)
    frame = f"event: {event_name}\ndata: {data_str}\n\n"
    return frame.encode("utf-8")


def _safe_resolve_static(static_dir: Path, raw_rel_path: str) -> tuple[Path | None, int]:
    """Safely resolve a requested static file path inside static_dir."""
    decoded = unquote(raw_rel_path)
    if not decoded or "\x00" in decoded or "\\" in decoded:
        return None, HTTPStatus.FORBIDDEN
    if decoded.startswith("/") or ".." in decoded.split("/"):
        return None, HTTPStatus.FORBIDDEN

    base = static_dir.resolve()
    try:
        candidate = (base / decoded).resolve()
        if not candidate.is_relative_to(base):
            return None, HTTPStatus.FORBIDDEN
    except (OSError, ValueError):
        return None, HTTPStatus.FORBIDDEN

    if not candidate.is_file():
        return None, HTTPStatus.NOT_FOUND

    if candidate.suffix.lower() not in ALLOWED_STATIC_TYPES:
        return None, HTTPStatus.FORBIDDEN

    return candidate, HTTPStatus.OK


def _accepts_kwarg(fn: Callable[..., Any], kwarg_name: str) -> bool:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    return kwarg_name in sig.parameters or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
    )


class NetPulseHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying NetPulse state, history DB, and live watch monitor."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        runner_fn: Callable[..., Any] | None = None,
        static_dir: Path | None = None,
        history_db: HistoryDB | None = None,
        watch_session: WatchSession | None = None,
    ) -> None:
        self.store = RunStore()
        self.runner_fn = runner_fn if runner_fn is not None else run_diagnostics
        self.static_dir = static_dir if static_dir is not None else STATIC_DIR
        self._owns_history = history_db is None
        if history_db is not None:
            self.history_db = history_db
        else:
            # Keep injected mock tests completely isolated from ~/.netpulse/history.db
            self.history_db = HistoryDB(":memory:") if runner_fn is not None else HistoryDB()
        self.watch_session = watch_session if watch_session is not None else WatchSession()
        super().__init__(server_address, handler_class)

    def server_close(self) -> None:
        try:
            self.watch_session.stop()
        except Exception:
            pass
        if self._owns_history:
            try:
                self.history_db.close()
            except Exception:
                pass
        super().server_close()


class NetPulseRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving static assets, JSON APIs, history, watch, and SSE streams."""

    protocol_version = "HTTP/1.1"
    server: NetPulseHTTPServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _check_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        try:
            host = (urlparse(origin).hostname or "").lower()
        except ValueError:
            return False
        bound_host = str(self.server.server_address[0]).lower()
        return host in _LOCAL_HOSTS or (bound_host not in ("", "0.0.0.0") and host == bound_host)

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        body: bytes,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(
            status,
            "application/json; charset=utf-8",
            body,
            extra_headers={"Cache-Control": "no-store"},
        )

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_json_body(self) -> dict[str, Any] | None:
        content_length_raw = self.headers.get("Content-Length", "0")
        try:
            content_length = int(content_length_raw)
        except ValueError:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Invalid Content-Length")
            return None

        if content_length < 0 or content_length > MAX_POST_BODY_BYTES:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Request body too large")
            return None

        raw_body = self.rfile.read(content_length) if content_length > 0 else b""
        if not raw_body.strip():
            return {}
        try:
            parsed_body = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Invalid JSON body")
            return None
        if not isinstance(parsed_body, dict):
            self._send_error_json(HTTPStatus.BAD_REQUEST, "JSON body must be an object")
            return None
        return parsed_body

    def _serve_static_file(self, file_path: Path) -> None:
        content_type = ALLOWED_STATIC_TYPES.get(file_path.suffix.lower())
        if not content_type:
            guessed, _ = mimetypes.guess_type(str(file_path))
            content_type = guessed or "application/octet-stream"
        try:
            data = file_path.read_bytes()
        except OSError:
            self._send_error_json(HTTPStatus.NOT_FOUND, "File not found")
            return
        self._send_bytes(
            HTTPStatus.OK,
            content_type,
            data,
            extra_headers={"Cache-Control": "no-cache"},
        )

    def _lookup_report_dict(self, run_id: str) -> dict[str, Any] | None:
        rs = self.server.store.get(run_id)
        if rs is not None:
            with rs.condition:
                if rs.report is not None:
                    return rs.report
        return self.server.history_db.get_report_dict(run_id)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = _normalize_api_path(parsed.path)
        query = parse_qs(parsed.query)

        if path in ("/favicon.ico", "/favicon.svg"):
            self._send_bytes(
                HTTPStatus.OK,
                "image/svg+xml",
                FAVICON_SVG,
                extra_headers={"Cache-Control": "public, max-age=86400"},
            )
            return

        if path == "/":
            index_path = self.server.static_dir / "index.html"
            if not index_path.is_file():
                self._send_error_json(HTTPStatus.NOT_FOUND, "index.html not found")
                return
            self._serve_static_file(index_path)
            return

        if path.startswith("/static/"):
            rel_path = path[len("/static/") :]
            resolved, err_status = _safe_resolve_static(self.server.static_dir, rel_path)
            if resolved is None:
                msg = "Forbidden" if err_status == HTTPStatus.FORBIDDEN else "Not found"
                self._send_error_json(err_status, msg)
                return
            self._serve_static_file(resolved)
            return

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok", "version": SERVER_VERSION})
            return

        if path == "/api/checks":
            self._send_json(HTTPStatus.OK, CHECK_REGISTRY_META)
            return

        if path == "/api/profiles":
            self._send_json(HTTPStatus.OK, list(RUN_PROFILES.values()))
            return

        if path == "/api/stream":
            self._handle_stream(query)
            return

        if path == "/api/report":
            self._handle_report(query)
            return

        if path == "/api/history":
            limit = 50
            try:
                if query.get("limit"):
                    limit = max(1, min(200, int(query["limit"][0])))
            except ValueError:
                limit = 50
            self._send_json(
                HTTPStatus.OK,
                {
                    "runs": self.server.history_db.list_runs(limit=limit),
                    "pinned_id": self.server.history_db.get_pinned_run_id(),
                },
            )
            return

        if path.startswith("/api/history/"):
            run_id = unquote(path[len("/api/history/") :]).strip("/")
            if not run_id or "/" in run_id:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Run not found")
                return
            report = self.server.history_db.get_report_dict(run_id)
            if report is None:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Run not found")
                return
            self._send_json(
                HTTPStatus.OK,
                {
                    "run_id": run_id,
                    "pinned": self.server.history_db.get_pinned_run_id() == run_id,
                    "report": report,
                },
            )
            return

        if path == "/api/compare":
            cur_id = (query.get("current") or [""])[0]
            base_id = (query.get("baseline") or [""])[0]
            if not cur_id:
                self._send_error_json(HTTPStatus.BAD_REQUEST, "Missing current parameter")
                return
            if not base_id or base_id == "pinned":
                base_id = self.server.history_db.get_pinned_run_id() or ""
            if not base_id:
                self._send_error_json(HTTPStatus.NOT_FOUND, "No baseline run pinned")
                return
            cur = self._lookup_report_dict(cur_id)
            base = self._lookup_report_dict(base_id)
            if cur is None or base is None:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Run not found for comparison")
                return
            diff = compare_report_dicts(cur, base)
            diff["current_id"] = cur_id
            diff["baseline_id"] = base_id
            self._send_json(HTTPStatus.OK, diff)
            return

        if path == "/api/watch/status":
            self._send_json(HTTPStatus.OK, self.server.watch_session.status())
            return

        if path == "/api/watch/stream":
            self._handle_watch_stream()
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "Route not found")

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_origin():
            self._send_error_json(HTTPStatus.FORBIDDEN, "Cross-origin request rejected")
            return

        parsed = urlparse(self.path)
        path = _normalize_api_path(parsed.path)

        if path == "/api/run":
            self._handle_run_post()
            return

        if path == "/api/cancel":
            payload = self._read_json_body()
            if payload is None:
                return
            run_id = str(payload.get("run_id") or "")
            rs = self.server.store.get(run_id)
            if rs is None:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Unknown run_id")
                return
            rs.cancel_event.set()
            rs.append_event("run_cancelled", {"run_id": run_id})
            self._send_json(HTTPStatus.OK, {"cancelled": True, "run_id": run_id})
            return

        if path.startswith("/api/history/") and path.endswith("/pin"):
            run_id = unquote(path[len("/api/history/") : -len("/pin")]).strip("/")
            if not run_id or not self.server.history_db.pin_run(run_id):
                self._send_error_json(HTTPStatus.NOT_FOUND, "Run not found")
                return
            self._send_json(HTTPStatus.OK, {"pinned_id": self.server.history_db.get_pinned_run_id()})
            return

        if path == "/api/watch/start":
            payload = self._read_json_body()
            if payload is None:
                return
            target = str(payload.get("target") or "1.1.1.1").strip() or "1.1.1.1"
            try:
                interval = float(payload.get("interval", 1.0))
            except (TypeError, ValueError):
                interval = 1.0
            snap = self.server.watch_session.start(target=target, interval=interval)
            self._send_json(HTTPStatus.OK, snap)
            return

        if path == "/api/watch/stop":
            snap = self.server.watch_session.stop()
            self._send_json(HTTPStatus.OK, snap)
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "Route not found")

    def do_DELETE(self) -> None:  # noqa: N802
        if not self._check_origin():
            self._send_error_json(HTTPStatus.FORBIDDEN, "Cross-origin request rejected")
            return

        parsed = urlparse(self.path)
        path = _normalize_api_path(parsed.path)
        if path.startswith("/api/history/"):
            run_id = unquote(path[len("/api/history/") :]).strip("/")
            if not run_id or "/" in run_id:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Run not found")
                return
            deleted = self.server.history_db.delete_run(run_id)
            if not deleted:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Run not found")
                return
            self._send_json(HTTPStatus.OK, {"deleted": True, "run_id": run_id})
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "Route not found")

    def _handle_run_post(self) -> None:
        payload = self._read_json_body()
        if payload is None:
            return

        profile = str(payload.get("profile") or "full").strip().lower()
        checks_raw = payload.get("checks")
        checks: list[str] | None = None
        if checks_raw is not None:
            if not isinstance(checks_raw, list) or not all(
                isinstance(c, str) and c.strip() for c in checks_raw
            ):
                self._send_error_json(
                    HTTPStatus.BAD_REQUEST,
                    "'checks' must be a list of non-empty strings or null",
                )
                return
            checks = [c.strip() for c in checks_raw]
        elif profile in RUN_PROFILES and RUN_PROFILES[profile]["checks"] is not None:
            checks = list(RUN_PROFILES[profile]["checks"])

        quick = bool(payload.get("quick", RUN_PROFILES.get(profile, {}).get("quick", False)))
        save = bool(payload.get("save", True))

        run_state = self.server.store.create()
        worker = threading.Thread(
            target=self._run_worker,
            args=(run_state, checks, quick, profile, save),
            name=f"netpulse-run-{run_state.run_id[:8]}",
            daemon=True,
        )
        worker.start()

        self._send_json(HTTPStatus.OK, {"run_id": run_state.run_id})

    def _run_worker(
        self,
        run_state: RunState,
        checks: list[str] | None,
        quick: bool,
        profile: str,
        save: bool,
    ) -> None:
        def on_event(event_name: str, data: dict[str, Any]) -> None:
            if hasattr(data, "to_dict"):
                event_payload = data.to_dict()
            elif isinstance(data, dict):
                event_payload = data
            else:
                event_payload = {"value": data}
            run_state.append_event(str(event_name), event_payload)

        try:
            call_kwargs: dict[str, Any] = {
                "check_ids": checks,
                "quick": quick,
                "on_event": on_event,
            }
            if _accepts_kwarg(self.server.runner_fn, "profile"):
                call_kwargs["profile"] = profile
            if _accepts_kwarg(self.server.runner_fn, "parallel"):
                call_kwargs["parallel"] = True
            if _accepts_kwarg(self.server.runner_fn, "cancel_event"):
                call_kwargs["cancel_event"] = run_state.cancel_event

            result = self.server.runner_fn(**call_kwargs)
            report_dict: dict[str, Any] | None = None
            if hasattr(result, "to_dict"):
                report_dict = result.to_dict()
            elif isinstance(result, dict):
                report_dict = result

            if save and report_dict is not None and not run_state.cancelled:
                try:
                    self.server.history_db.save_report(run_state.run_id, report_dict)
                except Exception:
                    pass

            if not run_state.done:
                if report_dict is not None:
                    run_state.append_event("report_done", report_dict)
                else:
                    run_state.mark_done()
        except Exception as exc:  # noqa: BLE001
            run_state.append_event("run_error", {"error": str(exc)})
            run_state.mark_done()

    def _handle_stream(self, query: dict[str, list[str]]) -> None:
        run_ids = query.get("run_id")
        if not run_ids or not run_ids[0]:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Missing run_id parameter")
            return

        run_state = self.server.store.get(run_ids[0])
        if run_state is None:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Unknown run_id")
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.close_connection = True

        cursor = 0
        try:
            while True:
                pending: list[tuple[str, dict[str, Any]]] = []
                is_done = False
                with run_state.condition:
                    if cursor < len(run_state.events):
                        pending = run_state.events[cursor:]
                        cursor = len(run_state.events)
                        is_done = run_state.done
                    elif run_state.done:
                        is_done = True
                    else:
                        run_state.condition.wait(timeout=SSE_KEEPALIVE_SECONDS)
                        if cursor < len(run_state.events):
                            pending = run_state.events[cursor:]
                            cursor = len(run_state.events)
                            is_done = run_state.done
                        elif run_state.done:
                            is_done = True

                if pending:
                    for event_name, payload in pending:
                        self.wfile.write(_format_sse(event_name, payload))
                    self.wfile.flush()
                    if any(name in ("report_done", "run_cancelled") for name, _ in pending):
                        break
                elif is_done:
                    break
                else:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

    def _handle_watch_stream(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.close_connection = True

        sub = self.server.watch_session.subscribe()
        try:
            self.wfile.write(_format_sse("snapshot", self.server.watch_session.status()))
            self.wfile.flush()
            while True:
                try:
                    msg = sub.get(timeout=SSE_KEEPALIVE_SECONDS)
                    self.wfile.write(_format_sse(msg["event"], msg["data"]))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return
        finally:
            self.server.watch_session.unsubscribe(sub)

    def _handle_report(self, query: dict[str, list[str]]) -> None:
        run_ids = query.get("run_id")
        if not run_ids or not run_ids[0]:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Missing run_id parameter")
            return

        run_id = run_ids[0]
        rs = self.server.store.get(run_id)
        report_dict = self._lookup_report_dict(run_id)

        if report_dict is None:
            if rs is not None:
                with rs.condition:
                    is_done = rs.done
                status = HTTPStatus.NOT_FOUND if is_done else HTTPStatus.CONFLICT
                msg = "Report unavailable" if is_done else "Report not ready yet"
                self._send_error_json(status, msg)
                return
            self._send_error_json(HTTPStatus.NOT_FOUND, "Unknown run_id")
            return

        fmt = (query.get("format", ["json"])[0] or "json").lower().strip()
        spec = REPORT_FORMATS.get(fmt)
        if spec is None:
            self._send_error_json(
                HTTPStatus.BAD_REQUEST,
                "Unsupported format. Use json, md, html, or isp.",
            )
            return

        redact_raw = (query.get("redact", ["0"])[0] or "0").lower()
        redact = redact_raw in ("1", "true", "yes", "on")

        content_type, ext, exporter = spec
        report_obj = _dict_to_report(report_dict)
        if fmt == "isp":
            rendered = exporter(report_obj, redact=redact if "redact" in query else True).encode("utf-8")
            filename = f"netpulse-isp-ticket.{ext}"
        else:
            rendered = exporter(report_obj, redact=redact).encode("utf-8")
            filename = f"netpulse-report.{ext}"

        self._send_bytes(
            HTTPStatus.OK,
            content_type,
            rendered,
            extra_headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    runner_fn: Callable[..., Any] | None = None,
    history_db: HistoryDB | None = None,
    watch_session: WatchSession | None = None,
) -> ThreadingHTTPServer:
    """Create and return a configured NetPulse ThreadingHTTPServer."""
    return NetPulseHTTPServer(
        server_address=(host, port),
        handler_class=NetPulseRequestHandler,
        runner_fn=runner_fn,
        history_db=history_db,
        watch_session=watch_session,
    )


def _open_browser_url(url: str) -> None:
    if is_termux() and shutil.which("termux-open-url"):
        try:
            run_command(["termux-open-url", url], timeout=4.0)
            return
        except (OSError, Exception):
            pass
    webbrowser.open(url)


def serve_ui(
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    """Start the local NetPulse web dashboard server until interrupted."""
    server = create_server(host=host, port=port)
    bound_host, bound_port = server.server_address[:2]
    display_host = "127.0.0.1" if bound_host in ("0.0.0.0", "") else str(bound_host)
    url = f"http://{display_host}:{bound_port}"
    print(f"NetPulse Web UI v{SERVER_VERSION} running at {url}")
    print("Press Ctrl+C to stop.")

    if open_browser:
        timer = threading.Timer(0.35, _open_browser_url, args=(url,))
        timer.daemon = True
        timer.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NetPulse Web UI...")
    finally:
        server.server_close()
