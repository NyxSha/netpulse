"""Background traffic and top active connection check (Windows + Linux fallback)."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

from netpulse.checks._system import IS_WINDOWS, run_command
from netpulse.models import CheckResult


def _run_powershell(script: str, timeout: float = 25.0) -> tuple[str, str]:
    try:
        _, out, err = run_command(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return "", str(exc)
    return out.strip(), err.strip()


def _collect_linux_bandwidth(wait_secs: float) -> dict[str, Any] | None:
    net_dev = Path("/proc/net/dev")
    if not net_dev.is_file():
        return None

    def _read_counters() -> dict[str, tuple[int, int]]:
        counters: dict[str, tuple[int, int]] = {}
        try:
            lines = net_dev.read_text(encoding="utf-8", errors="ignore").splitlines()[2:]
        except OSError:
            return counters
        for line in lines:
            if ":" not in line:
                continue
            name, rest = line.split(":", 1)
            name = name.strip()
            if name == "lo":
                continue
            parts = rest.split()
            if len(parts) >= 9:
                try:
                    counters[name] = (int(parts[0]), int(parts[8]))
                except ValueError:
                    continue
        return counters

    c1 = _read_counters()
    if not c1:
        return None
    t1 = time.perf_counter()
    time.sleep(wait_secs)
    c2 = _read_counters()
    elapsed_ms = int(round((time.perf_counter() - t1) * 1000))

    best_iface: str | None = None
    best_delta = -1
    for iface, (rx1, tx1) in c1.items():
        if iface not in c2:
            continue
        rx2, tx2 = c2[iface]
        delta = max(0, rx2 - rx1) + max(0, tx2 - tx1)
        if delta > best_delta:
            best_delta = delta
            best_iface = iface
    if best_iface is None:
        best_iface = next(iter(c1))
    rx1, tx1 = c1[best_iface]
    rx2, tx2 = c2.get(best_iface, (rx1, tx1))
    return {
        "interface": best_iface,
        "rx1": rx1,
        "tx1": tx1,
        "rx2": rx2,
        "tx2": tx2,
        "elapsed_ms": elapsed_ms,
        "top_processes": [],
    }


def _collect_bandwidth_and_procs(wait_secs: float, limit: int = 8) -> tuple[dict[str, Any] | None, str]:
    """Run adapter selection, two stats samples, and top TCP/UDP processes in one PowerShell call."""
    sleep_ms = max(200, int(round(wait_secs * 1000)))
    ps_script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$adapter = $null;"
        "$route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' | "
        "Sort-Object RouteMetric, InterfaceMetric | Select-Object -First 1;"
        "if ($route) { $adapter = Get-NetAdapter -InterfaceIndex $route.InterfaceIndex | "
        "Where-Object Status -eq 'Up' | Select-Object -First 1 };"
        "if (-not $adapter) { $adapter = Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and "
        "($_.Name -match 'Wi-?Fi|Wireless' -or $_.InterfaceDescription -match 'Wi-?Fi|Wireless') } | "
        "Select-Object -First 1 };"
        "if (-not $adapter) { $adapter = Get-NetAdapter | Where-Object Status -eq 'Up' | Select-Object -First 1 };"
        "$s1 = $null; $s2 = $null; $elapsedMs = 0;"
        "if ($adapter) { "
        "$s1 = Get-NetAdapterStatistics -Name $adapter.Name;"
        "$sw = [System.Diagnostics.Stopwatch]::StartNew();"
        f"Start-Sleep -Milliseconds {sleep_ms};"
        "$s2 = Get-NetAdapterStatistics -Name $adapter.Name;"
        "$sw.Stop();"
        "$elapsedMs = [int64]$sw.ElapsedMilliseconds;"
        "};"
        "$conns = Get-NetTCPConnection -State Established | "
        "Where-Object { $_.RemoteAddress -notlike '127.*' -and $_.RemoteAddress -ne '::1' "
        "-and $_.RemoteAddress -ne '0.0.0.0' -and $_.RemoteAddress -ne '::' };"
        "$groups = $conns | Group-Object OwningProcess | Sort-Object Count -Descending | "
        f"Select-Object -First {int(limit)};"
        "$udpMap = @{};"
        "Get-NetUDPEndpoint | Group-Object OwningProcess | ForEach-Object { $udpMap[[int]$_.Name] = [int]$_.Count };"
        "$items = foreach ($g in $groups) { "
        "$pidNum = [int]$g.Name;"
        "$proc = Get-Process -Id $pidNum -ErrorAction SilentlyContinue;"
        "$pname = if ($proc) { $proc.ProcessName } else { \"PID $pidNum\" };"
        "$ucnt = if ($udpMap.ContainsKey($pidNum)) { $udpMap[$pidNum] } else { 0 };"
        "[PSCustomObject]@{ name=$pname; connections=[int]$g.Count; udp_endpoints=$ucnt } "
        "};"
        "$out = [PSCustomObject]@{ "
        "interface = if ($adapter) { [string]$adapter.Name } else { $null }; "
        "rx1 = if ($s1) { [int64]$s1.ReceivedBytes } else { $null }; "
        "tx1 = if ($s1) { [int64]$s1.SentBytes } else { $null }; "
        "rx2 = if ($s2) { [int64]$s2.ReceivedBytes } else { $null }; "
        "tx2 = if ($s2) { [int64]$s2.SentBytes } else { $null }; "
        "elapsed_ms = $elapsedMs; "
        "top_processes = @($items) "
        "};"
        "$out | ConvertTo-Json -Depth 4 -Compress"
    )
    out, err = _run_powershell(ps_script, timeout=max(25.0, wait_secs + 20.0))
    if not out:
        return None, err
    try:
        data = json.loads(out)
    except json.JSONDecodeError as exc:
        return None, f"JSON parse error: {exc}"
    if not isinstance(data, dict):
        return None, "Unexpected PowerShell output shape."
    return data, err


def _parse_top_processes(raw: Any, limit: int = 8) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    result: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "unknown"))
        try:
            count = int(item.get("connections", 0))
        except (TypeError, ValueError):
            count = 0
        try:
            udp_cnt = int(item.get("udp_endpoints", 0))
        except (TypeError, ValueError):
            udp_cnt = 0
        if count > 0:
            entry: dict[str, Any] = {"name": name, "connections": count}
            if udp_cnt > 0:
                entry["udp_endpoints"] = udp_cnt
            result.append(entry)
    return result[:limit]


def run_bandwidth(sample_seconds: float = 3.0) -> CheckResult:
    """Sample active adapter throughput and list top processes by established TCP/UDP sockets."""
    t_start = time.perf_counter()
    wait_secs = max(0.2, float(sample_seconds))

    if IS_WINDOWS:
        data, ps_err = _collect_bandwidth_and_procs(wait_secs=wait_secs, limit=8)
    else:
        data = _collect_linux_bandwidth(wait_secs=wait_secs)
        ps_err = "Linux /proc/net/dev unavailable." if data is None else ""

    duration_ms = int((time.perf_counter() - t_start) * 1000)

    if data is None:
        return CheckResult(
            id="bandwidth",
            name="Background Traffic",
            status="error",
            summary="Could not read active network adapter statistics.",
            metrics={
                "interface": None,
                "down_kbps": None,
                "up_kbps": None,
                "sample_seconds": round(wait_secs, 1),
                "top_processes": [],
            },
            duration_ms=duration_ms,
            error=ps_err or "Adapter statistics unavailable.",
        )

    interface_name = data.get("interface")
    top_processes = _parse_top_processes(data.get("top_processes"), limit=8)
    rx1, tx1, rx2, tx2 = data.get("rx1"), data.get("tx1"), data.get("rx2"), data.get("tx2")
    elapsed_ms = data.get("elapsed_ms") or 0

    if not interface_name or rx1 is None or tx1 is None or rx2 is None or tx2 is None:
        return CheckResult(
            id="bandwidth",
            name="Background Traffic",
            status="error",
            summary="Could not read active network adapter statistics.",
            metrics={
                "interface": interface_name,
                "down_kbps": None,
                "up_kbps": None,
                "sample_seconds": round(wait_secs, 1),
                "top_processes": top_processes,
            },
            duration_ms=duration_ms,
            error=ps_err or "Incomplete adapter counters.",
        )

    elapsed = max(float(elapsed_ms) / 1000.0, 0.001)
    down_bytes_delta = max(0, int(rx2) - int(rx1))
    up_bytes_delta = max(0, int(tx2) - int(tx1))
    down_kbps = round((down_bytes_delta * 8.0) / (elapsed * 1000.0), 1)
    up_kbps = round((up_bytes_delta * 8.0) / (elapsed * 1000.0), 1)
    total_kbps = down_kbps + up_kbps

    status = "warn" if total_kbps >= 500.0 else "ok"
    summary = f"{interface_name}: down {down_kbps:.1f} kbps / up {up_kbps:.1f} kbps"
    if status == "warn":
        summary += " (high background traffic)"

    details = [
        f"Interface: {interface_name}",
        f"Sample interval: {elapsed:.2f} s",
        f"Download rate: {down_kbps:.1f} kbps | Upload rate: {up_kbps:.1f} kbps",
    ]
    if top_processes:
        proc_str = ", ".join(f"{p['name']} ({p['connections']})" for p in top_processes[:5])
        details.append(f"Top TCP processes: {proc_str}")

    return CheckResult(
        id="bandwidth",
        name="Background Traffic",
        status=status,
        summary=summary,
        metrics={
            "interface": str(interface_name),
            "down_kbps": down_kbps,
            "up_kbps": up_kbps,
            "sample_seconds": round(wait_secs, 1),
            "top_processes": top_processes,
        },
        duration_ms=duration_ms,
        details=details,
    )
