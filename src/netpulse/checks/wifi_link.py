"""Wi-Fi link quality probe for Windows, Linux, macOS, and Android Termux."""

from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from netpulse.checks._system import (
    IS_LINUX,
    IS_MACOS,
    IS_WINDOWS,
    freq_mhz_to_band_channel,
    is_termux,
    rssi_dbm_to_pct,
    run_command,
)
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


_NMCLI_ACTIVE_MARKERS = frozenset({"yes", "evet", "是", "*", "true"})
_MACOS_SEC_MAP: dict[str, str] = {
    "spairport_security_mode_none": "Open",
    "spairport_security_mode_wep": "WEP",
    "spairport_security_mode_wpa_personal": "WPA-Personal",
    "spairport_security_mode_wpa2_personal": "WPA2-Personal",
    "spairport_security_mode_wpa2_enterprise": "WPA2-Enterprise",
    "spairport_security_mode_wpa3_personal": "WPA3-Personal",
    "spairport_security_mode_wpa3_transition": "WPA2/WPA3-Personal",
    "spairport_security_mode_wpa3_enterprise": "WPA3-Enterprise",
    "spairport_security_mode_wpa2_wpa3_personal": "WPA2/WPA3-Personal",
}


def _split_nmcli_terse(line: str) -> list[str]:
    return [part.replace(r"\:", ":").replace(r"\\", "\\") for part in re.split(r"(?<!\\):", line)]


def _normalize_macos_security(raw: str | None) -> str | None:
    if not raw:
        return None
    low = raw.strip().lower()
    if low in _MACOS_SEC_MAP:
        return _MACOS_SEC_MAP[low]
    cleaned = re.sub(r"^spairport_security_mode_", "", low).replace("_", " ").strip()
    return cleaned.upper() if cleaned in ("wpa", "wpa2", "wpa3", "wep") else cleaned.title() if cleaned else None


def _parse_macos_channel_str(raw: Any) -> tuple[int | None, str | None, int | None]:
    if raw is None:
        return None, None, None
    text = str(raw).strip()
    ch = _parse_int(text)
    band: str | None = None
    width: int | None = None
    low = text.lower()
    if "6ghz" in low or "6 ghz" in low:
        band = "6 GHz"
    elif "5ghz" in low or "5 ghz" in low:
        band = "5 GHz"
    elif "2.4ghz" in low or "2.4 ghz" in low:
        band = "2.4 GHz"
    elif ch is not None:
        band = _infer_band(None, ch)
    wm = re.search(r"(\d{2,3})\s*mhz", low)
    if wm:
        try:
            width = int(wm.group(1))
        except ValueError:
            width = None
    return ch, band, width


def parse_termux_wifi_connection(raw_json: str) -> dict[str, Any] | None:
    """Parse `termux-wifi-connectioninfo` JSON into normalized wifi_link metrics."""
    try:
        data = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None

    supplicant = str(data.get("supplicant_state") or "").upper()
    if supplicant in ("DISCONNECTED", "INACTIVE", "INTERFACE_DISABLED", "UNINITIALIZED"):
        return None
    bssid = data.get("bssid")
    raw_ssid = data.get("ssid")
    freq = data.get("frequency_mhz")
    if not bssid and not raw_ssid and not freq:
        return None

    ssid_str = str(raw_ssid).strip() if raw_ssid is not None else ""
    if not ssid_str or ssid_str.lower() in ("<unknown ssid>", "0x", "null"):
        ssid: str | None = None
    else:
        ssid = ssid_str.strip('"')

    band, channel = freq_mhz_to_band_channel(freq)
    rssi_raw = data.get("rssi")
    try:
        rssi = int(round(float(rssi_raw))) if rssi_raw is not None and int(rssi_raw) > -127 else None
    except (TypeError, ValueError):
        rssi = None
    sig_pct = rssi_dbm_to_pct(rssi)

    speed_raw = data.get("link_speed_mbps")
    try:
        speed = float(speed_raw) if speed_raw is not None and float(speed_raw) > 0 else None
    except (TypeError, ValueError):
        speed = None

    radio_type: str | None = None
    wifi_gen: str | None = None
    if band == "6 GHz":
        radio_type = "802.11ax"
        wifi_gen = "Wi-Fi 6E"
    elif speed is not None and speed >= 1100:
        radio_type = "802.11ax"
        wifi_gen = "Wi-Fi 6"
    elif band == "5 GHz" and speed is not None and speed >= 400:
        radio_type = "802.11ac"
        wifi_gen = "Wi-Fi 5"

    return {
        "adapter": "wlan0 (Termux)",
        "state": "connected",
        "ssid": ssid,
        "bssid": str(bssid).strip() if bssid and str(bssid) != "02:00:00:00:00:00" else None,
        "radio_type": radio_type,
        "wifi_gen": wifi_gen,
        "auth": None,
        "band": band,
        "channel": channel,
        "est_width_mhz": _infer_width_mhz(radio_type, band, speed, speed),
        "rx_mbps": speed,
        "tx_mbps": speed,
        "signal_pct": sig_pct,
        "est_rssi_dbm": rssi,
    }


def parse_macos_wifi_profiler(raw_json: str) -> dict[str, Any] | None:
    """Parse `system_profiler SPAirPortDataType -json` output into normalized wifi_link metrics."""
    try:
        root = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(root, dict):
        return None

    sections = root.get("SPAirPortDataType")
    if not isinstance(sections, list):
        return None

    for sec in sections:
        if not isinstance(sec, dict):
            continue
        ifaces = sec.get("spairport_airport_interfaces")
        if not isinstance(ifaces, list):
            continue
        for iface in ifaces:
            if not isinstance(iface, dict):
                continue
            cur = iface.get("spairport_current_network_information")
            if not isinstance(cur, dict):
                continue
            name_raw = str(cur.get("_name") or "").strip()
            ssid = None if not name_raw or name_raw.lower() == "<redacted>" else name_raw
            radio_type = str(cur.get("spairport_network_phymode") or "").strip() or None
            channel, band, width = _parse_macos_channel_str(cur.get("spairport_network_channel"))

            rssi: int | None = None
            sig_noise = cur.get("spairport_signal_noise")
            if sig_noise is not None:
                rm = re.search(r"(-?\d+)\s*dBm", str(sig_noise), re.IGNORECASE)
                if rm:
                    rssi = int(rm.group(1))
            sig_pct = rssi_dbm_to_pct(rssi)

            rate_raw = cur.get("spairport_network_rate")
            tx_mbps = _parse_float(str(rate_raw)) if rate_raw is not None else None
            if width is None:
                width = _infer_width_mhz(radio_type, band, tx_mbps, tx_mbps)

            return {
                "adapter": str(iface.get("_name") or "en0"),
                "state": "connected",
                "ssid": ssid,
                "bssid": str(cur.get("spairport_network_bssid")).strip() if cur.get("spairport_network_bssid") else None,
                "radio_type": radio_type,
                "wifi_gen": _infer_wifi_gen(radio_type),
                "auth": _normalize_macos_security(cur.get("spairport_security_mode")),
                "band": band,
                "channel": channel,
                "est_width_mhz": width,
                "rx_mbps": tx_mbps,
                "tx_mbps": tx_mbps,
                "signal_pct": sig_pct,
                "est_rssi_dbm": rssi,
            }
    return None


def parse_linux_iw_link(iface: str, iw_link_out: str, iw_dev_out: str = "") -> dict[str, Any] | None:
    """Parse `iw dev <iface> link` (plus optional `iw dev`) output into normalized wifi_link metrics."""
    if not iw_link_out or "not connected" in iw_link_out.lower():
        return None
    bssid_m = re.search(r"Connected to\s+([0-9a-fA-F:]{17})", iw_link_out)
    if not bssid_m:
        return None

    ssid_m = re.search(r"^\s*SSID:\s*(.+)$", iw_link_out, re.MULTILINE)
    freq_m = re.search(r"^\s*freq:\s*([\d.]+)", iw_link_out, re.MULTILINE)
    sig_m = re.search(r"^\s*signal:\s*(-?\d+(?:\.\d+)?)\s*dBm", iw_link_out, re.MULTILINE)
    rx_m = re.search(r"^\s*rx bitrate:\s*([\d.]+)\s*MBit/s(.*)$", iw_link_out, re.MULTILINE | re.IGNORECASE)
    tx_m = re.search(r"^\s*tx bitrate:\s*([\d.]+)\s*MBit/s(.*)$", iw_link_out, re.MULTILINE | re.IGNORECASE)

    freq = float(freq_m.group(1)) if freq_m else None
    band, channel = freq_mhz_to_band_channel(freq)
    rssi = int(round(float(sig_m.group(1)))) if sig_m else None
    sig_pct = rssi_dbm_to_pct(rssi)
    rx_mbps = float(rx_m.group(1)) if rx_m else None
    tx_mbps = float(tx_m.group(1)) if tx_m else None

    rate_flags = f"{rx_m.group(2) if rx_m else ''} {tx_m.group(2) if tx_m else ''}"
    radio_type: str | None = None
    if re.search(r"\bEHT\b", rate_flags):
        radio_type = "802.11be"
    elif re.search(r"\bHE\b", rate_flags):
        radio_type = "802.11ax"
    elif re.search(r"\bVHT\b", rate_flags):
        radio_type = "802.11ac"
    elif re.search(r"\bHT\b", rate_flags):
        radio_type = "802.11n"

    width: int | None = None
    wm_link = re.search(r"\b(20|40|80|160|320)MHz\b", rate_flags, re.IGNORECASE)
    if wm_link:
        width = int(wm_link.group(1))
    elif iw_dev_out:
        wm_dev = re.search(r"\bwidth:\s*(\d+)\s*MHz", iw_dev_out, re.IGNORECASE)
        if wm_dev:
            width = int(wm_dev.group(1))
    if width is None:
        width = _infer_width_mhz(radio_type, band, rx_mbps, tx_mbps)

    wifi_gen = _infer_wifi_gen(radio_type)
    if wifi_gen == "Wi-Fi 6" and band == "6 GHz":
        wifi_gen = "Wi-Fi 6E"

    return {
        "adapter": iface,
        "state": "connected",
        "ssid": ssid_m.group(1).strip() if ssid_m else None,
        "bssid": bssid_m.group(1).lower(),
        "radio_type": radio_type,
        "wifi_gen": wifi_gen,
        "auth": None,
        "band": band,
        "channel": channel,
        "est_width_mhz": width,
        "rx_mbps": rx_mbps,
        "tx_mbps": tx_mbps,
        "signal_pct": sig_pct,
        "est_rssi_dbm": rssi,
    }


def parse_nmcli_wifi_active(nmcli_out: str) -> dict[str, Any] | None:
    """Parse `nmcli -t -f ACTIVE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,SECURITY,DEVICE dev wifi`."""
    for raw_line in nmcli_out.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        cols = _split_nmcli_terse(line)
        if len(cols) < 8:
            continue
        if cols[0].strip().lower() not in _NMCLI_ACTIVE_MARKERS:
            continue
        ssid = cols[1].strip() or None
        bssid = cols[2].strip().lower() or None
        channel = _parse_int(cols[3])
        freq_mhz = _parse_float(cols[4])
        band, freq_ch = freq_mhz_to_band_channel(freq_mhz)
        if channel is None:
            channel = freq_ch
        if band is None:
            band = _infer_band(None, channel)
        rate = _parse_float(cols[5])
        sig = _parse_int(cols[6])
        sig_pct = max(0, min(100, sig)) if sig is not None else None
        est_rssi = round(sig_pct / 2 - 100) if sig_pct is not None else None
        auth = cols[7].strip() or None
        device = cols[8].strip() if len(cols) >= 9 and cols[8].strip() else "wlan0"
        return {
            "adapter": device,
            "state": "connected",
            "ssid": ssid,
            "bssid": bssid,
            "radio_type": None,
            "wifi_gen": None,
            "auth": auth,
            "band": band,
            "channel": channel,
            "est_width_mhz": _infer_width_mhz(None, band, rate, rate),
            "rx_mbps": rate,
            "tx_mbps": rate,
            "signal_pct": sig_pct,
            "est_rssi_dbm": est_rssi,
        }
    return None


def _probe_termux_wifi() -> tuple[dict[str, Any] | None, str | None]:
    try:
        rc, out, err = run_command(["termux-wifi-connectioninfo"], timeout=6.0)
    except FileNotFoundError:
        return None, "missing_termux_api"
    except (OSError, subprocess.SubprocessError):
        return None, "termux_api_error"
    if rc != 0 or not out.strip():
        return None, "termux_api_error" if err.strip() else "disconnected"
    parsed = parse_termux_wifi_connection(out)
    return parsed, None if parsed else "disconnected"


def _probe_macos_wifi() -> dict[str, Any] | None:
    try:
        rc, out, _ = run_command(["system_profiler", "SPAirPortDataType", "-json"], timeout=15.0)
    except (OSError, subprocess.SubprocessError):
        return None
    if rc != 0 or not out.strip():
        return None
    return parse_macos_wifi_profiler(out)


def _list_linux_wireless_ifaces() -> list[str]:
    ifaces: list[str] = []
    try:
        rc, out, _ = run_command(["iw", "dev"], timeout=4.0)
        if rc == 0:
            ifaces.extend(re.findall(r"^\s*Interface\s+(\S+)", out, re.MULTILINE))
    except (OSError, subprocess.SubprocessError):
        pass
    net_dir = Path("/sys/class/net")
    if net_dir.is_dir():
        try:
            for entry in sorted(net_dir.iterdir()):
                if (entry / "wireless").exists() and entry.name not in ifaces:
                    ifaces.append(entry.name)
        except OSError:
            pass
    return ifaces


def _probe_linux_wifi() -> dict[str, Any] | None:
    """Query Linux Wi-Fi link via `iw`, `nmcli`, and `/proc/net/wireless` fallback."""
    iw_data: dict[str, Any] | None = None
    iw_dev_out = ""
    try:
        rc, out, _ = run_command(["iw", "dev"], timeout=4.0)
        if rc == 0:
            iw_dev_out = out
    except (OSError, subprocess.SubprocessError):
        pass

    for iface in _list_linux_wireless_ifaces():
        try:
            rc, link_out, _ = run_command(["iw", "dev", iface, "link"], timeout=4.0)
            if rc == 0:
                parsed = parse_linux_iw_link(iface, link_out, iw_dev_out)
                if parsed is not None:
                    iw_data = parsed
                    break
        except (OSError, subprocess.SubprocessError):
            continue

    nmcli_data: dict[str, Any] | None = None
    try:
        rc, nm_out, _ = run_command(
            [
                "nmcli",
                "-t",
                "-f",
                "ACTIVE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,SECURITY,DEVICE",
                "dev",
                "wifi",
            ],
            timeout=6.0,
        )
        if rc == 0 and nm_out.strip():
            nmcli_data = parse_nmcli_wifi_active(nm_out)
    except (OSError, subprocess.SubprocessError):
        pass

    if iw_data is not None and nmcli_data is not None:
        merged = dict(iw_data)
        for key in ("ssid", "bssid", "auth", "band", "channel", "est_width_mhz", "rx_mbps", "tx_mbps"):
            if merged.get(key) is None and nmcli_data.get(key) is not None:
                merged[key] = nmcli_data[key]
        return merged
    if iw_data is not None:
        return iw_data
    if nmcli_data is not None:
        return nmcli_data

    # Lightweight fallback reading /proc/net/wireless and iwgetid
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
        sig_pct = rssi_dbm_to_pct(rssi)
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
        if is_termux():
            termux_metrics, reason = _probe_termux_wifi()
            duration_ms = int((time.perf_counter() - t0) * 1000)
            if termux_metrics is not None:
                return _build_result_from_metrics(termux_metrics, duration_ms)
            if reason == "missing_termux_api":
                summary = (
                    "Install Termux:API app and 'pkg install termux-api' "
                    "(with Location permission) for Wi-Fi telemetry on Android."
                )
            elif reason == "disconnected":
                summary = "Wi-Fi is disconnected or using mobile data."
            else:
                summary = "Could not query termux-wifi-connectioninfo (check Termux:API & Location permission)."
            return CheckResult(
                id="wifi_link",
                name="Wi-Fi Link",
                status="skipped",
                summary=summary,
                duration_ms=duration_ms,
            )

        if IS_MACOS:
            mac_metrics = _probe_macos_wifi()
            duration_ms = int((time.perf_counter() - t0) * 1000)
            if mac_metrics is not None:
                return _build_result_from_metrics(mac_metrics, duration_ms)
            return CheckResult(
                id="wifi_link",
                name="Wi-Fi Link",
                status="skipped",
                summary="No active Wi-Fi connection reported by system_profiler.",
                duration_ms=duration_ms,
            )

        if IS_LINUX:
            linux_metrics = _probe_linux_wifi()
            duration_ms = int((time.perf_counter() - t0) * 1000)
            if linux_metrics is not None:
                return _build_result_from_metrics(linux_metrics, duration_ms)
            return CheckResult(
                id="wifi_link",
                name="Wi-Fi Link",
                status="skipped",
                summary="No active Wi-Fi interface detected (Ethernet or missing iw/nmcli).",
                duration_ms=duration_ms,
            )

        return CheckResult(
            id="wifi_link",
            name="Wi-Fi Link",
            status="skipped",
            summary="Wi-Fi telemetry is not supported on this platform.",
            duration_ms=int((time.perf_counter() - t0) * 1000),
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
