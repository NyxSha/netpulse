"""Shared OS, encoding, radio frequency, and subprocess helpers for NetPulse checks."""

from __future__ import annotations

import locale
import os
import platform
import socket
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path

__all__ = [
    "CREATE_NO_WINDOW",
    "ENCODINGS",
    "IS_ANDROID",
    "IS_LINUX",
    "IS_MACOS",
    "IS_TERMUX",
    "IS_WINDOWS",
    "USER_AGENT",
    "decode_bytes",
    "detect_os_label",
    "freq_mhz_to_band_channel",
    "is_termux",
    "rssi_dbm_to_pct",
    "run_command",
    "tcp_connect_rtt_ms",
]

USER_AGENT = "NetPulse/0.2.0"
IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ENCODINGS: tuple[str, ...] = tuple(
    dict.fromkeys(
        (
            "utf-8",
            locale.getpreferredencoding(False) or "utf-8",
            "cp1254",  # Turkish Windows ANSI
            "cp857",  # Turkish Windows OEM/console
            "gb18030",  # Simplified Chinese Windows
            "cp437",
        )
    )
)


def is_termux(env: Mapping[str, str] | None = None) -> bool:
    """Return True when running inside Android Termux."""
    e = os.environ if env is None else env
    if "TERMUX_VERSION" in e:
        return True
    prefix = str(e.get("PREFIX", ""))
    if prefix.startswith("/data/data/com.termux"):
        return True
    home = str(e.get("HOME", ""))
    return "/com.termux/" in home


IS_TERMUX = is_termux()
IS_ANDROID = IS_TERMUX or "ANDROID_ROOT" in os.environ or "ANDROID_DATA" in os.environ


def decode_bytes(raw: bytes | str | None) -> str:
    """Decode subprocess bytes trying UTF-8, system locale, Turkish, and Chinese codepages."""
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    for enc in ENCODINGS:
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def run_command(cmd: list[str], timeout: float = 15.0) -> tuple[int, str, str]:
    """Run a command without spawning a console window on Windows and return (rc, stdout, stderr)."""
    proc = subprocess.run(
        cmd,
        capture_output=True,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )
    return proc.returncode, decode_bytes(proc.stdout), decode_bytes(proc.stderr)


def detect_os_label() -> str:
    """Return a concise human-readable OS label across Windows, macOS, Linux, and Termux."""
    if is_termux():
        ver = ""
        try:
            rc, out, _ = run_command(["getprop", "ro.build.version.release"], timeout=1.5)
            if rc == 0:
                ver = out.strip()
        except (OSError, subprocess.SubprocessError):
            pass
        tv = os.environ.get("TERMUX_VERSION", "").strip()
        if ver and tv:
            return f"Android {ver} (Termux {tv})"
        if ver:
            return f"Android {ver} (Termux)"
        if tv:
            return f"Android (Termux {tv})"
        return "Android (Termux)"

    if IS_MACOS:
        mac_ver = platform.mac_ver()[0] or platform.release()
        arch = platform.machine()
        return f"macOS {mac_ver} ({arch})" if arch else f"macOS {mac_ver}"

    if IS_WINDOWS:
        return f"{platform.system()} {platform.release()} ({platform.version()})"

    os_release = Path("/etc/os-release")
    if os_release.is_file():
        try:
            for line in os_release.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("PRETTY_NAME="):
                    pretty = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if pretty:
                        return f"{pretty} ({platform.release()})"
        except OSError:
            pass
    return f"{platform.system()} {platform.release()}"


def freq_mhz_to_band_channel(freq_mhz: int | float | None) -> tuple[str | None, int | None]:
    """Convert Wi-Fi center frequency in MHz into (band_label, channel_number)."""
    if freq_mhz is None:
        return None, None
    try:
        f = float(freq_mhz)
    except (TypeError, ValueError):
        return None, None
    if 2412 <= f <= 2472:
        return "2.4 GHz", int(round((f - 2407) / 5))
    if abs(f - 2484) < 1.0:
        return "2.4 GHz", 14
    if 5160 <= f <= 5885:
        return "5 GHz", int(round((f - 5000) / 5))
    if 5955 <= f <= 7115:
        return "6 GHz", int(round((f - 5950) / 5))
    return None, None


def rssi_dbm_to_pct(rssi_dbm: int | float | None) -> int | None:
    """Convert signal strength in dBm into a clamped 0-100 percentage."""
    if rssi_dbm is None:
        return None
    try:
        val = float(rssi_dbm)
    except (TypeError, ValueError):
        return None
    return max(0, min(100, int(round(2.0 * (val + 100.0)))))


def tcp_connect_rtt_ms(host: str, port: int = 443, timeout: float = 1.5) -> float | None:
    """Measure TCP handshake RTT in ms (supports IPv4, IPv6, and hostnames)."""
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return round((time.perf_counter() - t0) * 1000.0, 2)
    except OSError:
        return None
