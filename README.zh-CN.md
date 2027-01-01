# NetPulse

[![CI](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Platform Windows | Linux](https://img.shields.io/badge/platform-Windows%2010%2F11%20%7C%20Linux-0078d4)
![Dependencies None](https://img.shields.io/badge/dependencies-zero-10b981)
![License MIT](https://img.shields.io/badge/license-MIT-blue)

[English](README.md) | [Türkçe](README.tr.md) | 简体中文

**零依赖 Wi-Fi 与家庭网络瓶颈诊断工具，内置现代 TUI 命令行、本地 Web 仪表盘、SQLite 历史对比与实时断流监控。**

![NetPulse v0.2.0 Web 仪表盘](docs/screenshots/dashboard.png)

---

## v0.2.0 核心升级

- **零外部运行时依赖** — 仅使用 Python 3.10+ 标准库与原生 HTML/CSS/JS/SVG。
- **专业仪表盘 UI** — **诊断 / 实时监控 / 历史记录** 三大视图、深浅双色主题、**EN / TR / 中文** 三语切换、交互式 SVG 悬停提示与一键**隐私脱敏 (Redact)**。
- **4 节点拓扑路径与场景评估** — 直观展示 `本机 ──▶ 路由器 ──▶ 运营商/NAT ──▶ 互联网与 DNS`，并评估 **游戏 / 视频通话 / 4K 视频 / 云端开发** 适用性。
- **双向缓冲区膨胀 + 根源定位 + SQM 计算** — 同时测下载与上传负载延迟，对比网关与公网 RTT 以定位 Wi-Fi/路由器 或 运营商光猫队列，并自动给出 `90%` SQM 限速建议。
- **真实 RF 频谱曲线 SVG** — 支持 2.4 / 5 / 6 GHz 信道重叠曲线、DFS 推荐与多网卡/6 GHz 频段修正。
- **IPv6、CGNAT/双层 NAT 与 Path MTU 检测 (`net_env`)** — 一键排查双栈 IPv6、CGNAT、Double NAT 与 MTU 分片问题。
- **DNS 安全检测** — 支持 NXDOMAIN 劫持检测、DNSSEC 验证与 Cloudflare DoH 延迟对比。
- **SQLite 历史对比与实时监控** — 自动保存至 `~/.netpulse/history.db`，支持固定基线对比及 `netpulse watch` 连续断流监测。
- **多语言 Windows 解析** — 完整支持英文、简体中文 (`gb18030`) 与土耳其语 (`cp1254`/`cp857`) 系统命令输出。

---

## 安装与使用

```powershell
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
python -m pip install -e .

# 运行全部 10 项诊断（分阶段并行）
netpulse run

# 预设场景：full | quick | gaming | wifi | isp
netpulse run --profile gaming
netpulse run --profile isp --isp-ticket ticket.txt

# 脱敏导出 HTML 报告
netpulse run --quick --redact --html report.html

# 实时监控断流与延迟激增
netpulse watch --target 1.1.1.1 --interval 1

# 启动本地 Web 仪表盘
netpulse ui
```

---

## 许可证

MIT 许可证 — 详见 [LICENSE](LICENSE)。
