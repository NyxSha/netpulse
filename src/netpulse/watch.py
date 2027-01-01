"""Continuous live latency & outage black-box monitor for NetPulse."""

from __future__ import annotations

import math
import queue
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable

from .checks.ping_jitter import get_default_gateway, ping_once_rtt

_SPARK_BARS = "▁▂▃▄▅▆▇█"
_HIGH_LATENCY_MS = 200.0
_OUTAGE_THRESHOLD = 3


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return round(s[0], 1)
    rank = (pct / 100.0) * (len(s) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return round(s[low], 1)
    return round(s[low] + (s[high] - s[low]) * (rank - low), 1)


class WatchSession:
    """Thread-safe continuous monitor probing Gateway and Internet targets on an interval."""

    def __init__(
        self,
        max_samples: int = 300,
        probe_fn: Callable[[str], float | None] | None = None,
        gateway_fn: Callable[[], str | None] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._max_samples = max(20, int(max_samples))
        self._probe_fn = probe_fn or (lambda host: ping_once_rtt(host, timeout_ms=900))
        self._gateway_fn = gateway_fn or get_default_gateway
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._running = False
        self._target = "1.1.1.1"
        self._gateway: str | None = None
        self._interval = 1.0
        self._seq = 0
        self._samples: deque[dict[str, Any]] = deque(maxlen=self._max_samples)
        self._incidents: list[dict[str, Any]] = []
        self._subscribers: list[queue.Queue[dict[str, Any]]] = []
        self._consec_losses = 0
        self._consec_spikes = 0
        self._open_outage: dict[str, Any] | None = None
        self._open_spike: dict[str, Any] | None = None

    def start(self, target: str = "1.1.1.1", interval: float = 1.0) -> dict[str, Any]:
        with self._lock:
            if self._running:
                return self._snapshot_unlocked()
            self._target = target.strip() or "1.1.1.1"
            self._interval = max(0.5, min(10.0, float(interval)))
            self._gateway = self._gateway_fn()
            self._seq = 0
            self._samples.clear()
            self._incidents.clear()
            self._consec_losses = 0
            self._consec_spikes = 0
            self._open_outage = None
            self._open_spike = None
            self._stop_event.clear()
            self._running = True
            self._thread = threading.Thread(target=self._loop, name="netpulse-watch", daemon=True)
            self._thread.start()
            return self._snapshot_unlocked()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            if not self._running:
                return self._snapshot_unlocked()
            self._stop_event.set()
            thread = self._thread
        if thread is not None:
            thread.join(timeout=2.5)
        with self._lock:
            self._running = False
            self._close_open_incidents_unlocked(_now_iso())
            return self._snapshot_unlocked()

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=128)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            try:
                self._subscribers.remove(q)
            except ValueError:
                pass

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot_unlocked()

    def _close_open_incidents_unlocked(self, ts: str) -> None:
        if self._open_outage is not None:
            self._open_outage["end_ts"] = ts
            self._open_outage["active"] = False
            self._open_outage = None
        if self._open_spike is not None:
            self._open_spike["end_ts"] = ts
            self._open_spike["active"] = False
            self._open_spike = None

    def _record_sample_unlocked(
        self,
        ts: str,
        gw_ms: float | None,
        inet_ms: float | None,
    ) -> dict[str, Any]:
        self._seq += 1
        sample = {
            "seq": self._seq,
            "ts": ts,
            "gw_ms": round(gw_ms, 1) if gw_ms is not None else None,
            "inet_ms": round(inet_ms, 1) if inet_ms is not None else None,
            "gw_lost": gw_ms is None,
            "inet_lost": inet_ms is None,
        }
        self._samples.append(sample)

        # Outage detection (>= 3 consecutive internet losses)
        if inet_ms is None:
            self._consec_losses += 1
            if self._consec_losses >= _OUTAGE_THRESHOLD:
                if self._open_outage is None:
                    cause = "local_wifi_or_router" if gw_ms is None else "isp_upstream"
                    inc = {
                        "type": "outage",
                        "cause": cause,
                        "start_ts": ts,
                        "end_ts": None,
                        "samples": self._consec_losses,
                        "peak_ms": None,
                        "active": True,
                    }
                    self._open_outage = inc
                    self._incidents.insert(0, inc)
                    del self._incidents[50:]
                else:
                    self._open_outage["samples"] = self._consec_losses
        else:
            self._consec_losses = 0
            if self._open_outage is not None:
                self._open_outage["end_ts"] = ts
                self._open_outage["active"] = False
                self._open_outage = None

        # High-latency burst detection (>= 3 consecutive > 200ms)
        if inet_ms is not None and inet_ms >= _HIGH_LATENCY_MS:
            self._consec_spikes += 1
            if self._consec_spikes >= _OUTAGE_THRESHOLD:
                if self._open_spike is None:
                    cause = "local_wifi_or_router" if (gw_ms or 0) >= _HIGH_LATENCY_MS * 0.6 else "isp_upstream"
                    inc = {
                        "type": "lag_burst",
                        "cause": cause,
                        "start_ts": ts,
                        "end_ts": None,
                        "samples": self._consec_spikes,
                        "peak_ms": round(inet_ms, 1),
                        "active": True,
                    }
                    self._open_spike = inc
                    self._incidents.insert(0, inc)
                    del self._incidents[50:]
                else:
                    self._open_spike["samples"] = self._consec_spikes
                    self._open_spike["peak_ms"] = max(float(self._open_spike["peak_ms"] or 0), round(inet_ms, 1))
        else:
            self._consec_spikes = 0
            if self._open_spike is not None:
                self._open_spike["end_ts"] = ts
                self._open_spike["active"] = False
                self._open_spike = None

        return sample

    def _stats_unlocked(self) -> dict[str, Any]:
        items = list(self._samples)
        sent = len(items)
        inet_rtts = [s["inet_ms"] for s in items if s["inet_ms"] is not None]
        received = len(inet_rtts)
        loss_pct = round(((sent - received) / sent) * 100.0, 1) if sent > 0 else 0.0
        uptime_pct = round(100.0 - loss_pct, 1)
        if len(inet_rtts) >= 2:
            diffs = [abs(inet_rtts[i] - inet_rtts[i - 1]) for i in range(1, len(inet_rtts))]
            jitter_ms = round(sum(diffs) / len(diffs), 1)
        else:
            jitter_ms = 0.0 if inet_rtts else None

        if self._open_outage is not None:
            health = "outage"
        elif loss_pct >= 2.0 or (jitter_ms is not None and jitter_ms >= 20.0) or self._open_spike is not None:
            health = "degraded"
        else:
            health = "healthy"

        return {
            "sent": sent,
            "received": received,
            "loss_pct": loss_pct,
            "uptime_pct": uptime_pct,
            "current_ms": items[-1]["inet_ms"] if items else None,
            "current_gw_ms": items[-1]["gw_ms"] if items else None,
            "p50_ms": _percentile(inet_rtts, 50.0),
            "p95_ms": _percentile(inet_rtts, 95.0),
            "jitter_ms": jitter_ms,
            "health": health,
        }

    def _snapshot_unlocked(self) -> dict[str, Any]:
        return {
            "running": self._running,
            "target": self._target,
            "gateway": self._gateway,
            "interval": self._interval,
            "stats": self._stats_unlocked(),
            "samples": list(self._samples),
            "incidents": [dict(i) for i in self._incidents],
        }

    def _broadcast(self, event_name: str, payload: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers)
        msg = {"event": event_name, "data": payload}
        for q in subs:
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            tick_start = time.monotonic()
            ts = _now_iso()
            gw = self._gateway
            inet_ms = self._probe_fn(self._target)
            gw_ms = self._probe_fn(gw) if gw else None

            with self._lock:
                sample = self._record_sample_unlocked(ts, gw_ms, inet_ms)
                stats = self._stats_unlocked()
                incidents = [dict(i) for i in self._incidents[:15]]

            self._broadcast("sample", {"sample": sample, "stats": stats, "incidents": incidents})

            elapsed = time.monotonic() - tick_start
            wait_s = max(0.05, self._interval - elapsed)
            self._stop_event.wait(timeout=wait_s)

        with self._lock:
            self._running = False


def render_sparkline(samples: list[float | None], width: int = 20, ascii_only: bool = False) -> str:
    """Render a compact Unicode (or ASCII fallback) sparkline for latency samples."""
    chars = ".:-=+*#@" if ascii_only else _SPARK_BARS
    recent = samples[-width:]
    nums = [v for v in recent if v is not None]
    if not nums:
        return ""
    hi = max(max(nums), 10.0)
    out: list[str] = []
    for v in recent:
        if v is None:
            out.append("x")
        else:
            idx = int(round((v / hi) * (len(chars) - 1)))
            idx = max(0, min(len(chars) - 1, idx))
            out.append(chars[idx])
    return "".join(out)


def run_cli_watch(
    target: str = "1.1.1.1",
    interval: float = 1.0,
    duration: float | None = None,
    use_color: bool = True,
    ascii_only: bool = False,
) -> int:
    """Run live continuous ping monitoring in the terminal until Ctrl+C or `duration` seconds."""
    session = WatchSession()
    snap = session.start(target=target, interval=interval)
    gw = snap["gateway"] or "n/a"
    print(f"NetPulse Live Monitor | Target: {target} | Gateway: {gw} | Interval: {interval:g}s")
    print("Press Ctrl+C to stop.\n")

    q = session.subscribe()
    deadline = (time.monotonic() + duration) if duration is not None else None
    try:
        while deadline is None or time.monotonic() < deadline:
            try:
                msg = q.get(timeout=0.5)
            except queue.Empty:
                continue
            payload = msg["data"]
            s = payload["sample"]
            st = payload["stats"]
            inet_txt = f"{s['inet_ms']:>5.1f} ms" if s["inet_ms"] is not None else " TIMEOUT"
            gw_txt = f"{s['gw_ms']:>5.1f} ms" if s["gw_ms"] is not None else "  n/a   "
            health = st["health"].upper()
            if use_color:
                code = "32" if health == "HEALTHY" else ("33" if health == "DEGRADED" else "31")
                health_txt = f"\033[{code}m{health:<8}\033[0m"
            else:
                health_txt = f"{health:<8}"
            recent_vals = [x["inet_ms"] for x in session.status()["samples"][-24:]]
            spark = render_sparkline(recent_vals, width=24, ascii_only=ascii_only)
            sys.stdout.write(
                f"[{s['ts'][11:19]}] {health_txt} gw:{gw_txt}  inet:{inet_txt}  "
                f"loss:{st['loss_pct']:>4.1f}%  p95:{st['p95_ms'] if st['p95_ms'] is not None else '-':>5}  {spark}\n"
            )
            sys.stdout.flush()
    except KeyboardInterrupt:
        print("\nStopping monitor...")
    finally:
        session.unsubscribe(q)
        final = session.stop()
        fs = final["stats"]
        print(
            f"\nSummary: sent={fs['sent']} recv={fs['received']} loss={fs['loss_pct']}% "
            f"uptime={fs['uptime_pct']}% p50={fs['p50_ms']}ms p95={fs['p95_ms']}ms "
            f"incidents={len(final['incidents'])}"
        )
    return 0
