# NetPulse

[![CI](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Platform Windows | Linux | macOS | Termux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS%20%7C%20Termux-0078d4)
![Dependencies None](https://img.shields.io/badge/dependencies-zero-10b981)
![License MIT](https://img.shields.io/badge/license-MIT-blue)

[English](README.md) | [Türkçe](README.tr.md) | 简体中文

**面向 Windows、Linux、macOS 与 Android Termux 的零依赖 Wi-Fi 与家庭网络瓶颈诊断工具，内置现代 TUI 命令行、本地工作台 Web 仪表盘、SQLite 历史对比与实时断流监控。**

![NetPulse v0.2.0 Workbench Web 仪表盘](docs/screenshots/dashboard.png)

---

## v0.2.0 核心升级

- **零外部运行时依赖** — 仅使用 Python 3.10+ 标准库与原生 HTML/CSS/JS/SVG，无 npm、Electron 或外部 CDN。
- **工作台 Web 仪表盘** — **诊断 / 实时监控 / 历史记录** 三大视图、深浅双色主题、**EN / TR / 中文** 三语切换、6 项核心指标栏、4 行端到端路径视图、横向子评分条、防重叠 RF 频谱 SVG 与一键**隐私脱敏 (Redact)**。
- **四平台原生适配** — **Windows** (`netsh` EN/TR/ZH)、**Linux** (`iw`/`nmcli`/`resolvectl`/`ss`)、**macOS** (`system_profiler`/`scutil`/`netstat`/`lsof`) 与 **Android Termux** (`termux-api` + SELinux 安全降级 + `termux-open-url`)。
- **双向缓冲区膨胀 + 根源定位 + SQM 计算** — 同时测下载与上传负载延迟，对比网关与公网 RTT 以定位 Wi-Fi/路由器 或 运营商光猫队列，并自动给出 `90%` SQM 限速建议。
- **IPv6、CGNAT/双层 NAT 与 Path MTU 检测 (`net_env`)** — 一键排查双栈 IPv6、CGNAT、Double NAT 与各平台 DF Path MTU 分片问题。
- **DNS 安全检测** — 支持 NXDOMAIN 劫持检测、DNSSEC 验证与 Cloudflare DoH 延迟对比。
- **SQLite 历史对比与实时监控** — 自动保存至 `~/.netpulse/history.db`，支持固定基线对比及 `netpulse watch` 连续断流监测。

---

## 安装 (Windows / Linux / macOS / Termux)

```bash
# Windows / Linux / macOS
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
python -m pip install -e .
```

- **Linux（可选系统工具）：** `network-manager` (`nmcli`)、`iw`、`iproute2` (`ss`)、`traceroute`
- **macOS：** 直接使用系统内置工具（`system_profiler`、`scutil`、`netstat`、`lsof`、`ping -D`），开箱即用。
- **Android Termux（免 Root）：** 安装 **Termux:API** 应用并授予位置权限即可获取 Wi-Fi 与信道扫描：

```bash
pkg install python git traceroute termux-api
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
pip install -e .
```

## 使用

```bash
netpulse run                              # 运行全部 10 项诊断（分阶段并行）
netpulse run --profile gaming             # 预设场景：full | quick | gaming | wifi | isp
netpulse run --profile isp --isp-ticket ticket.txt
netpulse run --quick --redact --html report.html
netpulse watch --target 1.1.1.1 --interval 1
netpulse ui                               # 启动本地 Web 仪表盘 (http://127.0.0.1:8765)
```

---

## 许可证

MIT 许可证 — 详见 [LICENSE](LICENSE)。
