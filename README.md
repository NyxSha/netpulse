# NetPulse

[![CI](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Platform Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4)
![Dependencies None](https://img.shields.io/badge/dependencies-zero-22c55e)
![License MIT](https://img.shields.io/badge/license-MIT-blue)

English | [简体中文](README.zh-CN.md)

**Zero-dependency Windows Wi-Fi and home network bottleneck diagnostics with a CLI and local Web UI.**

NetPulse pinpoints *where* your internet feels slow — separating Wi-Fi radio/link limits, nearby channel congestion, local router latency spikes, bufferbloat under load, ISP routing hops, slow DNS resolvers, throughput caps, and background processes — using only the Python standard library and built-in Windows utilities.

- **100% Python stdlib** — no third-party packages, no Electron, no npm build step.
- **9 focused diagnostic probes** — covers the full path from your wireless adapter to upstream internet endpoints.
- **English & Simplified Chinese** — parses both English and Simplified Chinese Windows CLI output (`netsh`, `ping`, `tracert`, `ipconfig`) and ships a Web UI **EN / 中文** toggle (English by default).
- **Actionable grading** — scores your connection `0–100` (`A`–`F`), ranks root causes by severity, and exports clean **JSON**, **Markdown**, and standalone printable **HTML** reports.
- **Offline-first Web Dashboard** — launches a local dark-mode dashboard with live Server-Sent Events (SSE) progress and inline SVG visualizations.

---

## Diagnostic Checks

| Check ID | Name | What It Measures |
| --- | --- | --- |
| `wifi_link` | **Wi-Fi Link** | Adapter, radio standard (802.11n/ac/ax/be), band (2.4/5/6 GHz), channel, estimated channel width, signal %, estimated RSSI, and Rx/Tx link rates via `netsh wlan show interfaces`. |
| `channel_scan` | **Channel Overlap** | Nearby BSSIDs via `netsh wlan show networks mode=bssid`, co-channel and adjacent-channel counts, and least-congested channel recommendation (`1/6/11` for 2.4 GHz or clean 5 GHz channel). |
| `gateway_ping` | **Gateway Ping & Jitter** | Default gateway discovery plus latency min/avg/max, packet loss, jitter, and spike count to isolate local Wi-Fi/router issues. |
| `internet_ping` | **Internet Ping** | Parallel latency, jitter, and packet loss probes to Cloudflare (`1.1.1.1`) and Google (`8.8.8.8`). |
| `bufferbloat` | **Bufferbloat** | Idle vs. download-loaded RTT delta against `1.1.1.1` with an `A+`–`F` responsiveness grade. |
| `traceroute` | **Traceroute** | Numeric hop-by-hop `tracert -d` separating home router (hop 1), ISP entry (hop 2), and largest upstream latency jump. |
| `dns_bench` | **DNS Benchmark** | Raw UDP A-record query benchmark comparing your system DNS against Cloudflare, Google, Quad9, and AdGuard. |
| `speed_test` | **Speed Test** | Lightweight HTTP download Mbps, upload Mbps, and TTFB test via Cloudflare speed endpoints. |
| `bandwidth` | **Background Traffic** | Active network adapter download/upload rate (`kbps`) and top processes by established external TCP connections. |

---

## Installation

Requires **Windows 10/11** and **Python 3.10+**.

```powershell
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
python -m pip install -e .
```

> If you are offline and already have `setuptools` installed locally, you can run:
> `python -m pip install --no-build-isolation -e .`

Run NetPulse via the `netpulse` command or `python -m netpulse`.

---

## CLI Usage

```powershell
# Print version
netpulse --version

# List all 9 diagnostic checks
netpulse list

# Run the full 9-check diagnostic suite
netpulse run

# Faster run with fewer samples and smaller speed-test payloads
netpulse run --quick

# Run specific checks only
netpulse run --checks wifi_link,channel_scan,gateway_ping,dns_bench

# Disable ANSI colors
netpulse run --no-color
```

### Example Output

```text
NetPulse v0.1.0 — Network Diagnostics
----------------------------------------------------------------
[OK]   Wi-Fi Link           HomeWiFi — 5 GHz, ch 36, ~80 MHz, 88%, Rx 866 / Tx 866 Mbps
[OK]   Channel Overlap      4 AP(s) across 3 channel(s); ch 36: 0 co / 0 adj
[OK]   Gateway Ping         192.168.1.1: avg 1.5 ms, max 3 ms, jitter 0.4 ms, loss 0%
[OK]   Internet Ping        1.1.1.1: avg 14.2 ms, jitter 1.1 ms, loss 0%
[OK]   Bufferbloat          Grade A (+8.4 ms under load)
[OK]   Traceroute           Router 1.2 ms, ISP entry 7.8 ms, max jump 6.6 ms
[OK]   DNS Benchmark        Fastest: Cloudflare (1.1.1.1) avg 14.6 ms
[OK]   Speed Test           Down 94.3 Mbps, Up 19.2 Mbps, TTFB 32 ms
[OK]   Background Traffic   Wi-Fi: down 12.4 kbps / up 4.1 kbps

Grade: A (96/100) — Connection looks healthy — no major bottlenecks detected.
```

### Shortcuts

| Command | Equivalent Checks |
| --- | --- |
| `netpulse wifi` | `wifi_link` |
| `netpulse scan` | `channel_scan` |
| `netpulse ping` | `gateway_ping`, `internet_ping` |
| `netpulse dns` | `dns_bench` |
| `netpulse speed` | `speed_test` |
| `netpulse bloat` | `bufferbloat` |
| `netpulse trace` | `traceroute` |
| `netpulse bandwidth` | `bandwidth` |

All shortcuts also accept `--quick`, `--json`, `--md`, `--html`, and `--no-color`.

---

## Web UI

Launch the local dark-mode dashboard (opens automatically in your browser at `http://127.0.0.1:8765`):

```powershell
netpulse ui
```

Custom bind options:

```powershell
netpulse ui --host 127.0.0.1 --port 8765 --no-open
```

Web UI highlights:
- **Built-in EN / 中文 toggle** in the top bar (defaults to English, persisted in `localStorage`).
- **Live Server-Sent Events (SSE)** progress bar and per-module telemetry cards (signal meter, channel bar chart, RTT sparklines, bufferbloat delta bars, hop table, DNS comparison bars, speed tiles, top TCP processes).
- **Selectable check pills** + **Quick Run** / **Run All** buttons.
- **One-click report downloads** in JSON, Markdown, and HTML.
- **100% offline assets** — no external fonts, CDNs, or trackers.

---

## Exporting Reports

Every `run` or shortcut command supports exporting to JSON, Markdown, and standalone HTML:

```powershell
# Print clean JSON to stdout (progress goes to stderr)
netpulse run --quick --json

# Save reports to files
netpulse run --quick --json report.json --md report.md --html report.html

# Default filenames (netpulse-report.md / netpulse-report.html)
netpulse run --md --html
```

---

## Architecture

```text
netpulse/
├── .github/workflows/
│   └── ci.yml               # Windows CI matrix (Python 3.11–3.13)
├── pyproject.toml
├── LICENSE
├── README.md
├── src/netpulse/
│   ├── __init__.py
│   ├── __main__.py
│   ├── models.py            # Dataclasses & 9-check metadata registry
│   ├── runner.py            # Orchestration, Wi-Fi -> scan handoff, exception isolation
│   ├── diagnosis.py         # Rule-based bottleneck interpreter & 0-100 grading
│   ├── exporters.py         # JSON, Markdown, and standalone HTML renderers
│   ├── cli.py               # Zero-dep argparse CLI & shortcuts
│   ├── checks/
│   │   ├── wifi_link.py     # netsh wlan show interfaces parser
│   │   ├── channel_scan.py  # netsh wlan show networks mode=bssid parser
│   │   ├── ping_jitter.py   # Gateway & internet ping/jitter/spikes
│   │   ├── traceroute.py    # tracert -d hop & jump analysis
│   │   ├── dns_bench.py     # Raw UDP DNS A-record query benchmark
│   │   ├── speed_test.py    # Cloudflare HTTP download/upload/TTFB
│   │   ├── bufferbloat.py   # Idle vs loaded RTT delta + A+-F grade
│   │   └── bandwidth.py     # Adapter kbps sample + top TCP processes
│   └── ui/
│       ├── server.py        # ThreadingHTTPServer + SSE event stream + export API
│       └── static/
│           ├── index.html   # Local web dashboard markup
│           ├── styles.css   # Dark-mode responsive UI theme
│           └── app.js       # Vanilla JS client + inline SVG charts
└── tests/
    ├── test_parsers.py
    ├── test_diagnosis.py
    └── test_ui_server.py
```

---

## Zero-Dependency Design

NetPulse has **zero runtime dependencies** (`dependencies = []` in `pyproject.toml`). Everything — UDP DNS wire encoding, HTTP speed/load probing, threaded SSE streaming, HTML/Markdown generation, and interactive SVG charts — is built directly on Python's standard library and vanilla HTML/CSS/JS.

---

## Running Tests

```powershell
python -m unittest discover -s tests -v
```

---

## License

MIT License — see [LICENSE](LICENSE) for details.
