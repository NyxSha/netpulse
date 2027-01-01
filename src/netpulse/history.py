"""Zero-dependency SQLite persistence and before/after run comparison for NetPulse."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from .models import DiagnosticReport

DEFAULT_DB_PATH = Path.home() / ".netpulse" / "history.db"


def _extract_metric(report_dict: dict[str, Any], check_id: str, key: str) -> float | None:
    for chk in report_dict.get("checks") or []:
        if isinstance(chk, dict) and chk.get("id") == check_id:
            if chk.get("status") in ("error", "skipped"):
                return None
            val = (chk.get("metrics") or {}).get(key)
            if val is None or isinstance(val, bool):
                return None
            try:
                return float(val)
            except (TypeError, ValueError):
                return None
    return None


def _extract_sys_dns_ms(report_dict: dict[str, Any]) -> float | None:
    for chk in report_dict.get("checks") or []:
        if isinstance(chk, dict) and chk.get("id") == "dns_bench":
            m = chk.get("metrics") or {}
            for row in m.get("results") or []:
                if isinstance(row, dict) and row.get("is_system") and row.get("avg_ms") is not None:
                    try:
                        return float(row["avg_ms"])
                    except (TypeError, ValueError):
                        return None
    return None


def _extract_summary_row(run_id: str, d: dict[str, Any], pinned: bool) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "timestamp": d.get("timestamp", ""),
        "hostname": d.get("hostname", ""),
        "profile": d.get("profile", "full"),
        "grade": d.get("grade", "F"),
        "score": int(d.get("score") or 0),
        "headline": d.get("headline", ""),
        "pinned": pinned,
        "download_mbps": _extract_metric(d, "speed_test", "download_mbps"),
        "upload_mbps": _extract_metric(d, "speed_test", "upload_mbps"),
        "internet_ping_ms": _extract_metric(d, "internet_ping", "avg_ms"),
        "gateway_ping_ms": _extract_metric(d, "gateway_ping", "avg_ms"),
        "bloat_delta_ms": _extract_metric(d, "bufferbloat", "delta_ms"),
        "bloat_grade": next(
            (
                (c.get("metrics") or {}).get("bloat_grade")
                for c in (d.get("checks") or [])
                if isinstance(c, dict) and c.get("id") == "bufferbloat"
            ),
            None,
        ),
        "wifi_signal_pct": _extract_metric(d, "wifi_link", "signal_pct"),
    }


def compare_report_dicts(current: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    """Compute structured before/after metric deltas comparing `current` against `baseline`."""
    specs: list[tuple[str, str, str, bool]] = [
        # (key, label, unit, higher_is_better)
        ("download_mbps", "Download Speed", "Mbps", True),
        ("upload_mbps", "Upload Speed", "Mbps", True),
        ("gateway_ping_ms", "Gateway Ping", "ms", False),
        ("internet_ping_ms", "Internet Ping", "ms", False),
        ("internet_loss_pct", "Internet Loss", "%", False),
        ("bufferbloat_delta_ms", "Bufferbloat Delta", "ms", False),
        ("dns_system_ms", "System DNS", "ms", False),
        ("wifi_signal_pct", "Wi-Fi Signal", "%", True),
    ]

    def _vals(rep: dict[str, Any]) -> dict[str, float | None]:
        return {
            "download_mbps": _extract_metric(rep, "speed_test", "download_mbps"),
            "upload_mbps": _extract_metric(rep, "speed_test", "upload_mbps"),
            "gateway_ping_ms": _extract_metric(rep, "gateway_ping", "avg_ms"),
            "internet_ping_ms": _extract_metric(rep, "internet_ping", "avg_ms"),
            "internet_loss_pct": _extract_metric(rep, "internet_ping", "loss_pct"),
            "bufferbloat_delta_ms": _extract_metric(rep, "bufferbloat", "delta_ms"),
            "dns_system_ms": _extract_sys_dns_ms(rep),
            "wifi_signal_pct": _extract_metric(rep, "wifi_link", "signal_pct"),
        }

    b_vals = _vals(baseline)
    c_vals = _vals(current)
    metrics_diff: list[dict[str, Any]] = []
    for key, label, unit, higher_better in specs:
        bv = b_vals.get(key)
        cv = c_vals.get(key)
        if bv is None and cv is None:
            continue
        delta: float | None = None
        improved: bool | None = None
        if bv is not None and cv is not None:
            delta = round(cv - bv, 2)
            if abs(delta) >= 0.05:
                improved = (delta > 0) if higher_better else (delta < 0)
        metrics_diff.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "before": round(bv, 2) if bv is not None else None,
                "after": round(cv, 2) if cv is not None else None,
                "delta": delta,
                "improved": improved,
            }
        )

    score_before = int(baseline.get("score") or 0)
    score_after = int(current.get("score") or 0)
    return {
        "baseline_timestamp": baseline.get("timestamp", ""),
        "current_timestamp": current.get("timestamp", ""),
        "grade_before": baseline.get("grade", "F"),
        "grade_after": current.get("grade", "F"),
        "score_before": score_before,
        "score_after": score_after,
        "score_delta": score_after - score_before,
        "metrics": metrics_diff,
    }


class HistoryDB:
    """Thread-safe SQLite store for diagnostic run history and pinned baseline comparisons."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self._lock = threading.Lock()
        self._is_memory = str(db_path) == ":memory:"
        self._db_path = ":memory:" if self._is_memory else str(Path(db_path))
        if not self._is_memory:
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    grade TEXT NOT NULL,
                    profile TEXT NOT NULL DEFAULT 'full',
                    pinned INTEGER NOT NULL DEFAULT 0,
                    report_json TEXT NOT NULL
                )
                """
            )
            self._conn.commit()

    def save_report(self, run_id: str, report: DiagnosticReport | dict[str, Any]) -> None:
        data = report.to_dict() if hasattr(report, "to_dict") else dict(report)
        payload = json.dumps(data, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO runs (run_id, timestamp, score, grade, profile, pinned, report_json)
                VALUES (?, ?, ?, ?, ?, COALESCE((SELECT pinned FROM runs WHERE run_id = ?), 0), ?)
                """,
                (
                    run_id,
                    str(data.get("timestamp", "")),
                    int(data.get("score") or 0),
                    str(data.get("grade", "F")),
                    str(data.get("profile", "full")),
                    run_id,
                    payload,
                ),
            )
            self._conn.commit()

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT run_id, pinned, report_json FROM runs ORDER BY timestamp DESC, rowid DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            try:
                data = json.loads(row["report_json"])
            except json.JSONDecodeError:
                continue
            items.append(_extract_summary_row(row["run_id"], data, bool(row["pinned"])))
        return items

    def get_report_dict(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT report_json FROM runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            return json.loads(row["report_json"])
        except json.JSONDecodeError:
            return None

    def get_pinned_run_id(self) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT run_id FROM runs WHERE pinned = 1 LIMIT 1").fetchone()
        return str(row["run_id"]) if row else None

    def pin_run(self, run_id: str) -> bool:
        """Toggle baseline pin on `run_id`. Returns False if `run_id` does not exist."""
        with self._lock:
            row = self._conn.execute("SELECT pinned FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if row is None:
                return False
            currently_pinned = bool(row["pinned"])
            self._conn.execute("UPDATE runs SET pinned = 0 WHERE pinned = 1")
            if not currently_pinned:
                self._conn.execute("UPDATE runs SET pinned = 1 WHERE run_id = ?", (run_id,))
            self._conn.commit()
        return True

    def delete_run(self, run_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def clear(self) -> int:
        with self._lock:
            cur = self._conn.execute("DELETE FROM runs")
            self._conn.commit()
            return cur.rowcount

    def close(self) -> None:
        with self._lock:
            self._conn.close()
