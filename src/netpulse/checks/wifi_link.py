"""Wi-Fi link quality probe using `netsh wlan show interfaces`."""

from __future__ import annotations

import locale
import re
import subprocess
import time
from typing import Any

from netpulse.models import CheckResult

_ENCODINGS = tuple(dict.fromkeys(("utf-8", locale.getpreferredencoding(False) or "utf-8", "gb18030", "cp437")))
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_KEY_MAP: dict[str, str] = {
    "name": "name",
    "description": "description",
    "state": "state",
    "ssid": "ssid",
    "bssid": "bssid",
    "ap bssid": "bssid",
    "radio type": "radio_type",
    "band": "band",
    "channel": "channel",
    "receive rate (mbps)": "rx_mbps",
    "transmit rate (mbps)": "tx_mbps",
    "signal": "signal_pct",
    # Simplified Chinese
    "名称": "name",
    "说明": "description",
    "描述": "description",
    "状态": "state",
    "无线电类型": "radio_type",
    "波段": "band",
    "频段": "band",
    "频道": "channel",
    "信道": "channel",
    "接收速率 (mbps)": "rx_mbps",
    "接收速率(mbps)": "rx_mbps",
    "传输速率 (mbps)": "tx_mbps",
    "传输速率(mbps)": "tx_mbps",
    "信号": "signal_pct",
}

_NO_INTERFACE_MARKERS = (
    "no wireless interface",
    "wireless autoconfig service",
    "系统上没有无线接口",
)

_CONNECTED_STATES = ("connected", "已连接")
_DISCONNECTED_STATES = ("disconnected", "已断开连接", "未连接")


def _decode_bytes(raw: bytes) -> str:
    for enc in _ENCODINGS:
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _run_command(cmd: list[str], timeout: int = 10) -> tuple[int, str]:
    proc = subprocess.run(
        cmd,
        capture_output=True,
        timeout=timeout,
        creationflags=_CREATE_NO_WINDOW,
    )
    out = _decode_bytes(proc.stdout or b"")
    err = _decode_bytes(proc.stderr or b"")
    combined = out if out.strip() else err
    return proc.returncode, combined


def _parse_float(value: str) -> float | None:
    match = re.search(r"(\d+(?:[.,]\d+)?)", value)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:
        return None


def _parse_int(value: str) -> int | None:
    match = re.search(r"(\d+)", value)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _infer_band(raw_band: str | None, channel: int | None) -> str | None:
    if raw_band:
        norm = raw_band.lower().replace(",", ".")
        if "6" in norm and "2.4" not in norm:
            return "6 GHz"
        if "5" in norm:
            return "5 GHz"
        if "2.4" in norm:
            return "2.4 GHz"
    if channel is not None:
        if 1 <= channel <= 14:
            return "2.4 GHz"
        if 32 <= channel <= 177:
            return "5 GHz"
        if channel > 177:
            return "6 GHz"
    return None


def _infer_width_mhz(
    radio_type: str | None,
    band: str | None,
    rx_mbps: float | None,
    tx_mbps: float | None,
) -> int | None:
    rates = [r for r in (rx_mbps, tx_mbps) if r is not None and r > 0]
    peak = max(rates) if rates else 0.0
    radio = (radio_type or "").lower()

    if "802.11ax" in radio or "802.11be" in radio:
        if band == "2.4 GHz":
            if peak > 287:
                return 40
            return 20 if peak > 0 else None
        if peak > 1201:
            return 160
        if peak > 574:
            return 80
        if peak > 287:
            return 40
        return 20 if peak > 0 else None
    if "802.11ac" in radio:
        if peak > 867:
            return 160
        if peak > 400:
            return 80
        if peak > 173:
            return 40
        return 20 if peak > 0 else None
    if "802.11n" in radio:
        if peak >= 150:
            return 40
        return 20 if peak > 0 else None
    if re.search(r"802\.11[bga]\b", radio):
        return 20

    if peak > 867:
        return 160
    if peak > 400:
        return 80
    if peak > 150:
        return 40
    if peak > 0:
        return 20
    return None


def parse_wifi_interface(output: str) -> dict[str, Any]:
    """Parse `netsh wlan show interfaces` output into normalized metrics."""
    info: dict[str, Any] = {
        "adapter": None,
        "state": None,
        "ssid": None,
        "bssid": None,
        "radio_type": None,
        "band": None,
        "channel": None,
        "est_width_mhz": None,
        "rx_mbps": None,
        "tx_mbps": None,
        "signal_pct": None,
        "est_rssi_dbm": None,
    }

    low_output = output.lower()
    if any(marker in low_output for marker in _NO_INTERFACE_MARKERS):
        info["state"] = "no_adapter"
        return info

    raw_name: str | None = None
    raw_desc: str | None = None
    raw_band: str | None = None

    for line in output.splitlines():
        if ":" not in line:
            continue
        key_part, val_part = line.split(":", 1)
        key = re.sub(r"\s+", " ", key_part.strip()).lower()
        value = val_part.strip()

        field = _KEY_MAP.get(key)
        if not field:
            continue

        if field == "name" and raw_name is None:
            raw_name = value or None
        elif field == "description" and raw_desc is None:
            raw_desc = value or None
        elif field == "state" and info["state"] is None:
            info["state"] = value or None
        elif field == "ssid" and info["ssid"] is None:
            info["ssid"] = value or None
        elif field == "bssid" and info["bssid"] is None:
            info["bssid"] = value or None
        elif field == "radio_type" and info["radio_type"] is None:
            info["radio_type"] = value or None
        elif field == "band" and raw_band is None:
            raw_band = value or None
        elif field == "channel" and info["channel"] is None:
            info["channel"] = _parse_int(value)
        elif field == "rx_mbps" and info["rx_mbps"] is None:
            info["rx_mbps"] = _parse_float(value)
        elif field == "tx_mbps" and info["tx_mbps"] is None:
            info["tx_mbps"] = _parse_float(value)
        elif field == "signal_pct" and info["signal_pct"] is None:
            sig = _parse_int(value)
            if sig is not None:
                info["signal_pct"] = max(0, min(100, sig))

    info["adapter"] = raw_desc or raw_name
    info["band"] = _infer_band(raw_band, info["channel"])
    if info["signal_pct"] is not None:
        info["est_rssi_dbm"] = round(info["signal_pct"] / 2 - 100)
    info["est_width_mhz"] = _infer_width_mhz(
        info["radio_type"],
        info["band"],
        info["rx_mbps"],
        info["tx_mbps"],
    )
    return info


def _is_connected(state: str | None) -> bool:
    if not state:
        return False
    low = state.strip().lower()
    if any(word in low for word in _DISCONNECTED_STATES):
        return False
    return any(word in low for word in _CONNECTED_STATES)


def run_wifi_link() -> CheckResult:
    """Inspect active Wi-Fi adapter, band, channel, width, signal, and link rates."""
    t0 = time.perf_counter()
    try:
        rc, output = _run_command(["netsh", "wlan", "show", "interfaces"], timeout=10)
    except FileNotFoundError:
        return CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="skipped",
            summary="netsh utility is not available on this system.",
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
    except subprocess.TimeoutExpired:
        return CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="error",
            summary="Timed out querying Wi-Fi interface.",
            error="netsh wlan show interfaces timed out",
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
    except OSError as exc:
        return CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="error",
            summary=f"Failed to query Wi-Fi interface: {exc}",
            error=str(exc),
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    metrics = parse_wifi_interface(output)
    duration_ms = int((time.perf_counter() - t0) * 1000)

    if metrics["state"] == "no_adapter" or (rc != 0 and not metrics["adapter"]):
        return CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="skipped",
            summary="No Wi-Fi adapter detected (possibly using Ethernet).",
            metrics=metrics,
            duration_ms=duration_ms,
        )

    if not _is_connected(metrics["state"]):
        state_label = metrics["state"] or "disconnected"
        return CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="skipped" if not metrics["adapter"] else "warn",
            summary=f"Wi-Fi is not connected ({state_label}).",
            metrics=metrics,
            details=["Using Ethernet or Wi-Fi is currently disconnected."],
            duration_ms=duration_ms,
        )

    signal_pct = metrics["signal_pct"]
    band = metrics["band"]
    rx_mbps = metrics["rx_mbps"]
    tx_mbps = metrics["tx_mbps"]

    status = "ok"
    details: list[str] = []
    if signal_pct is not None and signal_pct < 60:
        status = "warn"
        details.append(f"Weak Wi-Fi signal: {signal_pct}% (~{metrics['est_rssi_dbm']} dBm).")
    if band == "2.4 GHz" and rx_mbps is not None and rx_mbps <= 72:
        status = "warn"
        details.append(f"Low 2.4 GHz receive link rate ({rx_mbps:g} Mbps).")

    parts: list[str] = []
    if band:
        parts.append(band)
    if metrics["channel"] is not None:
        parts.append(f"ch {metrics['channel']}")
    if metrics["est_width_mhz"] is not None:
        parts.append(f"~{metrics['est_width_mhz']} MHz")
    if signal_pct is not None:
        parts.append(f"{signal_pct}%")
    if rx_mbps is not None and tx_mbps is not None:
        parts.append(f"Rx {rx_mbps:g} / Tx {tx_mbps:g} Mbps")
    elif rx_mbps is not None:
        parts.append(f"Rx {rx_mbps:g} Mbps")

    summary = ", ".join(parts) if parts else "Wi-Fi connected."
    if metrics["ssid"]:
        summary = f"{metrics['ssid']} — {summary}"

    return CheckResult(
        id="wifi_link",
        name="Wi-Fi Link",
        status=status,
        summary=summary,
        metrics=metrics,
        details=details,
        duration_ms=duration_ms,
    )
