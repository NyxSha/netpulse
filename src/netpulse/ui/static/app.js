/* NetPulse Web Dashboard — Zero-dependency vanilla JS */
(() => {
  "use strict";

  const FALLBACK_CHECKS = [
    { id: "wifi_link", name: "Wi-Fi Link", default_enabled: true },
    { id: "channel_scan", name: "Channel Overlap", default_enabled: true },
    { id: "gateway_ping", name: "Gateway Ping & Jitter", default_enabled: true },
    { id: "internet_ping", name: "Internet Ping", default_enabled: true },
    { id: "bufferbloat", name: "Bufferbloat", default_enabled: true },
    { id: "traceroute", name: "Traceroute", default_enabled: true },
    { id: "dns_bench", name: "DNS Benchmark", default_enabled: true },
    { id: "speed_test", name: "Speed Test", default_enabled: true },
    { id: "bandwidth", name: "Background Traffic", default_enabled: true },
  ];

  const I18N = {
    en: {
      subtitle: "Local Network & Wi-Fi Bottleneck Diagnostics",
      exportLabel: "Export",
      quickRun: "Quick Run",
      runAll: "Run All",
      runSelected: "Run Selected",
      runningBtn: "Running...",
      selectorTitle: "Diagnostic Modules",
      selectAll: "All",
      clearAll: "Clear",
      preparing: "Preparing...",
      runningCheck: "Running",
      completed: "Diagnostics completed",
      runFailed: "Diagnostics failed with an error",
      sseDisconnected: "Live stream disconnected. Please try again.",
      apiError: "Server error",
      noChecksSelected: "Please select at least one module to run.",
      emptyTitle: "Ready to diagnose your network",
      emptyDesc:
        "Launch a run to analyze Wi-Fi link quality, channel overlap, latency/jitter, bufferbloat, traceroute, DNS, speed, and background traffic.",
      scoreLabel: "Network Score",
      heroEyebrow: "Summary",
      findingsTitle: "Findings & Recommendations",
      noFindings: "No significant bottlenecks detected. Your connection looks healthy.",
      recommendation: "Recommendation",
      cardsTitle: "Module Details",
      cardsSubtitle: "Live telemetry",
      footer: "NetPulse — 100% local, zero external dependencies.",
      host: "Host",
      os: "OS",
      time: "Time",
      checksCount: "Modules",
      waiting: "Waiting...",
      inProgress: "Measuring...",
      noData: "No additional metrics reported for this module.",
      status: {
        ok: "OK",
        warn: "WARN",
        fail: "FAIL",
        error: "ERROR",
        skipped: "SKIPPED",
        running: "RUNNING",
        pending: "PENDING",
      },
      severity: {
        high: "HIGH",
        medium: "MEDIUM",
        low: "LOW",
        info: "INFO",
      },
      checkNames: {
        wifi_link: "Wi-Fi Link",
        channel_scan: "Channel Overlap",
        gateway_ping: "Gateway Ping & Jitter",
        internet_ping: "Internet Ping",
        bufferbloat: "Bufferbloat",
        traceroute: "Traceroute",
        dns_bench: "DNS Benchmark",
        speed_test: "Speed Test",
        bandwidth: "Background Traffic",
      },
      labels: {
        band: "Band",
        channel: "Channel",
        width: "Width",
        signal: "Signal",
        rssi: "Est. RSSI",
        rx: "Rx Rate",
        tx: "Tx Rate",
        adapter: "Adapter",
        radio: "Radio",
        state: "State",
        ssid: "SSID",
        bssid: "BSSID",
        currentCh: "Current Ch",
        recommendedCh: "Recommended",
        coChannel: "Co-Channel",
        adjacent: "Adjacent",
        networksFound: "Networks Found",
        showNetworks: "Show nearby networks",
        noNetworks: "No networks discovered in scan.",
        target: "Target",
        min: "Min",
        avg: "Avg",
        max: "Max",
        jitter: "Jitter",
        loss: "Loss",
        spikes: "Spikes",
        idle: "Idle",
        loaded: "Loaded",
        delta: "Delta",
        grade: "Grade",
        hop: "#",
        ip: "IP / Node",
        latency: "Latency",
        bar: "Bar",
        tag: "Tag",
        timeout: "* timeout",
        routerTag: "Router",
        ispTag: "ISP",
        jumpTag: "Jump",
        routerMs: "Router",
        ispMs: "ISP Entry",
        maxJump: "Max Jump",
        server: "DNS Server",
        fastest: "Fastest",
        system: "System",
        failures: "err",
        download: "Download",
        upload: "Upload",
        ttfb: "TTFB",
        downRate: "Download",
        upRate: "Upload",
        iface: "Interface",
        sampleWindow: "Window",
        topProcs: "Top Processes by Connections",
        noProcs: "No active external TCP connections found.",
        conns: "conns",
        current: "current",
        best: "best",
        payload: "Payload",
      },
    },
    zh: {
      subtitle: "本地网络与 Wi-Fi 瓶颈诊断",
      exportLabel: "导出",
      quickRun: "快速测试",
      runAll: "运行全部",
      runSelected: "运行所选",
      runningBtn: "运行中...",
      selectorTitle: "诊断模块",
      selectAll: "全选",
      clearAll: "清空",
      preparing: "正在准备...",
      runningCheck: "正在运行",
      completed: "诊断完成",
      runFailed: "诊断过程中发生错误",
      sseDisconnected: "实时流连接已断开，请重试。",
      apiError: "服务器错误",
      noChecksSelected: "请至少选择一个诊断模块。",
      emptyTitle: "准备诊断您的网络",
      emptyDesc:
        "开始测试以分析 Wi-Fi 连接质量、信道重叠、延迟/抖动、缓冲区膨胀、路由追踪、DNS、速度与后台流量。",
      scoreLabel: "网络评分",
      heroEyebrow: "诊断摘要",
      findingsTitle: "发现的问题与建议",
      noFindings: "未检测到明显瓶颈，您的网络连接状态良好。",
      recommendation: "建议",
      cardsTitle: "模块详情",
      cardsSubtitle: "实时遥测数据",
      footer: "NetPulse — 100% 本地运行，零外部依赖。",
      host: "主机",
      os: "系统",
      time: "时间",
      checksCount: "模块数",
      waiting: "等待中...",
      inProgress: "正在测量...",
      noData: "此模块暂无额外指标。",
      status: {
        ok: "正常",
        warn: "警告",
        fail: "故障",
        error: "错误",
        skipped: "跳过",
        running: "运行中",
        pending: "等待中",
      },
      severity: {
        high: "高",
        medium: "中",
        low: "低",
        info: "信息",
      },
      checkNames: {
        wifi_link: "Wi-Fi 连接",
        channel_scan: "信道重叠",
        gateway_ping: "网关延迟与抖动",
        internet_ping: "互联网 Ping",
        bufferbloat: "缓冲区膨胀",
        traceroute: "路由追踪",
        dns_bench: "DNS 基准测试",
        speed_test: "速度测试",
        bandwidth: "后台流量",
      },
      labels: {
        band: "频段",
        channel: "信道",
        width: "频宽",
        signal: "信号",
        rssi: "估算 RSSI",
        rx: "接收速率",
        tx: "传输速率",
        adapter: "网卡",
        radio: "无线电",
        state: "状态",
        ssid: "SSID",
        bssid: "BSSID",
        currentCh: "当前信道",
        recommendedCh: "推荐信道",
        coChannel: "同频干扰",
        adjacent: "邻频干扰",
        networksFound: "发现网络",
        showNetworks: "显示附近网络",
        noNetworks: "扫描未发现附近网络。",
        target: "目标",
        min: "最小",
        avg: "平均",
        max: "最大",
        jitter: "抖动",
        loss: "丢包",
        spikes: "尖峰",
        idle: "空闲",
        loaded: "负载",
        delta: "增量",
        grade: "评级",
        hop: "#",
        ip: "IP / 节点",
        latency: "延迟",
        bar: "图示",
        tag: "标签",
        timeout: "* 超时",
        routerTag: "路由器",
        ispTag: "运营商",
        jumpTag: "延迟跃升",
        routerMs: "路由器",
        ispMs: "运营商入口",
        maxJump: "最大延迟跃升",
        server: "DNS 服务器",
        fastest: "最快",
        system: "系统",
        failures: "失败",
        download: "下载",
        upload: "上传",
        ttfb: "TTFB",
        downRate: "下载速率",
        upRate: "上传速率",
        iface: "接口",
        sampleWindow: "采样窗口",
        topProcs: "连接数最多的进程",
        noProcs: "未发现活跃的外部 TCP 连接。",
        conns: "连接",
        current: "当前",
        best: "推荐",
        payload: "测试数据量",
      },
    },
  };

  const state = {
    lang: loadLang(),
    availableChecks: FALLBACK_CHECKS.slice(),
    selectedIds: new Set(FALLBACK_CHECKS.map((c) => c.id)),
    runId: null,
    running: false,
    runOrder: [],
    resultsById: {},
    runningCheckId: null,
    report: null,
    totalPlanned: 0,
    completedCount: 0,
    startedAt: 0,
    elapsedTimer: null,
    eventSource: null,
    progressPhase: "idle", // idle | running | done | error
    progressMessage: "",
  };

  const el = {
    brandSubtitle: document.getElementById("brand-subtitle"),
    langToggle: document.getElementById("lang-toggle"),
    exportLabel: document.getElementById("export-label"),
    exportJson: document.getElementById("export-json"),
    exportMd: document.getElementById("export-md"),
    exportHtml: document.getElementById("export-html"),
    btnQuick: document.getElementById("btn-quick"),
    btnQuickLabel: document.getElementById("btn-quick-label"),
    btnRun: document.getElementById("btn-run"),
    btnRunLabel: document.getElementById("btn-run-label"),
    selectorTitle: document.getElementById("selector-title"),
    selectorCount: document.getElementById("selector-count"),
    btnSelectAll: document.getElementById("btn-select-all"),
    btnClearAll: document.getElementById("btn-clear-all"),
    checkPills: document.getElementById("check-pills"),
    errorBanner: document.getElementById("error-banner"),
    progressPanel: document.getElementById("progress-panel"),
    progressDot: document.getElementById("progress-dot"),
    progressText: document.getElementById("progress-text"),
    progressCount: document.getElementById("progress-count"),
    progressElapsed: document.getElementById("progress-elapsed"),
    progressFill: document.getElementById("progress-fill"),
    emptyState: document.getElementById("empty-state"),
    emptyTitle: document.getElementById("empty-title"),
    emptyDesc: document.getElementById("empty-desc"),
    emptyRun: document.getElementById("empty-run"),
    emptyQuick: document.getElementById("empty-quick"),
    heroCard: document.getElementById("hero-card"),
    gradeBadge: document.getElementById("grade-badge"),
    scoreValue: document.getElementById("score-value"),
    scoreLabel: document.getElementById("score-label"),
    heroEyebrow: document.getElementById("hero-eyebrow"),
    heroHeadline: document.getElementById("hero-headline"),
    heroMeta: document.getElementById("hero-meta"),
    findingsTitle: document.getElementById("findings-title"),
    findingsCount: document.getElementById("findings-count"),
    findingsList: document.getElementById("findings-list"),
    resultsSection: document.getElementById("results-section"),
    cardsTitle: document.getElementById("cards-title"),
    cardsSubtitle: document.getElementById("cards-subtitle"),
    cardsGrid: document.getElementById("cards-grid"),
    footerText: document.getElementById("footer-text"),
  };

  function loadLang() {
    try {
      const saved = window.localStorage.getItem("netpulse_lang");
      return saved === "zh" ? "zh" : "en";
    } catch {
      return "en";
    }
  }

  function saveLang(lang) {
    try {
      window.localStorage.setItem("netpulse_lang", lang);
    } catch {
      // Ignore storage errors in private browsing.
    }
  }

  function t() {
    return I18N[state.lang] || I18N.en;
  }

  function checkLabel(id, fallbackName) {
    const dict = t().checkNames;
    return dict[id] || fallbackName || id;
  }

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function isNum(val) {
    return typeof val === "number" && Number.isFinite(val);
  }

  function fmt(val, decimals = 1, suffix = "") {
    if (!isNum(val)) return "—";
    const formatted = decimals === 0 ? Math.round(val).toString() : val.toFixed(decimals);
    return suffix ? `${formatted}${suffix}` : formatted;
  }

  function fmtBytesMb(bytes) {
    if (!isNum(bytes) || bytes <= 0) return "—";
    return `${(bytes / 1_000_000).toFixed(1)} MB`;
  }

  function fmtTime(isoStr) {
    if (!isoStr) return "—";
    const date = new Date(isoStr);
    if (Number.isNaN(date.getTime())) return String(isoStr);
    try {
      return date.toLocaleString(state.lang === "zh" ? "zh-CN" : "en-US", {
        hour12: false,
      });
    } catch {
      return date.toISOString();
    }
  }

  function showError(msg) {
    if (!msg) {
      el.errorBanner.hidden = true;
      el.errorBanner.textContent = "";
      return;
    }
    el.errorBanner.textContent = msg;
    el.errorBanner.hidden = false;
  }

  function gradeClass(grade) {
    const g = String(grade || "").toUpperCase().trim();
    if (g === "A+") return "grade-aplus";
    if (g === "A") return "grade-a";
    if (g === "B") return "grade-b";
    if (g === "C") return "grade-c";
    if (g === "D") return "grade-d";
    return "grade-f";
  }

  function latencyColor(ms) {
    if (!isNum(ms)) return "#64748b";
    if (ms < 20) return "#22c55e";
    if (ms < 50) return "#38bdf8";
    if (ms < 100) return "#f59e0b";
    return "#ef4444";
  }

  function latencyFillClass(ms) {
    if (!isNum(ms)) return "fill-muted";
    if (ms < 20) return "fill-green";
    if (ms < 50) return "fill-accent";
    if (ms < 100) return "fill-amber";
    return "fill-red";
  }

  function signalFillClass(pct) {
    if (!isNum(pct)) return "fill-muted";
    if (pct >= 70) return "fill-green";
    if (pct >= 50) return "fill-amber";
    return "fill-red";
  }

  function kvPill(label, value, extraClass = "") {
    return `<span class="kv-pill ${extraClass}"><span>${escapeHtml(label)}:</span><strong>${escapeHtml(value)}</strong></span>`;
  }

  function statTile(label, value, sub = "") {
    return `<div class="stat-tile">
      <div class="stat-tile-label">${escapeHtml(label)}</div>
      <div class="stat-tile-val">${escapeHtml(value)}</div>
      ${sub ? `<div class="stat-tile-sub">${escapeHtml(sub)}</div>` : ""}
    </div>`;
  }

  function renderSparklineSvg(samples, opts = {}) {
    const clean = (Array.isArray(samples) ? samples : []).filter(isNum);
    if (clean.length < 2) {
      return "";
    }
    const width = 340;
    const height = 68;
    const padX = 6;
    const padY = 8;
    const innerW = width - padX * 2;
    const innerH = height - padY * 2;
    const avg = isNum(opts.avg)
      ? opts.avg
      : clean.reduce((a, b) => a + b, 0) / clean.length;
    const sec = Array.isArray(opts.secondary) ? opts.secondary.filter(isNum) : [];
    const allVals = sec.length ? clean.concat(sec) : clean;
    const maxVal = Math.max(...allVals, avg * 1.1, 1);
    const minVal = Math.min(...allVals, 0);
    const span = Math.max(maxVal - minVal, 1);

    const xAt = (i) => padX + (i / (clean.length - 1)) * innerW;
    const yAt = (v) => padY + innerH - ((v - minVal) / span) * innerH;

    const strokeColor = opts.color || "#38bdf8";
    const points = clean.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`);
    const linePath = `M ${points.join(" L ")}`;
    const areaPath = `${linePath} L ${xAt(clean.length - 1).toFixed(1)},${(padY + innerH).toFixed(1)} L ${padX},${(padY + innerH).toFixed(1)} Z`;

    const avgY = yAt(avg).toFixed(1);
    const spikeThreshold = Math.max(20, avg * 3);
    const dots = clean
      .map((v, i) => {
        const isSpike = opts.markSpikes && v > spikeThreshold;
        if (!isSpike) return "";
        return `<circle cx="${xAt(i).toFixed(1)}" cy="${yAt(v).toFixed(1)}" r="3.2" fill="#ef4444" stroke="#070b14" stroke-width="1"/>`;
      })
      .join("");

    let overlaySvg = "";
    if (sec.length >= 2) {
      const secPts = sec.map(
        (v, i) => `${(padX + (i / (sec.length - 1)) * innerW).toFixed(1)},${yAt(v).toFixed(1)}`
      );
      overlaySvg = `<path d="M ${secPts.join(" L ")}" fill="none" stroke="${opts.secondaryColor || "#a78bfa"}" stroke-width="1.6" stroke-dasharray="3 2" opacity="0.85"/>`;
    }

    const gradId = `spg-${Math.random().toString(36).slice(2, 9)}`;
    return `<div class="sparkline-box">
      <svg class="sparkline-svg" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" role="img" aria-label="RTT sparkline">
        <defs>
          <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${strokeColor}" stop-opacity="0.28"/>
            <stop offset="100%" stop-color="${strokeColor}" stop-opacity="0.02"/>
          </linearGradient>
        </defs>
        <line x1="${padX}" y1="${avgY}" x2="${width - padX}" y2="${avgY}" stroke="#475569" stroke-width="1" stroke-dasharray="4 3"/>
        <path d="${areaPath}" fill="url(#${gradId})"/>
        <path d="${linePath}" fill="none" stroke="${strokeColor}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
        ${overlaySvg}
        ${dots}
      </svg>
      <div class="sparkline-legend">
        <span>0 ms</span>
        <span>${escapeHtml(opts.legendCenter || `avg ${fmt(avg, 1, " ms")}`)}</span>
        <span>${escapeHtml(fmt(maxVal, 1, " ms"))}</span>
      </div>
    </div>`;
  }

  /* -------- Check Card Visualizers -------- */

  function renderWifiLink(m) {
    const L = t().labels;
    const sig = isNum(m.signal_pct) ? Math.max(0, Math.min(100, m.signal_pct)) : null;
    const tiles = [
      statTile(L.band, m.band || "—"),
      statTile(L.channel, m.channel !== null && m.channel !== undefined ? String(m.channel) : "—"),
      statTile(L.width, isNum(m.est_width_mhz) ? `${m.est_width_mhz} MHz` : "—"),
      statTile(L.rx, isNum(m.rx_mbps) ? `${fmt(m.rx_mbps, 0)} Mbps` : "—"),
      statTile(L.tx, isNum(m.tx_mbps) ? `${fmt(m.tx_mbps, 0)} Mbps` : "—"),
      statTile(L.rssi, isNum(m.est_rssi_dbm) ? `${m.est_rssi_dbm} dBm` : "—"),
    ].join("");

    const signalMeter =
      sig !== null
        ? `<div class="meter-row">
            <div class="meter-head">
              <span>${escapeHtml(L.signal)}</span>
              <strong>${escapeHtml(`${sig}%`)}${isNum(m.est_rssi_dbm) ? ` (${escapeHtml(`${m.est_rssi_dbm} dBm`)})` : ""}</strong>
            </div>
            <div class="meter-track">
              <div class="meter-fill ${signalFillClass(sig)}" style="width:${sig}%"></div>
            </div>
          </div>`
        : "";

    const pills = [
      m.ssid ? kvPill(L.ssid, m.ssid) : "",
      m.adapter ? kvPill(L.adapter, m.adapter) : "",
      m.radio_type ? kvPill(L.radio, m.radio_type) : "",
      m.state ? kvPill(L.state, m.state) : "",
      m.bssid ? kvPill(L.bssid, m.bssid) : "",
    ]
      .filter(Boolean)
      .join("");

    return `<div class="stat-grid">${tiles}</div>${signalMeter}${pills ? `<div class="pill-row">${pills}</div>` : ""}`;
  }

  function renderChannelScan(m) {
    const L = t().labels;
    const pills = [
      m.current_channel !== null && m.current_channel !== undefined
        ? kvPill(L.currentCh, String(m.current_channel), "pill-accent")
        : "",
      m.recommended_channel !== null && m.recommended_channel !== undefined
        ? kvPill(L.recommendedCh, String(m.recommended_channel), "pill-green")
        : "",
      isNum(m.co_channel_count)
        ? kvPill(L.coChannel, String(m.co_channel_count), m.co_channel_count > 0 ? "pill-amber" : "")
        : "",
      isNum(m.adjacent_count)
        ? kvPill(L.adjacent, String(m.adjacent_count), m.adjacent_count >= 2 ? "pill-amber" : "")
        : "",
      Array.isArray(m.networks) ? kvPill(L.networksFound, String(m.networks.length)) : "",
    ]
      .filter(Boolean)
      .join("");

    const countsObj = m.channel_counts && typeof m.channel_counts === "object" ? m.channel_counts : {};
    const entries = Object.entries(countsObj)
      .map(([ch, cnt]) => ({ ch: Number(ch), chStr: String(ch), cnt: Number(cnt) || 0 }))
      .sort((a, b) => (Number.isFinite(a.ch) && Number.isFinite(b.ch) ? a.ch - b.ch : a.chStr.localeCompare(b.chStr)));

    let chartHtml = "";
    if (entries.length > 0) {
      const maxCnt = Math.max(...entries.map((e) => e.cnt), 1);
      const curCh = m.current_channel !== null && m.current_channel !== undefined ? Number(m.current_channel) : null;
      const recCh = m.recommended_channel !== null && m.recommended_channel !== undefined ? Number(m.recommended_channel) : null;
      chartHtml = `<div class="bar-chart" style="--label-w:102px">${entries
        .map((e) => {
          const isCur = curCh !== null && e.ch === curCh;
          const isRec = recCh !== null && e.ch === recCh;
          const fill = isRec ? "fill-green" : isCur ? "fill-accent" : "fill-muted";
          const pct = Math.max(4, Math.round((e.cnt / maxCnt) * 100));
          const tags = [
            isCur ? `<span class="tiny-tag pill-accent">${escapeHtml(L.current)}</span>` : "",
            isRec ? `<span class="tiny-tag pill-green">${escapeHtml(L.best)}</span>` : "",
          ]
            .filter(Boolean)
            .join(" ");
          return `<div class="bar-row">
            <div class="bar-label"><strong>CH ${escapeHtml(e.chStr)}</strong> ${tags}</div>
            <div class="bar-track"><div class="bar-fill ${fill}" style="width:${pct}%"></div></div>
            <div class="bar-val">${escapeHtml(String(e.cnt))}</div>
          </div>`;
        })
        .join("")}</div>`;
    } else {
      chartHtml = `<div class="note-line">${escapeHtml(L.noNetworks)}</div>`;
    }

    let detailsHtml = "";
    if (Array.isArray(m.networks) && m.networks.length > 0) {
      const topNets = m.networks
        .slice()
        .sort((a, b) => (b.signal_pct || 0) - (a.signal_pct || 0))
        .slice(0, 12);
      const rows = topNets
        .map(
          (n) => `<tr>
            <td>${escapeHtml(n.ssid || "(hidden)")}</td>
            <td class="num">${escapeHtml(n.channel !== null && n.channel !== undefined ? String(n.channel) : "—")}</td>
            <td class="num">${escapeHtml(isNum(n.signal_pct) ? `${n.signal_pct}%` : "—")}</td>
            <td>${escapeHtml(n.band || "—")}</td>
          </tr>`
        )
        .join("");
      detailsHtml = `<details class="sub-details">
        <summary>${escapeHtml(L.showNetworks)} (${m.networks.length})</summary>
        <div class="data-table-wrap">
          <table class="data-table">
            <thead><tr><th>SSID</th><th style="text-align:right">${escapeHtml(L.channel)}</th><th style="text-align:right">${escapeHtml(L.signal)}</th><th>${escapeHtml(L.band)}</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      </details>`;
    }

    return `${pills ? `<div class="pill-row">${pills}</div>` : ""}${chartHtml}${detailsHtml}`;
  }

  function renderGatewayPing(m) {
    const L = t().labels;
    const spark = renderSparklineSvg(m.samples_ms, {
      avg: m.avg_ms,
      color: "#38bdf8",
      markSpikes: true,
    });
    const pills = [
      m.target ? kvPill(L.target, m.target) : "",
      kvPill(L.min, fmt(m.min_ms, 1, " ms")),
      kvPill(L.avg, fmt(m.avg_ms, 1, " ms")),
      kvPill(L.max, fmt(m.max_ms, 1, " ms"), isNum(m.max_ms) && m.max_ms >= 40 ? "pill-amber" : ""),
      kvPill(L.jitter, fmt(m.jitter_ms, 1, " ms"), isNum(m.jitter_ms) && m.jitter_ms >= 10 ? "pill-amber" : ""),
      kvPill(L.loss, fmt(m.loss_pct, 0, "%"), isNum(m.loss_pct) && m.loss_pct > 0 ? "pill-red" : "pill-green"),
      kvPill(L.spikes, isNum(m.spikes) ? String(m.spikes) : "—", isNum(m.spikes) && m.spikes > 0 ? "pill-amber" : ""),
    ]
      .filter(Boolean)
      .join("");
    return `${spark}<div class="pill-row">${pills}</div>`;
  }

  function renderInternetPing(m) {
    const L = t().labels;
    const targets = Array.isArray(m.targets) ? m.targets : [];
    const primarySamples = Array.isArray(m.samples_ms)
      ? m.samples_ms
      : targets[0] && Array.isArray(targets[0].samples_ms)
        ? targets[0].samples_ms
        : [];
    const secondarySamples = targets[1] && Array.isArray(targets[1].samples_ms) ? targets[1].samples_ms : null;

    const spark = renderSparklineSvg(primarySamples, {
      avg: m.avg_ms,
      color: "#38bdf8",
      secondary: secondarySamples,
      secondaryColor: "#a78bfa",
      markSpikes: true,
      legendCenter:
        targets.length >= 2
          ? `${targets[0].target || "T1"} / ${targets[1].target || "T2"}`
          : `avg ${fmt(m.avg_ms, 1, " ms")}`,
    });

    let tableHtml = "";
    if (targets.length > 0) {
      const rows = targets
        .map(
          (tgt) => `<tr>
            <td class="mono"><strong>${escapeHtml(tgt.target || "—")}</strong></td>
            <td class="num">${escapeHtml(fmt(tgt.min_ms, 1, " ms"))}</td>
            <td class="num">${escapeHtml(fmt(tgt.avg_ms, 1, " ms"))}</td>
            <td class="num">${escapeHtml(fmt(tgt.max_ms, 1, " ms"))}</td>
            <td class="num">${escapeHtml(fmt(tgt.jitter_ms, 1, " ms"))}</td>
            <td class="num" style="color:${isNum(tgt.loss_pct) && tgt.loss_pct > 0 ? "#fca5a5" : "#86efac"}">${escapeHtml(fmt(tgt.loss_pct, 0, "%"))}</td>
          </tr>`
        )
        .join("");
      tableHtml = `<div class="data-table-wrap">
        <table class="data-table">
          <thead><tr>
            <th>${escapeHtml(L.target)}</th>
            <th style="text-align:right">${escapeHtml(L.min)}</th>
            <th style="text-align:right">${escapeHtml(L.avg)}</th>
            <th style="text-align:right">${escapeHtml(L.max)}</th>
            <th style="text-align:right">${escapeHtml(L.jitter)}</th>
            <th style="text-align:right">${escapeHtml(L.loss)}</th>
          </tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
    }

    const pills = [
      kvPill(L.avg, fmt(m.avg_ms, 1, " ms")),
      kvPill(L.max, fmt(m.max_ms, 1, " ms")),
      kvPill(L.jitter, fmt(m.jitter_ms, 1, " ms")),
      kvPill(L.loss, fmt(m.loss_pct, 0, "%"), isNum(m.loss_pct) && m.loss_pct > 0 ? "pill-red" : "pill-green"),
    ].join("");

    return `${spark}${tableHtml}<div class="pill-row">${pills}</div>`;
  }

  function renderBufferbloat(m) {
    const L = t().labels;
    const idle = isNum(m.idle_avg_ms) ? m.idle_avg_ms : null;
    const loaded = isNum(m.loaded_avg_ms) ? m.loaded_avg_ms : null;
    const delta = isNum(m.delta_ms) ? m.delta_ms : null;
    const grade = String(m.bloat_grade || "—").toUpperCase();
    const scaleMax = Math.max(idle || 0, loaded || 0, 20);
    const idlePct = idle !== null ? Math.max(3, Math.round((idle / scaleMax) * 100)) : 0;
    const loadedPct = loaded !== null ? Math.max(3, Math.round((loaded / scaleMax) * 100)) : 0;
    const loadedFill =
      delta !== null && delta >= 60 ? "fill-red" : delta !== null && delta >= 30 ? "fill-amber" : "fill-green";

    return `<div class="bloat-head">
      <div>
        <div class="stat-tile-label">${escapeHtml(L.delta)}</div>
        <div class="bloat-delta-num">${delta !== null ? `+${escapeHtml(fmt(delta, 1, " ms"))}` : "—"}</div>
        ${m.target ? `<div class="stat-tile-sub mono">${escapeHtml(m.target)}</div>` : ""}
      </div>
      <div class="bloat-grade ${gradeClass(grade)}" title="${escapeHtml(L.grade)}">${escapeHtml(grade)}</div>
    </div>
    <div class="meter-row">
      <div class="meter-head"><span>${escapeHtml(L.idle)}</span><strong>${escapeHtml(fmt(idle, 1, " ms"))}</strong></div>
      <div class="meter-track"><div class="meter-fill fill-accent" style="width:${idlePct}%"></div></div>
    </div>
    <div class="meter-row">
      <div class="meter-head"><span>${escapeHtml(L.loaded)}</span><strong>${escapeHtml(fmt(loaded, 1, " ms"))}</strong></div>
      <div class="meter-track"><div class="meter-fill ${loadedFill}" style="width:${loadedPct}%"></div></div>
    </div>`;
  }

  function renderTraceroute(m) {
    const L = t().labels;
    const hops = Array.isArray(m.hops) ? m.hops : [];
    const maxHopMs = Math.max(
      ...hops.map((h) => (isNum(h.avg_ms) ? h.avg_ms : 0)),
      10
    );
    const jumpHop = isNum(m.max_jump_hop) ? m.max_jump_hop : null;

    const pills = [
      m.target ? kvPill(L.target, m.target) : "",
      isNum(m.router_ms) ? kvPill(L.routerMs, fmt(m.router_ms, 1, " ms")) : "",
      isNum(m.isp_entry_ms) ? kvPill(L.ispMs, fmt(m.isp_entry_ms, 1, " ms")) : "",
      isNum(m.max_jump_ms)
        ? kvPill(L.maxJump, `+${fmt(m.max_jump_ms, 1, " ms")}${jumpHop ? ` (#${jumpHop})` : ""}`, m.max_jump_ms >= 40 ? "pill-amber" : "")
        : "",
    ]
      .filter(Boolean)
      .join("");

    if (hops.length === 0) {
      return `${pills ? `<div class="pill-row">${pills}</div>` : ""}<div class="note-line">${escapeHtml(t().noData)}</div>`;
    }

    let ispTagged = false;
    const rows = hops
      .map((h) => {
        const isTimeout = Boolean(h.timeout) || (!h.ip && !isNum(h.avg_ms));
        const pct = isNum(h.avg_ms) ? Math.max(3, Math.round((h.avg_ms / maxHopMs) * 100)) : 0;
        const tags = [];
        if (h.hop === 1) {
          tags.push(`<span class="tiny-tag pill-accent">${escapeHtml(L.routerTag)}</span>`);
        } else if (!ispTagged && !isTimeout) {
          ispTagged = true;
          tags.push(`<span class="tiny-tag pill-purple">${escapeHtml(L.ispTag)}</span>`);
        }
        if (jumpHop !== null && h.hop === jumpHop && isNum(m.max_jump_ms) && m.max_jump_ms >= 15) {
          tags.push(`<span class="tiny-tag pill-amber">${escapeHtml(L.jumpTag)}</span>`);
        }

        return `<tr>
          <td class="num muted">${escapeHtml(String(h.hop ?? "—"))}</td>
          <td class="mono">${isTimeout ? `<span class="muted">${escapeHtml(L.timeout)}</span>` : escapeHtml(h.ip || "—")}</td>
          <td class="num">${isTimeout ? "—" : escapeHtml(fmt(h.avg_ms, 1, " ms"))}</td>
          <td class="hop-bar-cell">
            <div class="hop-bar-track">
              ${isTimeout ? "" : `<div class="hop-bar-fill ${latencyFillClass(h.avg_ms)}" style="width:${pct}%"></div>`}
            </div>
          </td>
          <td>${tags.join(" ")}</td>
        </tr>`;
      })
      .join("");

    return `${pills ? `<div class="pill-row">${pills}</div>` : ""}
    <div class="data-table-wrap">
      <table class="data-table">
        <thead><tr>
          <th style="text-align:right">${escapeHtml(L.hop)}</th>
          <th>${escapeHtml(L.ip)}</th>
          <th style="text-align:right">${escapeHtml(L.latency)}</th>
          <th>${escapeHtml(L.bar)}</th>
          <th>${escapeHtml(L.tag)}</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
  }

  function renderDnsBench(m) {
    const L = t().labels;
    const results = Array.isArray(m.results) ? m.results.slice() : [];
    results.sort((a, b) => {
      const av = isNum(a.avg_ms) ? a.avg_ms : Number.POSITIVE_INFINITY;
      const bv = isNum(b.avg_ms) ? b.avg_ms : Number.POSITIVE_INFINITY;
      return av - bv;
    });

    const pills = [
      m.fastest_label ? kvPill(L.fastest, `${m.fastest_label} (${fmt(m.fastest_ms, 1, " ms")})`, "pill-green") : "",
      m.system_dns ? kvPill(L.system, m.system_dns, "pill-accent") : "",
    ]
      .filter(Boolean)
      .join("");

    if (results.length === 0) {
      return `${pills ? `<div class="pill-row">${pills}</div>` : ""}<div class="note-line">${escapeHtml(t().noData)}</div>`;
    }

    const maxMs = Math.max(...results.map((r) => (isNum(r.avg_ms) ? r.avg_ms : 0)), 10);
    const fastestIp = m.fastest_ip || (results[0] && results[0].ip);

    const bars = results
      .map((r) => {
        const isFastest = fastestIp && r.ip === fastestIp && isNum(r.avg_ms);
        const isSys = Boolean(r.is_system);
        const fill = !isNum(r.avg_ms) ? "fill-red" : isFastest ? "fill-green" : isSys ? "fill-accent" : "fill-muted";
        const pct = isNum(r.avg_ms) ? Math.max(4, Math.round((r.avg_ms / maxMs) * 100)) : 0;
        const badges = [
          isFastest ? `<span class="tiny-tag pill-green">${escapeHtml(L.fastest)}</span>` : "",
          isSys ? `<span class="tiny-tag pill-accent">${escapeHtml(L.system)}</span>` : "",
          r.failures > 0 ? `<span class="tiny-tag pill-red">${escapeHtml(`${r.failures} ${L.failures}`)}</span>` : "",
        ]
          .filter(Boolean)
          .join(" ");

        return `<div class="bar-row" style="--label-w:145px">
          <div class="bar-label" title="${escapeHtml(`${r.label || ""} (${r.ip || ""})`)}">
            <strong>${escapeHtml(r.label || r.ip || "—")}</strong> ${badges}
          </div>
          <div class="bar-track"><div class="bar-fill ${fill}" style="width:${pct}%"></div></div>
          <div class="bar-val">${escapeHtml(isNum(r.avg_ms) ? fmt(r.avg_ms, 1, " ms") : "ERR")}</div>
        </div>`;
      })
      .join("");

    return `${pills ? `<div class="pill-row">${pills}</div>` : ""}<div class="bar-chart">${bars}</div>`;
  }

  function renderSpeedTest(m) {
    const L = t().labels;
    const tiles = `<div class="speed-pair">
      <div class="speed-tile down">
        <div class="speed-dir">↓ ${escapeHtml(L.download)}</div>
        <div class="speed-num">${escapeHtml(isNum(m.download_mbps) ? fmt(m.download_mbps, 1) : "—")}<span class="speed-unit">Mbps</span></div>
      </div>
      <div class="speed-tile up">
        <div class="speed-dir">↑ ${escapeHtml(L.upload)}</div>
        <div class="speed-num">${escapeHtml(isNum(m.upload_mbps) ? fmt(m.upload_mbps, 1) : "—")}<span class="speed-unit">Mbps</span></div>
      </div>
    </div>`;

    const pills = [
      kvPill(L.ttfb, fmt(m.ttfb_ms, 1, " ms")),
      isNum(m.download_bytes) ? kvPill(`↓ ${L.payload}`, fmtBytesMb(m.download_bytes)) : "",
      isNum(m.upload_bytes) ? kvPill(`↑ ${L.payload}`, fmtBytesMb(m.upload_bytes)) : "",
    ]
      .filter(Boolean)
      .join("");

    return `${tiles}<div class="pill-row">${pills}</div>`;
  }

  function renderBandwidth(m) {
    const L = t().labels;
    const tiles = `<div class="stat-grid">
      ${statTile(L.downRate, isNum(m.down_kbps) ? `${fmt(m.down_kbps, 1)} kbps` : "—")}
      ${statTile(L.upRate, isNum(m.up_kbps) ? `${fmt(m.up_kbps, 1)} kbps` : "—")}
    </div>`;
    const pills = [
      m.interface ? kvPill(L.iface, m.interface) : "",
      isNum(m.sample_seconds) ? kvPill(L.sampleWindow, `${fmt(m.sample_seconds, 1)}s`) : "",
    ]
      .filter(Boolean)
      .join("");

    const procs = Array.isArray(m.top_processes) ? m.top_processes : [];
    let procHtml = "";
    if (procs.length > 0) {
      const maxConn = Math.max(...procs.map((p) => Number(p.connections) || 0), 1);
      procHtml = `<div>
        <div class="stat-tile-label" style="margin-bottom:6px">${escapeHtml(L.topProcs)}</div>
        <div class="bar-chart" style="--label-w:140px">
          ${procs
            .map((p) => {
              const cnt = Number(p.connections) || 0;
              const pct = Math.max(4, Math.round((cnt / maxConn) * 100));
              return `<div class="bar-row">
                <div class="bar-label" title="${escapeHtml(p.name || "unknown")}"><strong>${escapeHtml(p.name || "unknown")}</strong></div>
                <div class="bar-track"><div class="bar-fill fill-accent" style="width:${pct}%"></div></div>
                <div class="bar-val">${escapeHtml(`${cnt} ${L.conns}`)}</div>
              </div>`;
            })
            .join("")}
        </div>
      </div>`;
    } else {
      procHtml = `<div class="note-line">${escapeHtml(L.noProcs)}</div>`;
    }

    return `${tiles}${pills ? `<div class="pill-row">${pills}</div>` : ""}${procHtml}`;
  }

  function renderCheckBody(result) {
    const m = result.metrics || {};
    let html = "";
    switch (result.id) {
      case "wifi_link":
        html = renderWifiLink(m);
        break;
      case "channel_scan":
        html = renderChannelScan(m);
        break;
      case "gateway_ping":
        html = renderGatewayPing(m);
        break;
      case "internet_ping":
        html = renderInternetPing(m);
        break;
      case "bufferbloat":
        html = renderBufferbloat(m);
        break;
      case "traceroute":
        html = renderTraceroute(m);
        break;
      case "dns_bench":
        html = renderDnsBench(m);
        break;
      case "speed_test":
        html = renderSpeedTest(m);
        break;
      case "bandwidth":
        html = renderBandwidth(m);
        break;
      default:
        html = `<div class="note-line">${escapeHtml(t().noData)}</div>`;
    }

    if (result.error) {
      html += `<div class="error-box">${escapeHtml(result.error)}</div>`;
    }
    return html;
  }

  /* -------- Top-level UI Rendering -------- */

  function renderStaticText() {
    const dict = t();
    document.documentElement.lang = state.lang === "zh" ? "zh-CN" : "en";
    el.brandSubtitle.textContent = dict.subtitle;
    el.exportLabel.textContent = dict.exportLabel;
    el.btnQuickLabel.textContent = state.running ? dict.runningBtn : dict.quickRun;
    el.btnRunLabel.textContent = state.running
      ? dict.runningBtn
      : state.selectedIds.size === state.availableChecks.length
        ? dict.runAll
        : dict.runSelected;
    el.selectorTitle.textContent = dict.selectorTitle;
    el.btnSelectAll.textContent = dict.selectAll;
    el.btnClearAll.textContent = dict.clearAll;
    el.emptyTitle.textContent = dict.emptyTitle;
    el.emptyDesc.textContent = dict.emptyDesc;
    el.emptyRun.textContent = dict.runAll;
    el.emptyQuick.textContent = dict.quickRun;
    el.scoreLabel.textContent = dict.scoreLabel;
    el.heroEyebrow.textContent = dict.heroEyebrow;
    el.findingsTitle.textContent = dict.findingsTitle;
    el.cardsTitle.textContent = dict.cardsTitle;
    el.cardsSubtitle.textContent = dict.cardsSubtitle;
    el.footerText.textContent = dict.footer;

    const langPills = el.langToggle.querySelectorAll(".lang-pill");
    langPills.forEach((pill) => {
      pill.classList.toggle("active", pill.dataset.lang === state.lang);
    });
  }

  function renderCheckPills() {
    el.selectorCount.textContent = `${state.selectedIds.size} / ${state.availableChecks.length}`;
    el.checkPills.innerHTML = state.availableChecks
      .map((chk) => {
        const selected = state.selectedIds.has(chk.id);
        const label = checkLabel(chk.id, chk.name);
        return `<button type="button" class="check-pill ${selected ? "selected" : ""}" data-check-id="${escapeHtml(chk.id)}" aria-pressed="${selected}">
          <span class="pill-dot"></span>
          <span>${escapeHtml(label)}</span>
        </button>`;
      })
      .join("");

    const canRun = !state.running && state.selectedIds.size > 0;
    el.btnRun.disabled = !canRun;
    el.btnQuick.disabled = !canRun;
    el.emptyRun.disabled = !canRun;
    el.emptyQuick.disabled = !canRun;
  }

  function renderExportButtons() {
    const enabled = Boolean(state.runId && state.report && !state.running);
    el.exportJson.disabled = !enabled;
    el.exportMd.disabled = !enabled;
    el.exportHtml.disabled = !enabled;
  }

  function renderProgress() {
    if (state.progressPhase === "idle") {
      el.progressPanel.hidden = true;
      return;
    }
    el.progressPanel.hidden = false;
    el.progressDot.className = "pulse-dot";
    if (state.progressPhase === "done") el.progressDot.classList.add("done");
    if (state.progressPhase === "error") el.progressDot.classList.add("error");

    el.progressText.textContent = state.progressMessage || t().preparing;
    const total = Math.max(state.totalPlanned, state.completedCount, 1);
    el.progressCount.textContent = `${state.completedCount} / ${total}`;
    const pct =
      state.progressPhase === "done"
        ? 100
        : Math.min(98, Math.round((state.completedCount / total) * 100));
    el.progressFill.style.width = `${pct}%`;

    if (state.startedAt > 0) {
      const elapsed = ((Date.now() - state.startedAt) / 1000).toFixed(1);
      el.progressElapsed.textContent = `${elapsed}s`;
    }
  }

  function renderHero() {
    if (!state.report) {
      el.heroCard.hidden = true;
      return;
    }
    const r = state.report;
    const dict = t();
    el.heroCard.hidden = false;
    el.gradeBadge.textContent = r.grade || "—";
    el.gradeBadge.className = `grade-badge ${gradeClass(r.grade)}`;
    el.scoreValue.textContent = isNum(r.score) ? String(r.score) : "—";
    el.heroHeadline.textContent = r.headline || "—";

    const meta = [
      `<span class="meta-chip"><span>${escapeHtml(dict.host)}:</span><strong>${escapeHtml(r.hostname || "—")}</strong></span>`,
      `<span class="meta-chip"><span>${escapeHtml(dict.os)}:</span><strong>${escapeHtml(r.os_info || "—")}</strong></span>`,
      `<span class="meta-chip"><span>${escapeHtml(dict.time)}:</span><strong>${escapeHtml(fmtTime(r.timestamp))}</strong></span>`,
      `<span class="meta-chip"><span>${escapeHtml(dict.checksCount)}:</span><strong>${escapeHtml(String((r.checks || []).length))}</strong></span>`,
    ];
    el.heroMeta.innerHTML = meta.join("");

    const findings = Array.isArray(r.findings) ? r.findings : [];
    el.findingsCount.textContent = String(findings.length);
    if (findings.length === 0) {
      el.findingsList.innerHTML = `<div class="findings-empty">${escapeHtml(dict.noFindings)}</div>`;
      return;
    }

    el.findingsList.innerHTML = findings
      .map((f) => {
        const sevKey = String(f.severity || "info").toLowerCase();
        const sevClass = ["high", "medium", "low", "info"].includes(sevKey) ? `sev-${sevKey}` : "sev-info";
        const sevText = dict.severity[sevKey] || sevKey.toUpperCase();
        return `<article class="finding-item ${sevClass}">
          <span class="sev-pill">${escapeHtml(sevText)}</span>
          <div>
            <div>
              <span class="finding-title">${escapeHtml(f.title || "")}</span>
              ${f.category ? `<span class="finding-cat">[${escapeHtml(f.category)}]</span>` : ""}
            </div>
            ${f.detail ? `<div class="finding-detail">${escapeHtml(f.detail)}</div>` : ""}
            ${f.recommendation ? `<div class="finding-rec"><strong>${escapeHtml(dict.recommendation)}:</strong> ${escapeHtml(f.recommendation)}</div>` : ""}
          </div>
        </article>`;
      })
      .join("");
  }

  function renderCards() {
    const ids = state.runOrder.length
      ? state.runOrder
      : Object.keys(state.resultsById);

    if (ids.length === 0) {
      el.resultsSection.hidden = true;
      el.emptyState.hidden = Boolean(state.running || state.report);
      return;
    }

    el.emptyState.hidden = true;
    el.resultsSection.hidden = false;

    const dict = t();
    el.cardsGrid.innerHTML = ids
      .map((id) => {
        const meta = state.availableChecks.find((c) => c.id === id);
        const result = state.resultsById[id];
        const isRunning = state.runningCheckId === id && !result;
        const title = checkLabel(id, (result && result.name) || (meta && meta.name) || id);

        if (!result) {
          const badgeClass = isRunning ? "status-running" : "status-pending";
          const badgeText = isRunning ? dict.status.running : dict.status.pending;
          return `<article class="check-card ${isRunning ? "is-running" : ""}" data-card-id="${escapeHtml(id)}">
            <div class="card-head">
              <div class="card-title-wrap">
                <h4 class="card-title">${escapeHtml(title)}</h4>
                <span class="card-id">${escapeHtml(id)}</span>
              </div>
              <div class="card-badges">
                <span class="status-badge ${badgeClass}">${escapeHtml(badgeText)}</span>
              </div>
            </div>
            <div class="card-body">
              <div class="running-placeholder">
                ${isRunning ? '<span class="spinner" aria-hidden="true"></span>' : ""}
                <span>${escapeHtml(isRunning ? dict.inProgress : dict.waiting)}</span>
              </div>
            </div>
          </article>`;
        }

        const st = String(result.status || "ok").toLowerCase();
        const stClass = ["ok", "warn", "fail", "error", "skipped"].includes(st)
          ? `status-${st}`
          : "status-ok";
        const stLabel = dict.status[st] || st.toUpperCase();
        const dur = isNum(result.duration_ms) && result.duration_ms > 0 ? `${result.duration_ms} ms` : "";

        return `<article class="check-card ${stClass}" data-card-id="${escapeHtml(id)}">
          <div class="card-head">
            <div class="card-title-wrap">
              <h4 class="card-title">${escapeHtml(title)}</h4>
              <span class="card-id">${escapeHtml(id)}</span>
            </div>
            <div class="card-badges">
              ${dur ? `<span class="duration-tag">${escapeHtml(dur)}</span>` : ""}
              <span class="status-badge ${stClass}">${escapeHtml(stLabel)}</span>
            </div>
          </div>
          ${result.summary ? `<div class="card-summary">${escapeHtml(result.summary)}</div>` : ""}
          <div class="card-body">${renderCheckBody(result)}</div>
        </article>`;
      })
      .join("");
  }

  function renderAll() {
    renderStaticText();
    renderCheckPills();
    renderExportButtons();
    renderProgress();
    renderHero();
    renderCards();
  }

  /* -------- Live Diagnostics Flow -------- */

  function stopStream() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    if (state.elapsedTimer) {
      clearInterval(state.elapsedTimer);
      state.elapsedTimer = null;
    }
  }

  async function startRun(quick) {
    if (state.running) return;
    const selected = state.availableChecks
      .map((c) => c.id)
      .filter((id) => state.selectedIds.has(id));

    if (selected.length === 0) {
      showError(t().noChecksSelected);
      return;
    }

    stopStream();
    showError("");

    state.running = true;
    state.runId = null;
    state.report = null;
    state.resultsById = {};
    state.runOrder = selected.slice();
    state.runningCheckId = null;
    state.totalPlanned = selected.length;
    state.completedCount = 0;
    state.startedAt = Date.now();
    state.progressPhase = "running";
    state.progressMessage = t().preparing;
    renderAll();

    state.elapsedTimer = setInterval(() => {
      if (state.running && state.startedAt > 0) {
        el.progressElapsed.textContent = `${((Date.now() - state.startedAt) / 1000).toFixed(1)}s`;
      }
    }, 100);

    const isAll = selected.length === state.availableChecks.length;
    try {
      const resp = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          checks: isAll ? null : selected,
          quick: Boolean(quick),
        }),
      });
      if (!resp.ok) {
        const errText = await resp.text().catch(() => "");
        throw new Error(`${t().apiError} (${resp.status})${errText ? `: ${errText}` : ""}`);
      }
      const data = await resp.json();
      if (!data.run_id) {
        throw new Error(`${t().apiError}: missing run_id`);
      }
      state.runId = data.run_id;
      openEventStream(data.run_id);
    } catch (err) {
      stopStream();
      state.running = false;
      state.progressPhase = "error";
      state.progressMessage = t().runFailed;
      showError(err && err.message ? err.message : t().runFailed);
      renderAll();
    }
  }

  function openEventStream(runId) {
    const es = new EventSource(`/api/stream?run_id=${encodeURIComponent(runId)}`);
    state.eventSource = es;

    es.addEventListener("check_start", (ev) => {
      try {
        const data = JSON.parse(ev.data);
        const cid = data.id;
        if (cid && !state.runOrder.includes(cid)) {
          state.runOrder.push(cid);
        }
        state.runningCheckId = cid || null;
        if (isNum(data.total) && data.total > 0) {
          state.totalPlanned = data.total;
        }
        state.progressPhase = "running";
        state.progressMessage = `${t().runningCheck}: ${checkLabel(cid, data.name)}`;
        renderProgress();
        renderCards();
      } catch {
        // Ignore malformed event payload.
      }
    });

    es.addEventListener("check_done", (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data && data.id) {
          if (!state.runOrder.includes(data.id)) {
            state.runOrder.push(data.id);
          }
          state.resultsById[data.id] = data;
          if (state.runningCheckId === data.id) {
            state.runningCheckId = null;
          }
          state.completedCount = Object.keys(state.resultsById).length;
        }
        renderProgress();
        renderCards();
      } catch {
        // Ignore malformed event payload.
      }
    });

    es.addEventListener("report_done", (ev) => {
      try {
        const report = JSON.parse(ev.data);
        state.report = report;
        if (Array.isArray(report.checks)) {
          report.checks.forEach((chk) => {
            if (chk && chk.id) {
              if (!state.runOrder.includes(chk.id)) {
                state.runOrder.push(chk.id);
              }
              state.resultsById[chk.id] = chk;
            }
          });
          state.completedCount = Object.keys(state.resultsById).length;
          state.totalPlanned = Math.max(state.totalPlanned, state.completedCount);
        }
      } catch {
        // Keep partial results if report payload fails to parse.
      } finally {
        stopStream();
        state.running = false;
        state.runningCheckId = null;
        state.progressPhase = "done";
        state.progressMessage = t().completed;
        renderAll();
      }
    });

    es.addEventListener("run_error", (ev) => {
      let msg = t().runFailed;
      try {
        const data = JSON.parse(ev.data);
        if (data && data.error) msg = `${t().runFailed}: ${data.error}`;
      } catch {
        // Default error message.
      }
      stopStream();
      state.running = false;
      state.runningCheckId = null;
      state.progressPhase = "error";
      state.progressMessage = t().runFailed;
      showError(msg);
      renderAll();
    });

    es.onerror = () => {
      if (!state.running) return;
      stopStream();
      state.running = false;
      state.runningCheckId = null;
      state.progressPhase = "error";
      state.progressMessage = t().sseDisconnected;
      showError(t().sseDisconnected);
      renderAll();
    };
  }

  function exportReport(format) {
    if (!state.runId || !state.report) return;
    const url = `/api/report?run_id=${encodeURIComponent(state.runId)}&format=${encodeURIComponent(format)}`;
    const link = document.createElement("a");
    link.href = url;
    link.download = `netpulse-report.${format}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
  }

  async function loadChecksMeta() {
    try {
      const resp = await fetch("/api/checks");
      if (!resp.ok) return;
      const list = await resp.json();
      if (Array.isArray(list) && list.length > 0) {
        state.availableChecks = list;
        state.selectedIds = new Set(
          list.filter((c) => c.default_enabled !== false).map((c) => c.id)
        );
        renderAll();
      }
    } catch {
      // Keep fallback metadata so the UI stays usable.
    }
  }

  /* -------- Event Listeners -------- */

  el.langToggle.addEventListener("click", () => {
    state.lang = state.lang === "zh" ? "en" : "zh";
    saveLang(state.lang);
    if (state.progressPhase === "done") state.progressMessage = t().completed;
    renderAll();
  });

  el.checkPills.addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-check-id]");
    if (!btn) return;
    const cid = btn.dataset.checkId;
    if (state.selectedIds.has(cid)) {
      state.selectedIds.delete(cid);
    } else {
      state.selectedIds.add(cid);
    }
    showError("");
    renderStaticText();
    renderCheckPills();
  });

  el.btnSelectAll.addEventListener("click", () => {
    state.selectedIds = new Set(state.availableChecks.map((c) => c.id));
    showError("");
    renderStaticText();
    renderCheckPills();
  });

  el.btnClearAll.addEventListener("click", () => {
    state.selectedIds.clear();
    renderStaticText();
    renderCheckPills();
  });

  el.btnRun.addEventListener("click", () => startRun(false));
  el.btnQuick.addEventListener("click", () => startRun(true));
  el.emptyRun.addEventListener("click", () => startRun(false));
  el.emptyQuick.addEventListener("click", () => startRun(true));

  [el.exportJson, el.exportMd, el.exportHtml].forEach((btn) => {
    btn.addEventListener("click", () => exportReport(btn.dataset.format));
  });

  renderAll();
  loadChecksMeta();
})();
