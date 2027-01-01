"""Wi-Fi link quality probe using `netsh wlan show interfaces` (with Linux fallback)."""

from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path
from typing import Any

from netpulse.checks._system import IS_WINDOWS, run_command
from netpulse.models import CheckResult

_KEY_MAP: dict[str, str] = {
    # English
    "name": "name",
    "description": "description",
    "state": "state",
    "ssid": "ssid",
    "bssid": "bssid",
    "ap bssid": "bssid",
    "radio type": "radio_type",
    "authentication": "auth",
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
    "身份验证": "auth",
    "波段": "band",
    "频段": "band",
    "频道": "channel",
    "信道": "channel",
    "接收速率 (mbps)": "rx_mbps",
    "接收速率(mbps)": "rx_mbps",
    "传输速率 (mbps)": "tx_mbps",
    "传输速率(mbps)": "tx_mbps",
    "信号": "signal_pct",
    # Turkish
    "ad": "name",
    "açıklama": "description",
    "durum": "state",
    "radyo türü": "radio_type",
    "kimlik doğrulama": "auth",
    "bant": "band",
    "kanal": "channel",
    "alma hızı (mbps)": "rx_mbps",
    "gönderme hızı (mbps)": "tx_mbps",
    "iletim hızı (mbps)": "tx_mbps",
    "sinyal": "signal_pct",
}

_NO_INTERFACE_MARKERS = (
    "no wireless interface",
    "wireless autoconfig service",
    "系统上没有无线接口",
    "sistemde kablosuz arabirim yok",
)

_CONNECTED_STATES = ("connected", "已连接", "bağlı")
_DISCONNECTED_STATES = ("disconnected", "已断开连接", "未连接", "bağlantı kesildi", "bağlı değil")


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
    """Infer Wi-Fi band, prioritizing explicit band label over channel number."""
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


def _infer_wifi_gen(radio_type: str | None) -> str | None:
    rt = (radio_type or "").lower()
    if "802.11be" in rt or "wi-fi 7" in rt:
        return "Wi-Fi 7"
    if "802.11ax" in rt or "wi-fi 6" in rt:
        return "Wi-Fi 6"
    if "802.11ac" in rt or "wi-fi 5" in rt:
        return "Wi-Fi 5"
    if "802.11n" in rt or "wi-fi 4" in rt:
        return "Wi-Fi 4"
    if re.search(r"802\.11g\b", rt):
        return "Wi-Fi 3 (g)"
    if re.search(r"802\.11a\b", rt):
        return "802.11a"
    if re.search(r"802\.11b\b", rt):
        return "802.11b"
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
        if peak > 2402 and "802.11be" in radio:
            return 320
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


def _is_connected(state: str | None) -> bool:
    if not state:
        return False
    low = state.strip().lower()
    if any(word in low for word in _DISCONNECTED_STATES):
        return False
    return any(word in low for word in _CONNECTED_STATES)


def _new_block() -> dict[str, Any]:
    return {
        "name": None,
        "description": None,
        "state": None,
        "ssid": None,
        "bssid": None,
        "radio_type": None,
        "auth": None,
        "raw_band": None,
        "channel": None,
        "rx_mbps": None,
        "tx_mbps": None,
        "signal_pct": None,
    }


def _finalize_block(block: dict[str, Any]) -> dict[str, Any]:
    band = _infer_band(block["raw_band"], block["channel"])
    sig = block["signal_pct"]
    est_rssi = round(sig / 2 - 100) if sig is not None else None
    wifi_gen = _infer_wifi_gen(block["radio_type"])
    return {
        "adapter": block["description"] or block["name"],
        "state": block["state"],
        "ssid": block["ssid"],
        "bssid": block["bssid"],
        "radio_type": block["radio_type"],
        "wifi_gen": wifi_gen,
        "auth": block["auth"],
        "band": band,
        "channel": block["channel"],
        "est_width_mhz": _infer_width_mhz(
            block["radio_type"],
            band,
            block["rx_mbps"],
            block["tx_mbps"],
        ),
        "rx_mbps": block["rx_mbps"],
        "tx_mbps": block["tx_mbps"],
        "signal_pct": sig,
        "est_rssi_dbm": est_rssi,
    }


def parse_wifi_interface(output: str) -> dict[str, Any]:
    """Parse `netsh wlan show interfaces` output into normalized metrics.

    Handles multiple adapters by selecting the first connected interface,
    and supports English, Simplified Chinese, and Turkish Windows labels.
    """
    low_output = output.lower()
    if any(marker in low_output for marker in _NO_INTERFACE_MARKERS):
        return _finalize_block(_new_block()) | {"state": "no_adapter"}

    blocks: list[dict[str, Any]] = []
    current = _new_block()
    has_data = False

    for line in output.splitlines():
        if ":" not in line:
            continue
        key_part, val_part = line.split(":", 1)
        key = re.sub(r"\s+", " ", key_part.strip()).lower()
        value = val_part.strip()

        field = _KEY_MAP.get(key)
        if not field:
            continue

        # A second "Name" line marks the start of another wireless interface block.
        if field == "name" and has_data and current["name"] is not None:
            blocks.append(current)
            current = _new_block()
            has_data = False

        has_data = True
        if field == "name" and current["name"] is None:
            current["name"] = value or None
        elif field == "description" and current["description"] is None:
            current["description"] = value or None
        elif field == "state" and current["state"] is None:
            current["state"] = value or None
        elif field == "ssid" and current["ssid"] is None:
            current["ssid"] = value or None
        elif field == "bssid" and current["bssid"] is None:
            current["bssid"] = value or None
        elif field == "radio_type" and current["radio_type"] is None:
            current["radio_type"] = value or None
        elif field == "auth" and current["auth"] is None:
            current["auth"] = value or None
        elif field == "band" and current["raw_band"] is None:
            current["raw_band"] = value or None
        elif field == "channel" and current["channel"] is None:
            current["channel"] = _parse_int(value)
        elif field == "rx_mbps" and current["rx_mbps"] is None:
            current["rx_mbps"] = _parse_float(value)
        elif field == "tx_mbps" and current["tx_mbps"] is None:
            current["tx_mbps"] = _parse_float(value)
        elif field == "signal_pct" and current["signal_pct"] is None:
            sig = _parse_int(value)
            if sig is not None:
                current["signal_pct"] = max(0, min(100, sig))

    if has_data:
        blocks.append(current)

    if not blocks:
        return _finalize_block(_new_block())

    chosen = next((b for b in blocks if _is_connected(b["state"])), blocks[0])
    return _finalize_block(chosen)


def _probe_linux_wifi() -> dict[str, Any] | None:
    """Lightweight fallback reading /proc/net/wireless and iwgetid on Linux."""
    wireless_path = Path("/proc/net/wireless")
    if not wireless_path.is_file():
        return None
    try:
        lines = wireless_path.read_text(encoding="utf-8", errors="ignore").splitlines()[2:]
    except OSError:
        return None
    for line in lines:
        if ":" not in line:
            continue
        iface, rest = line.split(":", 1)
        iface = iface.strip()
        parts = rest.split()
        if len(parts) < 3:
            continue
        try:
            rssi = int(float(parts[2].rstrip(".")))
        except ValueError:
            rssi = None
        sig_pct = max(0, min(100, int(round((rssi + 100) * 2)))) if rssi is not None else None
        ssid: str | None = None
        try:
            rc, out, _ = run_command(["iwgetid", iface, "-r"], timeout=3.0)
            if rc == 0 and out.strip():
                ssid = out.strip()
        except (OSError, subprocess.SubprocessError):
            pass
        return {
            "adapter": iface,
            "state": "connected",
            "ssid": ssid,
            "bssid": None,
            "radio_type": None,
            "wifi_gen": None,
            "auth": None,
            "band": None,
            "channel": None,
            "est_width_mhz": None,
            "rx_mbps": None,
            "tx_mbps": None,
            "signal_pct": sig_pct,
            "est_rssi_dbm": rssi,
        }
    return None


def _build_result_from_metrics(metrics: dict[str, Any], duration_ms: int) -> CheckResult:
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
    if metrics.get("wifi_gen"):
        details.append(f"Generation: {metrics['wifi_gen']} ({metrics.get('radio_type') or 'unknown'})")
    if metrics.get("auth"):
        details.append(f"Security: {metrics['auth']}")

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


def run_wifi_link() -> CheckResult:
    """Inspect active Wi-Fi adapter, band, channel, width, signal, and link rates."""
    t0 = time.perf_counter()
    if not IS_WINDOWS:
        linux_metrics = _probe_linux_wifi()
        duration_ms = int((time.perf_counter() - t0) * 1000)
        if linux_metrics is not None:
            return _build_result_from_metrics(linux_metrics, duration_ms)
        return CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="skipped",
            summary="No active Wi-Fi interface detected (Ethernet or non-Windows host).",
            duration_ms=duration_ms,
        )

    try:
        rc, out, err = run_command(["netsh", "wlan", "show", "interfaces"], timeout=10.0)
        output = out if out.strip() else err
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

    return _build_result_from_metrics(metrics, duration_ms)
