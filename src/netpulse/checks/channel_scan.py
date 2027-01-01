"""Nearby Wi-Fi channel overlap scan for Windows, Linux, macOS, and Android Termux."""

from __future__ import annotations

import json
import re
import subprocess
import time
from collections import Counter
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

_SSID_HEADER_RE = re.compile(r"^\s*SSID\s+\d+\s*:\s*(.*)$", re.IGNORECASE)
_BSSID_HEADER_RE = re.compile(r"^\s*BSSID\s+\d+\s*:\s*(.+)$", re.IGNORECASE)

_BSSID_FIELD_MAP: dict[str, str] = {
    # English
    "signal": "signal_pct",
    "radio type": "radio_type",
    "band": "band",
    "channel": "channel",
    # Simplified Chinese
    "信号": "signal_pct",
    "无线电类型": "radio_type",
    "波段": "band",
    "频段": "band",
    "频道": "channel",
    "信道": "channel",
    # Turkish
    "sinyal": "signal_pct",
    "radyo türü": "radio_type",
    "bant": "band",
    "kanal": "channel",
}

_CANDIDATES_24GHZ = (1, 6, 11)
_CANDIDATES_5GHZ = (36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 149, 153, 157, 161)
_CANDIDATES_5GHZ_NON_DFS = (36, 40, 44, 48, 149, 153, 157, 161)
_CANDIDATES_6GHZ = (5, 21, 37, 53, 69, 85, 101, 117, 133, 149, 165, 181, 197, 213)

_NO_INTERFACE_MARKERS = (
    "no wireless interface",
    "wireless autoconfig service",
    "系统上没有无线接口",
    "sistemde kablosuz arabirim yok",
)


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


def _estimate_ap_width_mhz(band: str | None, radio_type: str | None) -> int:
    rt = (radio_type or "").lower()
    if band == "2.4 GHz":
        return 20
    if band == "6 GHz":
        return 160 if "802.11be" in rt else 80
    if "802.11ax" in rt or "802.11ac" in rt or "802.11be" in rt:
        return 80
    if "802.11n" in rt:
        return 40
    return 20


def _parse_int(value: str) -> int | None:
    match = re.search(r"(\d+)", value)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def parse_channel_scan(output: str) -> list[dict[str, Any]]:
    """Parse `netsh wlan show networks mode=bssid` into normalized AP/BSSID dicts."""
    networks: list[dict[str, Any]] = []
    current_ssid = ""
    current_entry: dict[str, Any] | None = None
    current_raw_band: str | None = None

    def _flush() -> None:
        nonlocal current_entry, current_raw_band
        if current_entry is not None:
            band = _infer_band(current_raw_band, current_entry["channel"])
            current_entry["band"] = band
            sig = current_entry["signal_pct"]
            current_entry["est_rssi_dbm"] = round(sig / 2 - 100) if sig is not None else -85
            current_entry["width_mhz"] = _estimate_ap_width_mhz(band, current_entry["radio_type"])
            networks.append(current_entry)
            current_entry = None
            current_raw_band = None

    for line in output.splitlines():
        ssid_match = _SSID_HEADER_RE.match(line)
        if ssid_match:
            _flush()
            current_ssid = ssid_match.group(1).strip()
            continue

        bssid_match = _BSSID_HEADER_RE.match(line)
        if bssid_match:
            _flush()
            current_entry = {
                "ssid": current_ssid,
                "bssid": bssid_match.group(1).strip(),
                "signal_pct": None,
                "channel": None,
                "radio_type": None,
                "band": None,
            }
            continue

        if current_entry is None or ":" not in line:
            continue

        key_part, val_part = line.split(":", 1)
        key = re.sub(r"\s+", " ", key_part.strip()).lower()
        value = val_part.strip()

        field = _BSSID_FIELD_MAP.get(key)
        if not field:
            continue

        if field == "signal_pct":
            sig = _parse_int(value)
            if sig is not None:
                current_entry["signal_pct"] = max(0, min(100, sig))
        elif field == "channel":
            current_entry["channel"] = _parse_int(value)
        elif field == "radio_type":
            current_entry["radio_type"] = value or None
        elif field == "band":
            current_raw_band = value or None

    _flush()
    return networks


def _pick_recommended_channel(
    other_networks: list[dict[str, Any]],
    current_channel: int | None,
    current_band: str | None = None,
) -> int | None:
    if current_band == "6 GHz" or (current_channel is not None and current_channel > 177):
        scores_6: dict[int, float] = {}
        for cand in _CANDIDATES_6GHZ:
            score = 0.0
            for net in other_networks:
                ch = net.get("channel")
                if net.get("band") == "6 GHz" and isinstance(ch, int) and abs(ch - cand) <= 8:
                    weight = (net.get("signal_pct") or 50) / 100.0
                    score += weight
            scores_6[cand] = score
        return min(
            _CANDIDATES_6GHZ,
            key=lambda ch: (round(scores_6[ch], 4), 0 if ch == current_channel else 1, ch),
        )

    if current_band == "5 GHz" or (current_channel is not None and 32 <= current_channel <= 177):
        # Prefer non-DFS channels first when tied or clean; allow DFS if non-DFS is crowded.
        candidates = _CANDIDATES_5GHZ_NON_DFS
        scores: dict[int, float] = {}
        for cand in _CANDIDATES_5GHZ:
            score = 0.0
            for net in other_networks:
                ch = net.get("channel")
                if net.get("band") == "5 GHz" and ch == cand:
                    weight = (net.get("signal_pct") or 50) / 100.0
                    score += weight
            scores[cand] = score
        best_non_dfs = min(
            candidates,
            key=lambda ch: (round(scores[ch], 4), 0 if ch == current_channel else 1, ch),
        )
        if scores[best_non_dfs] <= 0.5:
            return best_non_dfs
        return min(
            _CANDIDATES_5GHZ,
            key=lambda ch: (
                round(scores[ch], 4),
                0 if ch in _CANDIDATES_5GHZ_NON_DFS else 1,
                0 if ch == current_channel else 1,
                ch,
            ),
        )

    has_24 = any(
        net.get("band") == "2.4 GHz" or (isinstance(net.get("channel"), int) and 1 <= net["channel"] <= 14)
        for net in other_networks
    )
    if (current_channel is None or not (1 <= current_channel <= 14)) and not has_24:
        return None

    scores_24: dict[int, float] = {}
    for cand in _CANDIDATES_24GHZ:
        score = 0.0
        for net in other_networks:
            ch = net.get("channel")
            if not isinstance(ch, int) or not (1 <= ch <= 14) or net.get("band") == "6 GHz":
                continue
            dist = abs(ch - cand)
            if dist < 5:
                weight = (net.get("signal_pct") or 50) / 100.0
                overlap = 1.0 - dist / 5.0
                score += weight * overlap
        scores_24[cand] = score

    return min(
        _CANDIDATES_24GHZ,
        key=lambda ch: (round(scores_24[ch], 4), 0 if ch == current_channel else 1, ch),
    )


_ANDROID_CHANNEL_WIDTH_MAP: dict[int, int] = {
    0: 20,
    1: 40,
    2: 80,
    3: 160,
    4: 160,
}


def _split_nmcli_terse(line: str) -> list[str]:
    return [part.replace(r"\:", ":").replace(r"\\", "\\") for part in re.split(r"(?<!\\):", line)]


def _parse_macos_channel_spec(raw: Any) -> tuple[int | None, str | None, int | None]:
    if raw is None:
        return None, None, None
    text = str(raw).strip()
    ch = _parse_int(text)
    low = text.lower()
    if "6ghz" in low or "6 ghz" in low:
        band: str | None = "6 GHz"
    elif "5ghz" in low or "5 ghz" in low:
        band = "5 GHz"
    elif "2.4ghz" in low or "2.4 ghz" in low:
        band = "2.4 GHz"
    else:
        band = _infer_band(None, ch)
    wm = re.search(r"(\d{2,3})\s*mhz", low)
    width = int(wm.group(1)) if wm else None
    return ch, band, width


def parse_termux_wifi_scan(raw_json: str) -> list[dict[str, Any]]:
    """Parse `termux-wifi-scaninfo` JSON array into normalized AP/BSSID dicts."""
    try:
        items = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(items, list):
        return []

    networks: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        freq = item.get("frequency_mhz")
        band, channel = freq_mhz_to_band_channel(freq)
        if channel is None:
            continue
        rssi_raw = item.get("rssi")
        try:
            rssi = int(round(float(rssi_raw))) if rssi_raw is not None else -85
        except (TypeError, ValueError):
            rssi = -85
        sig_pct = rssi_dbm_to_pct(rssi)

        raw_width = item.get("channel_width_mhz")
        if isinstance(raw_width, int) and raw_width in (20, 40, 80, 160, 320):
            width = raw_width
        elif isinstance(raw_width, int) and raw_width in _ANDROID_CHANNEL_WIDTH_MAP:
            width = _ANDROID_CHANNEL_WIDTH_MAP[raw_width]
        else:
            raw_cw = item.get("channel_bandwidth_mhz") or item.get("channelWidth")
            if isinstance(raw_cw, int) and raw_cw in _ANDROID_CHANNEL_WIDTH_MAP:
                width = _ANDROID_CHANNEL_WIDTH_MAP[raw_cw]
            else:
                width = 20 if band == "2.4 GHz" else 80

        ssid_raw = str(item.get("ssid") or "").strip()
        ssid = "" if ssid_raw.lower() == "<unknown ssid>" else ssid_raw
        bssid = str(item.get("bssid") or "").strip() or None
        networks.append(
            {
                "ssid": ssid,
                "bssid": bssid,
                "signal_pct": sig_pct,
                "est_rssi_dbm": rssi,
                "channel": channel,
                "radio_type": None,
                "band": band,
                "width_mhz": width,
            }
        )
    return networks


def parse_macos_channel_scan(raw_json: str) -> list[dict[str, Any]]:
    """Parse `system_profiler SPAirPortDataType -json` nearby & current networks."""
    try:
        root = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(root, dict):
        return []

    sections = root.get("SPAirPortDataType")
    if not isinstance(sections, list):
        return []

    networks: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int, str | None]] = set()

    def _add_entry(entry: dict[str, Any]) -> None:
        channel, band, width = _parse_macos_channel_spec(entry.get("spairport_network_channel"))
        if channel is None:
            return
        name_raw = str(entry.get("_name") or "").strip()
        ssid = "" if name_raw.lower() == "<redacted>" else name_raw
        radio_type = str(entry.get("spairport_network_phymode") or "").strip() or None
        rssi: int | None = None
        sig_noise = entry.get("spairport_signal_noise")
        if sig_noise is not None:
            rm = re.search(r"(-?\d+)\s*dBm", str(sig_noise), re.IGNORECASE)
            if rm:
                rssi = int(rm.group(1))
        sig_pct = rssi_dbm_to_pct(rssi) if rssi is not None else 50
        est_rssi = rssi if rssi is not None else -75
        bssid = str(entry.get("spairport_network_bssid")).strip() if entry.get("spairport_network_bssid") else None
        key = (ssid, channel, bssid)
        if key in seen_keys:
            return
        seen_keys.add(key)
        networks.append(
            {
                "ssid": ssid,
                "bssid": bssid,
                "signal_pct": sig_pct,
                "est_rssi_dbm": est_rssi,
                "channel": channel,
                "radio_type": radio_type,
                "band": band,
                "width_mhz": width if width is not None else _estimate_ap_width_mhz(band, radio_type),
            }
        )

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
            if isinstance(cur, dict):
                _add_entry(cur)
            others = iface.get("spairport_airport_other_local_wireless_networks")
            if isinstance(others, list):
                for other in others:
                    if isinstance(other, dict):
                        _add_entry(other)
    return networks


def parse_nmcli_channel_scan(output: str) -> list[dict[str, Any]]:
    """Parse `nmcli -t -f IN-USE,BSSID,SSID,CHAN,FREQ,RATE,SIGNAL,SECURITY dev wifi list`."""
    networks: list[dict[str, Any]] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        cols = _split_nmcli_terse(line)
        if len(cols) < 7:
            continue
        bssid = cols[1].strip().lower() or None
        ssid = cols[2].strip()
        channel = _parse_int(cols[3])
        freq_mhz = _parse_int(cols[4])
        band, freq_ch = freq_mhz_to_band_channel(freq_mhz)
        if channel is None:
            channel = freq_ch
        if channel is None:
            continue
        if band is None:
            band = _infer_band(None, channel)
        rate = _parse_int(cols[5])
        sig = _parse_int(cols[6])
        sig_pct = max(0, min(100, sig)) if sig is not None else None
        est_rssi = round(sig_pct / 2 - 100) if sig_pct is not None else -85
        radio_type: str | None = None
        if rate is not None:
            if rate >= 1100:
                radio_type = "802.11ax"
            elif band != "2.4 GHz" and rate >= 400:
                radio_type = "802.11ac"
            elif rate >= 130:
                radio_type = "802.11n"
        networks.append(
            {
                "ssid": ssid,
                "bssid": bssid,
                "signal_pct": sig_pct,
                "est_rssi_dbm": est_rssi,
                "channel": channel,
                "radio_type": radio_type,
                "band": band,
                "width_mhz": _estimate_ap_width_mhz(band, radio_type),
            }
        )
    return networks


def _parse_iw_scan_output(output: str) -> list[dict[str, Any]]:
    networks: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None

    def _flush() -> None:
        nonlocal cur
        if cur is not None and cur.get("channel") is not None:
            if cur.get("band") is None:
                cur["band"] = _infer_band(None, cur["channel"])
            if cur.get("width_mhz") is None:
                cur["width_mhz"] = _estimate_ap_width_mhz(cur["band"], cur.get("radio_type"))
            networks.append(cur)
        cur = None

    for line in output.splitlines():
        bm = re.match(r"^BSS\s+([0-9a-fA-F:]{17})", line)
        if bm:
            _flush()
            cur = {
                "ssid": "",
                "bssid": bm.group(1).lower(),
                "signal_pct": None,
                "est_rssi_dbm": -85,
                "channel": None,
                "radio_type": None,
                "band": None,
                "width_mhz": None,
            }
            continue
        if cur is None:
            continue
        fm = re.match(r"^\s*freq:\s*([\d.]+)", line)
        if fm:
            band, ch = freq_mhz_to_band_channel(float(fm.group(1)))
            if ch is not None:
                cur["channel"] = ch
            if band is not None:
                cur["band"] = band
            continue
        sm = re.match(r"^\s*signal:\s*(-?\d+(?:\.\d+)?)\s*dBm", line)
        if sm:
            rssi = int(round(float(sm.group(1))))
            cur["est_rssi_dbm"] = rssi
            cur["signal_pct"] = rssi_dbm_to_pct(rssi)
            continue
        ssid_m = re.match(r"^\s*SSID:\s*(.*)$", line)
        if ssid_m:
            cur["ssid"] = ssid_m.group(1).strip()
            continue
        cm = re.match(r"^\s*DS Parameter set:\s*channel\s+(\d+)", line)
        if cm and cur["channel"] is None:
            cur["channel"] = int(cm.group(1))
            continue
        wm = re.match(r"^\s*\*\s*channel width:\s*(\d+)", line)
        if wm:
            code = int(wm.group(1))
            if code in (0, 1, 2):
                cur["width_mhz"] = {0: 40, 1: 80, 2: 160}[code]

    _flush()
    return networks


def _evaluate_scanned_networks(
    networks: list[dict[str, Any]],
    current_channel: int | None,
    current_ssid: str | None,
    current_band: str | None,
    duration_ms: int,
) -> CheckResult:
    norm_ssid = current_ssid.strip().lower() if current_ssid else None
    if current_channel is None and norm_ssid:
        matching = [
            n
            for n in networks
            if (n.get("ssid") or "").strip().lower() == norm_ssid and n.get("channel") is not None
        ]
        if matching:
            strongest = max(matching, key=lambda n: n.get("signal_pct") or 0)
            current_channel = strongest["channel"]
            if current_band is None:
                current_band = strongest.get("band")

    ch_counter: Counter[int] = Counter()
    band_counter: Counter[str] = Counter()
    for net in networks:
        if isinstance(net.get("channel"), int):
            ch_counter[net["channel"]] += 1
        if net.get("band"):
            band_counter[str(net["band"])] += 1

    channel_counts = {str(ch): ch_counter[ch] for ch in sorted(ch_counter)}
    band_counts = {
        "2.4 GHz": band_counter.get("2.4 GHz", 0),
        "5 GHz": band_counter.get("5 GHz", 0),
        "6 GHz": band_counter.get("6 GHz", 0),
    }

    other_networks = [
        net
        for net in networks
        if not (norm_ssid and (net.get("ssid") or "").strip().lower() == norm_ssid)
    ]

    co_channel_count = 0
    adjacent_count = 0
    if current_channel is not None:
        for net in other_networks:
            ch = net.get("channel")
            if not isinstance(ch, int):
                continue
            if current_band and net.get("band") and net.get("band") != current_band:
                continue
            if ch == current_channel:
                co_channel_count += 1
            elif (
                (current_band in (None, "2.4 GHz"))
                and 1 <= current_channel <= 14
                and 1 <= ch <= 14
                and abs(ch - current_channel) <= 3
            ):
                adjacent_count += 1

    recommended_channel = _pick_recommended_channel(other_networks, current_channel, current_band)

    metrics: dict[str, Any] = {
        "networks": networks,
        "channel_counts": channel_counts,
        "band_counts": band_counts,
        "current_channel": current_channel,
        "current_band": current_band,
        "current_ssid": current_ssid,
        "co_channel_count": co_channel_count,
        "adjacent_count": adjacent_count,
        "recommended_channel": recommended_channel,
    }

    if not networks:
        return CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="skipped",
            summary="No nearby Wi-Fi networks reported by adapter (location permission may be required).",
            metrics=metrics,
            duration_ms=duration_ms,
        )

    status = "warn" if (co_channel_count >= 1 or adjacent_count >= 2) else "ok"
    details: list[str] = []
    if current_channel is not None:
        band_txt = f" ({current_band})" if current_band else ""
        details.append(
            f"Current channel {current_channel}{band_txt}: {co_channel_count} co-channel, {adjacent_count} adjacent."
        )
    if recommended_channel is not None and recommended_channel != current_channel:
        details.append(f"Suggested cleaner channel: {recommended_channel}.")

    summary_parts = [f"{len(networks)} AP(s) across {len(channel_counts)} channel(s)"]
    if current_channel is not None:
        summary_parts.append(f"ch {current_channel}: {co_channel_count} co / {adjacent_count} adj")
    if recommended_channel is not None and recommended_channel != current_channel:
        summary_parts.append(f"best ch {recommended_channel}")

    return CheckResult(
        id="channel_scan",
        name="Channel Overlap",
        status=status,
        summary="; ".join(summary_parts),
        metrics=metrics,
        details=details,
        duration_ms=duration_ms,
    )


def _scan_linux_networks() -> tuple[list[dict[str, Any]] | None, str | None]:
    try:
        rc, out, _ = run_command(
            [
                "nmcli",
                "-t",
                "-f",
                "IN-USE,BSSID,SSID,CHAN,FREQ,RATE,SIGNAL,SECURITY",
                "dev",
                "wifi",
                "list",
                "--rescan",
                "auto",
            ],
            timeout=15.0,
        )
        if rc == 0 and out.strip():
            return parse_nmcli_channel_scan(out), None
    except FileNotFoundError:
        pass
    except (OSError, subprocess.SubprocessError):
        pass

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

    for iface in ifaces:
        for cmd in (["iw", "dev", iface, "scan", "dump"], ["iw", "dev", iface, "scan"]):
            try:
                rc, out, _ = run_command(cmd, timeout=12.0)
                if rc == 0 and out.strip():
                    nets = _parse_iw_scan_output(out)
                    if nets:
                        return nets, None
            except (OSError, subprocess.SubprocessError):
                continue

    return None, "Install NetworkManager (nmcli) to scan nearby Wi-Fi channels on Linux."


def run_channel_scan(
    current_channel: int | None = None,
    current_ssid: str | None = None,
    current_band: str | None = None,
) -> CheckResult:
    """Scan nearby Wi-Fi networks and compute channel overlap and recommendations."""
    t0 = time.perf_counter()
    if not IS_WINDOWS:
        if is_termux():
            try:
                rc, out, _ = run_command(["termux-wifi-scaninfo"], timeout=12.0)
            except FileNotFoundError:
                return CheckResult(
                    id="channel_scan",
                    name="Channel Overlap",
                    status="skipped",
                    summary="Install Termux:API app and 'pkg install termux-api' (with Location permission) to scan Wi-Fi channels.",
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
            except (OSError, subprocess.SubprocessError) as exc:
                return CheckResult(
                    id="channel_scan",
                    name="Channel Overlap",
                    status="skipped",
                    summary=f"Could not run termux-wifi-scaninfo: {exc}",
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
            duration_ms = int((time.perf_counter() - t0) * 1000)
            networks = parse_termux_wifi_scan(out) if rc == 0 else []
            return _evaluate_scanned_networks(
                networks, current_channel, current_ssid, current_band, duration_ms
            )

        if IS_MACOS:
            try:
                rc, out, _ = run_command(["system_profiler", "SPAirPortDataType", "-json"], timeout=18.0)
            except (OSError, subprocess.SubprocessError) as exc:
                return CheckResult(
                    id="channel_scan",
                    name="Channel Overlap",
                    status="skipped",
                    summary=f"Could not scan macOS Wi-Fi channels: {exc}",
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
            duration_ms = int((time.perf_counter() - t0) * 1000)
            networks = parse_macos_channel_scan(out) if rc == 0 else []
            return _evaluate_scanned_networks(
                networks, current_channel, current_ssid, current_band, duration_ms
            )

        if IS_LINUX:
            networks_opt, skip_msg = _scan_linux_networks()
            duration_ms = int((time.perf_counter() - t0) * 1000)
            if networks_opt is None:
                return CheckResult(
                    id="channel_scan",
                    name="Channel Overlap",
                    status="skipped",
                    summary=skip_msg or "Wi-Fi channel scan unavailable on this Linux host.",
                    duration_ms=duration_ms,
                )
            return _evaluate_scanned_networks(
                networks_opt, current_channel, current_ssid, current_band, duration_ms
            )

        return CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="skipped",
            summary="Nearby Wi-Fi spectrum scan is not supported on this platform.",
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    try:
        rc, out, err = run_command(["netsh", "wlan", "show", "networks", "mode=bssid"], timeout=15.0)
        output = out if out.strip() else err
    except FileNotFoundError:
        return CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="skipped",
            summary="netsh utility is not available on this system.",
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
    except subprocess.TimeoutExpired:
        return CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="error",
            summary="Timed out scanning nearby Wi-Fi networks.",
            error="netsh wlan show networks timed out",
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
    except OSError as exc:
        return CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="error",
            summary=f"Failed to scan Wi-Fi networks: {exc}",
            error=str(exc),
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    duration_ms = int((time.perf_counter() - t0) * 1000)
    low_out = output.lower()
    if any(marker in low_out for marker in _NO_INTERFACE_MARKERS) or (rc != 0 and not output.strip()):
        return CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="skipped",
            summary="No Wi-Fi adapter available to scan channels.",
            duration_ms=duration_ms,
        )

    networks = parse_channel_scan(output)
    return _evaluate_scanned_networks(
        networks, current_channel, current_ssid, current_band, duration_ms
    )
