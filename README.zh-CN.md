# NetPulse

[![CI](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Platform Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4)
![Dependencies None](https://img.shields.io/badge/dependencies-zero-22c55e)
![License MIT](https://img.shields.io/badge/license-MIT-blue)

[English](README.md) | 简体中文

**零依赖的 Windows Wi-Fi 与家庭网络瓶颈诊断工具，内置 CLI 与本地 Web 仪表盘。**

NetPulse 仅使用 Python 标准库和 Windows 内置命令，快速定位网络变慢的真正原因——区分 Wi-Fi 无线电/链路速率限制、附近信道拥堵、本地路由器延迟尖峰、高负载下的缓冲区膨胀（Bufferbloat）、运营商路由跃升、DNS 解析缓慢、带宽上限及后台进程占用。

- **100% Python 标准库** — 无需第三方包，无需 Electron，无需 npm 构建。
- **9 项专项诊断探针** — 覆盖从无线网卡到上游互联网的完整链路。
- **英文与简体中文支持** — 解析英文与简体中文 Windows CLI 输出（`netsh`、`ping`、`tracert`、`ipconfig`），Web 界面内置 **EN / 中文** 切换开关（默认英文）。
- **直观评分与报告** — 输出 `0–100`（`A`–`F`）评分、按严重程度排序的根因建议，并支持导出 **JSON**、**Markdown** 和独立可打印 **HTML** 报告。
- **离线优先 Web 仪表盘** — 通过服务器推送事件（SSE）实时展示进度和内联 SVG 可视化图表。

---

## 诊断模块

| 模块 ID | 名称 | 检测内容 |
| --- | --- | --- |
| `wifi_link` | **Wi-Fi 连接** | 通过 `netsh wlan show interfaces` 获取网卡、无线电标准（802.11n/ac/ax/be）、频段（2.4/5/6 GHz）、信道、估算频宽、信号百分比、估算 RSSI 及收发链路速率。 |
| `channel_scan` | **信道重叠** | 通过 `netsh wlan show networks mode=bssid` 扫描附近 BSSID，统计同频/邻频干扰数量并推荐最空闲信道（2.4 GHz `1/6/11` 或 5 GHz 干净信道）。 |
| `gateway_ping` | **网关延迟与抖动** | 自动发现默认网关并测量最小/平均/最大延迟、丢包率、抖动及尖峰次数，定位本地 Wi-Fi 或路由器问题。 |
| `internet_ping` | **互联网 Ping** | 并行探测 Cloudflare（`1.1.1.1`）和 Google（`8.8.8.8`）的延迟、抖动与丢包。 |
| `bufferbloat` | **缓冲区膨胀** | 对比 `1.1.1.1` 的空闲与下载负载 RTT 增量，给出 `A+`–`F` 响应评级。 |
| `traceroute` | **路由追踪** | 运行数值化 `tracert -d`，拆分本地路由器（第 1 跳）、运营商入口（第 2 跳）及最大上游延迟跃升。 |
| `dns_bench` | **DNS 基准测试** | 使用原生 UDP A 记录查询，对比系统 DNS 与 Cloudflare、Google、Quad9 及 AdGuard 的解析速度。 |
| `speed_test` | **速度测试** | 通过 Cloudflare 测速端点执行轻量 HTTP 下载、上传 Mbps 及 TTFB 测量。 |
| `bandwidth` | **后台流量** | 采样当前活跃网卡的下载/上传速率（`kbps`），并列出外部 TCP 连接数最多的进程。 |

---

## 安装

需要 **Windows 10/11** 和 **Python 3.10+**。

```powershell
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
python -m pip install -e .
```

> 若处于离线环境且已本地安装 `setuptools`，可执行：
> `python -m pip install --no-build-isolation -e .`

可通过 `netpulse` 或 `python -m netpulse` 运行。

---

## CLI 用法

```powershell
# 查看版本号
netpulse --version

# 列出全部 9 项诊断模块
netpulse list

# 运行完整 9 项诊断
netpulse run

# 快速运行（减少采样数与测速流量）
netpulse run --quick

# 仅运行指定模块
netpulse run --checks wifi_link,channel_scan,gateway_ping,dns_bench

# 禁用 ANSI 颜色
netpulse run --no-color
```

### 快捷命令

| 命令 | 对应模块 |
| --- | --- |
| `netpulse wifi` | `wifi_link` |
| `netpulse scan` | `channel_scan` |
| `netpulse ping` | `gateway_ping`, `internet_ping` |
| `netpulse dns` | `dns_bench` |
| `netpulse speed` | `speed_test` |
| `netpulse bloat` | `bufferbloat` |
| `netpulse trace` | `traceroute` |
| `netpulse bandwidth` | `bandwidth` |

所有快捷命令均支持 `--quick`、`--json`、`--md`、`--html` 和 `--no-color`。

---

## Web 界面

启动本地深色主题仪表盘（默认在浏览器打开 `http://127.0.0.1:8765`）：

```powershell
netpulse ui
```

自定义监听参数：

```powershell
netpulse ui --host 127.0.0.1 --port 8765 --no-open
```

Web 界面特性：
- **内置 EN / 中文 切换开关**（默认英文，偏好保存在 `localStorage`）。
- **实时 SSE 进度条**与内联 SVG/CSS 可视化卡片（信号条、信道柱状图、RTT 折线图、缓冲区膨胀对比条、路由跃点表、DNS 对比条、测速卡片、活跃进程列表）。
- **可选模块标签** + **快速测试** / **运行全部** 按钮。
- **一键下载报告**（JSON、Markdown、HTML）。
- **100% 离线资源** — 无外部字体、CDN 或追踪脚本。

---

## 导出报告

每个 `run` 或快捷命令均支持导出 JSON、Markdown 和独立 HTML 报告：

```powershell
# 输出 JSON 到标准输出（进度输出至 stderr）
netpulse run --quick --json

# 保存报告到指定文件
netpulse run --quick --json report.json --md report.md --html report.html

# 使用默认文件名（netpulse-report.md / netpulse-report.html）
netpulse run --md --html
```

---

## 目录结构

```text
netpulse/
├── .github/workflows/
│   └── ci.yml               # Windows CI 矩阵 (Python 3.11–3.13)
├── pyproject.toml
├── LICENSE
├── README.md
├── README.zh-CN.md
├── src/netpulse/
│   ├── __init__.py
│   ├── __main__.py
│   ├── models.py            # 数据类与 9 项模块元数据注册表
│   ├── runner.py            # 编排调度、Wi-Fi -> 扫描信息传递、异常隔离
│   ├── diagnosis.py         # 基于规则的瓶颈诊断与 0-100 评分
│   ├── exporters.py         # JSON、Markdown 及独立 HTML 报告渲染
│   ├── cli.py               # 零依赖 argparse CLI 与快捷命令
│   ├── checks/
│   │   ├── wifi_link.py     # netsh wlan show interfaces 解析器
│   │   ├── channel_scan.py  # netsh wlan show networks mode=bssid 解析器
│   │   ├── ping_jitter.py   # 网关与互联网 ping/抖动/尖峰分析
│   │   ├── traceroute.py    # tracert -d 跳数与延迟跃升分析
│   │   ├── dns_bench.py     # 原生 UDP DNS A 记录查询基准测试
│   │   ├── speed_test.py    # Cloudflare HTTP 下载/上传/TTFB 测速
│   │   ├── bufferbloat.py   # 空闲/负载 RTT 增量与 A+-F 评级
│   │   └── bandwidth.py     # 网卡 kbps 采样与高连接数进程
│   └── ui/
│       ├── server.py        # ThreadingHTTPServer + SSE 事件流 + 导出 API
│       └── static/
│           ├── index.html   # 本地 Web 仪表盘页面
│           ├── styles.css   # 深色主题响应式样式
│           └── app.js       # 原生 JS 客户端 + EN/中文 i18n + SVG 图表
└── tests/
    ├── test_parsers.py
    ├── test_diagnosis.py
    └── test_ui_server.py
```

---

## 零依赖设计

NetPulse 拥有 **零运行时依赖**（`pyproject.toml` 中 `dependencies = []`）。UDP DNS 报文编码、HTTP 测速/负载探测、多线程 SSE 流式传输、HTML/Markdown 生成及交互式 SVG 图表全部基于 Python 标准库与原生 HTML/CSS/JS 实现。

---

## 运行测试

```powershell
python -m unittest discover -s tests -v
```

---

## 许可证

MIT License — 详见 [LICENSE](LICENSE)。
