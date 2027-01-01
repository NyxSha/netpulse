"""Nearby Wi-Fi channel overlap scan via `netsh wlan show networks mode=bssid`."""

from __future__ import annotations

import re
import subprocess
import time
from collections import Counter
from typing import Any

from netpulse.checks._system import IS_WINDOWS, run_command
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


def run_channel_scan(
    current_channel: int | None = None,
    current_ssid: str | None = None,
    current_band: str | None = None,
) -> CheckResult:
    """Scan nearby Wi-Fi networks and compute channel overlap and recommendations."""
    t0 = time.perf_counter()
    if not IS_WINDOWS:
        return CheckResult(
            id="channel_scan",
            name="Channel Overlap",
            status="skipped",
            summary="Nearby Wi-Fi spectrum scan requires Windows netsh wlan.",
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
