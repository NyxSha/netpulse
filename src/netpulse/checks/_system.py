"""Shared OS, encoding, and subprocess helpers for NetPulse checks."""

from __future__ import annotations

import locale
import subprocess
import sys

__all__ = [
    "CREATE_NO_WINDOW",
    "ENCODINGS",
    "IS_WINDOWS",
    "USER_AGENT",
    "decode_bytes",
    "run_command",
]

USER_AGENT = "NetPulse/0.2.0"
IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ENCODINGS: tuple[str, ...] = tuple(
    dict.fromkeys(
        (
            "utf-8",
            locale.getpreferredencoding(False) or "utf-8",
            "cp1254",  # Turkish Windows ANSI
            "cp857",   # Turkish Windows OEM/console
            "gb18030", # Simplified Chinese Windows
            "cp437",
        )
    )
)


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
