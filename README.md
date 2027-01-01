# NetPulse

[![CI](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Platform Windows | Linux | macOS | Termux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS%20%7C%20Termux-0078d4)
![Dependencies None](https://img.shields.io/badge/dependencies-zero-10b981)
![License MIT](https://img.shields.io/badge/license-MIT-blue)

English | [Türkçe](README.tr.md) | [简体中文](README.zh-CN.md)

**Zero-dependency Wi-Fi and home network bottleneck diagnostics with a modern TUI CLI, local Web Dashboard, SQLite history, and live outage monitor.**

NetPulse pinpoints *where* your internet slows down — separating Wi-Fi radio/link limits, overlapping RF channels, local router latency spikes, bidirectional download/upload bufferbloat, CGNAT / Double-NAT, Path MTU fragmentation, ISP routing hops, DNS hijacking, multi-stream throughput caps, and background processes — using **only the Python standard library** and built-in OS tools.

![NetPulse v0.2.0 Web Dashboard](docs/screenshots/dashboard.png)

---

## Highlights in v0.2.0

- **100% Zero Runtime Dependencies** — Python 3.10+ stdlib + vanilla HTML/CSS/JS/SVG. No npm, no Electron, no external trackers or CDNs.
- **Cross-Platform (Windows · Linux · macOS · Termux)** — Full native adapters for Windows (`netsh` EN/TR/ZH), Linux (`iw`/`nmcli`/`resolvectl`/`ss`), macOS (`system_profiler`/`scutil`/`netstat`/`lsof`/`ping -D`), and unrooted Android Termux (`termux-api`, TCP-RTT fallback, `termux-open-url`).
- **Workbench Web Dashboard** — 3 views (**Diagnose**, **Live Monitor**, **History & Compare**), neutral Dark & Light themes, **EN / TR / 中文** switcher, 6-cell stat ledger, 4-row path ledger, horizontal sub-score bars, and one-click **Redact** privacy shield.
- **Bidirectional Bufferbloat + Culprit Segment + SQM Calculator** — Measures idle vs. **Download** and **Upload** loaded RTT against both your router and `1.1.1.1`, attributes blame (*Local Wi-Fi/Router* vs. *ISP Modem/WAN*), and calculates exact `90%` SQM shaping rates.
- **Collision-Free RF Channel Spectrum SVG** — Plots overlapping 2.4 / 5 / 6 GHz AP bell curves scaled by channel width and RSSI (dBm) with staggered peak labels and interactive tooltips.
- **Dual-Stack IPv6, NAT & Path MTU Probe (`net_env`)** — Detects IPv4/IPv6 reachability, CGNAT (`100.64.0.0/10`), Double NAT, and cross-platform DF Path MTU black holes.
- **DNS Integrity Checks** — Benchmarks UDP resolvers against **NXDOMAIN hijacking**, **DNSSEC validation**, and **Cloudflare DoH**.
- **SQLite History & Before/After Compare** — Persists runs in `~/.netpulse/history.db`, lets you pin a baseline, and displays exact metric deltas.
- **Live Outage Black-Box Monitor (`netpulse watch`)** — Continuous gateway + internet ping tracking with automatic micro-outage and lag-burst incident logs.
- **Multilingual Windows Parsing** — Parses **English**, **Turkish (TR)**, and **Simplified Chinese (zh-CN)** Windows CLI output (`cp1254`/`cp857`/`gb18030`/UTF-8).

---

## Diagnostic Checks (10 Modules)

| Check ID | Name | What It Measures |
| --- | --- | --- |
| `wifi_link` | **Wi-Fi Link** | Adapter, Wi-Fi generation (Wi-Fi 4–7), security, band (2.4/5/6 GHz), channel, est. width, signal %, RSSI, and Rx/Tx PHY rates. |
| `channel_scan` | **Channel Overlap** | Nearby BSSIDs, co/adjacent overlap, 2.4/5/6 GHz RF spectrum curves, and clean channel recommendation (incl. DFS & 6 GHz PSC). |
| `gateway_ping` | **Gateway Ping & Jitter** | Default gateway RTT (`min`/`avg`/`p50`/`p95`/`max`), jitter, stddev, loss, and spike count. |
| `internet_ping` | **Internet Ping** | Parallel latency, percentiles, jitter, and packet loss to `1.1.1.1` and `8.8.8.8`. |
| `bufferbloat` | **Bufferbloat** | 3-phase Idle / Download / Upload loaded RTT, culprit segment attribution, and SQM rate recommendations. |
| `traceroute` | **Traceroute** | Numeric hop-by-hop path with `private` / `cgnat` / `public` scope tags and largest latency jump. |
| `net_env` | **IPv6, NAT & Path MTU** | IPv4/IPv6 TCP RTT, Public/Standard/CGNAT/Double-NAT detection, and Don't-Fragment Path MTU discovery. |
| `dns_bench` | **DNS Benchmark** | Raw UDP A-record speed vs Cloudflare/Google/Quad9/AdGuard, NXDOMAIN hijack test, DNSSEC AD check, and DoH RTT. |
| `speed_test` | **Speed Test** | Multi-stream HTTP download/upload throughput curve, sustained/`p90`/peak Mbps, TTFB, and Cloudflare edge PoP. |
| `bandwidth` | **Background Traffic** | Active adapter kbps sample and top processes by established TCP/UDP sockets. |

---

## Installation

Requires **Python 3.10+** — zero pip dependencies on every platform.

### Windows / Linux / macOS

```bash
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
python -m pip install -e .
```

- **Windows 10/11:** Works out of the box (`netsh`, PowerShell, `tracert`).
- **Linux:** Optional packages for full parity: `network-manager` (`nmcli`), `iw`, `iproute2` (`ss`), `traceroute`.
- **macOS 13–15+:** Works out of the box using built-in `system_profiler`, `scutil`, `netstat`, `lsof`, `ping -D`, and `traceroute`.

### Android Termux (Unrooted)

Install the **Termux:API** companion app (F-Droid / Play Store) and grant Location permission for Wi-Fi & channel scanning:

```bash
pkg install python git traceroute termux-api
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
pip install -e .
```

---

## CLI Usage

```bash
# Run full 10-check audit in parallel stages (auto-saved to ~/.netpulse/history.db)
netpulse run

# Curated run profiles: full | quick | gaming | wifi | isp
netpulse run --profile gaming
netpulse run --profile isp --isp-ticket ticket.txt

# Redact SSID, BSSID, hostname, and private/public IPs in output & exports
netpulse run --quick --redact --html report.html

# Compare a new run against your pinned baseline
netpulse history
netpulse history --pin <RUN_ID>
netpulse run --compare

# Continuous live latency & outage monitor
netpulse watch --target 1.1.1.1 --interval 1

# Launch local Web Dashboard (http://127.0.0.1:8765)
netpulse ui
```

Shortcuts: `netpulse wifi`, `scan`, `ping`, `bloat`, `trace`, `env`, `dns`, `speed`, `bandwidth`. All support `--quick`, `--json`, `--md`, `--html`, `--isp-ticket`, `--redact`, `--no-save`, `--compare`, `--no-color`, and `--ascii`.

---

## Web Dashboard

```bash
netpulse ui --host 127.0.0.1 --port 8765
```

- **Diagnose:** Neutral workbench header with segmented profiles, collapsible module selector, Cancel button mid-run, **6-cell stat ledger** (`Download`, `Upload`, `Idle Ping`, `Bufferbloat`, `Wi-Fi Link`, `Stack / MTU`), **4-row End-to-End Network Path** table, **Workload Readiness** grades, horizontal **sub-score bars**, collision-free RF spectrum SVG, bidirectional bufferbloat + SQM calculator, and one-click **Copy ISP** / **ISP Ticket** downloads.
- **Live Monitor:** Real-time SSE dual-line gateway + internet chart with loss markers, `p95` / jitter / uptime KPIs, and automatic outage / lag-burst logging.
- **History & Compare:** Score trend chart, saved SQLite runs table, baseline pinning, and structured Before vs. After delta cards.
- **Origin Guard:** Mutating API endpoints enforce localhost/same-host `Origin` verification.

---

## Running Tests

```powershell
python -m unittest discover -s tests -v
```

---

## License

MIT License — see [LICENSE](LICENSE).
