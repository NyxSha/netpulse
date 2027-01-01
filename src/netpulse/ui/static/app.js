/* NetPulse v0.2.0 — Precision Network Instrument Client (Zero dependencies) */
(() => {
  "use strict";

  const FALLBACK_CHECKS = [
    { id: "wifi_link", name: "Wi-Fi Link", default_enabled: true },
    { id: "channel_scan", name: "Channel Overlap", default_enabled: true },
    { id: "gateway_ping", name: "Gateway Ping & Jitter", default_enabled: true },
    { id: "internet_ping", name: "Internet Ping", default_enabled: true },
    { id: "bufferbloat", name: "Bufferbloat", default_enabled: true },
    { id: "traceroute", name: "Traceroute", default_enabled: true },
    { id: "net_env", name: "IPv6, NAT & Path MTU", default_enabled: true },
    { id: "dns_bench", name: "DNS Benchmark", default_enabled: true },
    { id: "speed_test", name: "Speed Test", default_enabled: true },
    { id: "bandwidth", name: "Background Traffic", default_enabled: true },
  ];

  const FALLBACK_PROFILES = [
    { id: "full", name: "Full Audit", quick: false, checks: null },
    { id: "quick", name: "Quick Check", quick: true, checks: null },
    { id: "gaming", name: "Gaming & Calls", quick: false, checks: ["wifi_link", "gateway_ping", "internet_ping", "bufferbloat", "traceroute", "net_env"] },
    { id: "wifi", name: "Wi-Fi & Radio", quick: false, checks: ["wifi_link", "channel_scan", "gateway_ping", "speed_test"] },
    { id: "isp", name: "ISP Evidence", quick: false, checks: ["gateway_ping", "internet_ping", "traceroute", "net_env", "bufferbloat", "dns_bench", "speed_test"] },
  ];

  const I18N = {
    en: {
      subtitle: "Network & Wi-Fi Bottleneck Diagnostics",
      tabDiagnose: "Diagnose",
      tabWatch: "Live Monitor",
      tabHistory: "History",
      redact: "Redact",
      redactedToast: "Privacy redaction ON — SSID, BSSID, IPs & hostname masked.",
      unredactedToast: "Privacy redaction OFF.",
      modules: "Modules",
      quick: "Quick",
      cancel: "Cancel",
      runBtn: "Run Diagnostics",
      runningBtn: "Running...",
      selectorTitle: "Select Diagnostic Modules",
      all: "All",
      clear: "Clear",
      preparing: "Preparing diagnostics...",
      runningCheck: "Running",
      completed: "Diagnostics completed",
      cancelled: "Diagnostics cancelled",
      runFailed: "Diagnostics failed",
      sseDisconnected: "Live stream disconnected.",
      noChecks: "Please select at least one module.",
      emptyTitle: "Pinpoint where your network slows down",
      emptyDesc: "Run a zero-dependency full audit covering Wi-Fi RF overlap, gateway vs. ISP latency, bidirectional bufferbloat, Path MTU, CGNAT, DNS hijacking, and multi-stream throughput.",
      emptyRun: "Run Full Audit",
      emptyQuick: "Quick Check",
      topologyTitle: "End-to-End Network Path",
      scoreLabel: "Network Score",
      verdictEyebrow: "Overall Verdict",
      exportLabel: "Export",
      copyIsp: "Copy ISP",
      ispTicket: "ISP Ticket",
      copiedIsp: "ISP evidence report copied to clipboard.",
      workloadsTitle: "Workload Readiness",
      findingsTitle: "Root Causes & Action Plan",
      findingsHint: "Sorted by severity",
      noFindings: "No bottlenecks detected — your connection looks healthy.",
      rec: "Recommendation",
      cardsTitle: "Module Telemetry",
      cardsSubtitle: "Interactive measurements",
      footer: "NetPulse — 100% local, zero external runtime dependencies.",
      watchTitle: "Live Connection Monitor",
      watchSubtitle: "Continuous gateway & internet latency tracking with automatic micro-outage logging.",
      watchTarget: "Target",
      watchInterval: "Interval",
      watchStart: "Start Monitor",
      watchStop: "Stop Monitor",
      watchChart: "Rolling Latency Timeline",
      watchIncTitle: "Outage & Lag Burst Log",
      watchNoInc: "No micro-outages or lag bursts detected in this session.",
      histTitle: "Diagnostic History & Score Trend",
      histSubtitle: "Stored locally in SQLite (~/.netpulse/history.db). Pin any run as your baseline to measure improvements.",
      histRefresh: "Refresh",
      histTableTitle: "Saved Runs",
      histEmpty: "No saved runs yet. Complete a diagnostic run to track trends over time.",
      compareTitle: "Before vs. After Comparison",
      close: "Close",
      view: "View",
      pin: "Pin",
      pinned: "Pinned",
      compare: "Compare",
      del: "Delete",
      subResp: "Responsiveness",
      subStab: "Stability",
      subSpeed: "Throughput",
      vsBaseline: "vs baseline",
      ledgerDown: "Download",
      ledgerUp: "Upload",
      ledgerIdle: "Idle Ping",
      ledgerBloat: "Bufferbloat",
      ledgerWifi: "Wi-Fi Link",
      ledgerStack: "Stack / MTU",
      checkNames: {
        wifi_link: "Wi-Fi Link",
        channel_scan: "Channel Overlap",
        gateway_ping: "Gateway Ping & Jitter",
        internet_ping: "Internet Ping",
        bufferbloat: "Bufferbloat",
        traceroute: "Traceroute",
        net_env: "IPv6, NAT & Path MTU",
        dns_bench: "DNS Benchmark",
        speed_test: "Speed Test",
        bandwidth: "Background Traffic",
      },
      profileNames: {
        full: "Full Audit",
        quick: "Quick Check",
        gaming: "Gaming & Calls",
        wifi: "Wi-Fi & Radio",
        isp: "ISP Evidence",
      },
      status: { ok: "OK", warn: "WARN", fail: "FAIL", error: "ERROR", skipped: "SKIPPED", running: "RUNNING", pending: "PENDING" },
      severity: { high: "HIGH", medium: "MEDIUM", low: "LOW", info: "INFO" },
      labels: {
        host: "Host", os: "OS", time: "Time", modules: "Modules",
        band: "Band", channel: "Channel", width: "Width", signal: "Signal", rssi: "Est. RSSI",
        rx: "Rx Rate", tx: "Tx Rate", adapter: "Adapter", radio: "Radio", auth: "Security",
        gen: "Gen", ssid: "SSID", bssid: "BSSID",
        currentCh: "Current", bestCh: "Recommended", coCh: "Co-Ch", adj: "Adj",
        showNets: "Show nearby APs", noNets: "No nearby APs found.",
        idle: "Idle", dlLoad: "Download Load", ulLoad: "Upload Load", delta: "Worst Delta",
        culprit: "Culprit", culpritLocal: "Local Wi-Fi / Router", culpritIsp: "ISP Modem / WAN",
        culpritNone: "Healthy", sqmRec: "Suggested SQM limits (90%)",
        down: "Download", up: "Upload", ttfb: "TTFB", streams: "Streams", edge: "Edge",
        ipv4: "IPv4", ipv6: "IPv6", nat: "NAT Type", mtu: "Path MTU", stack: "Preferred",
        dnssec: "DNSSEC", hijack: "Hijack Check", doh: "Cloudflare DoH",
        clean: "Clean", hijacked: "HIJACKED", supported: "Supported", noData: "No extra data",
        topProcs: "Top Processes", noProcs: "No active external TCP connections.",
        conns: "TCP", waiting: "Waiting...", measuring: "Measuring...",
      },
    },
    tr: {
      subtitle: "Ağ ve Wi-Fi Darboğaz Tanı Aracı",
      tabDiagnose: "Tanılama",
      tabWatch: "Canlı İzleme",
      tabHistory: "Geçmiş",
      redact: "Gizle",
      redactedToast: "Gizlilik modu AÇIK — SSID, BSSID, IP ve bilgisayar adı maskelendi.",
      unredactedToast: "Gizlilik modu KAPALI.",
      modules: "Modüller",
      quick: "Hızlı",
      cancel: "İptal",
      runBtn: "Tanılamayı Başlat",
      runningBtn: "Çalışıyor...",
      selectorTitle: "Tanılama Modüllerini Seçin",
      all: "Tümü",
      clear: "Temizle",
      preparing: "Tanılama hazırlanıyor...",
      runningCheck: "Çalışıyor",
      completed: "Tanılama tamamlandı",
      cancelled: "Tanılama iptal edildi",
      runFailed: "Tanılama başarısız",
      sseDisconnected: "Canlı akış bağlantısı kesildi.",
      noChecks: "Lütfen en az bir modül seçin.",
      emptyTitle: "Ağınızın nerede yavaşladığını tespit edin",
      emptyDesc: "Wi-Fi RF spektrum çakışması, ağ geçidi vs. ISS gecikmesi, çift yönlü bufferbloat, Path MTU, CGNAT, DNS ele geçirme ve çoklu akış hız testi.",
      emptyRun: "Tam Denetim Başlat",
      emptyQuick: "Hızlı Kontrol",
      topologyTitle: "Uçtan Uca Ağ Yolu",
      scoreLabel: "Ağ Puanı",
      verdictEyebrow: "Genel Değerlendirme",
      exportLabel: "Dışa Aktar",
      copyIsp: "ISS Kopyala",
      ispTicket: "ISS Raporu",
      copiedIsp: "ISS destek kanıt raporu panoya kopyalandı.",
      workloadsTitle: "Kullanım Uygunluğu",
      findingsTitle: "Kök Nedenler ve Eylem Planı",
      findingsHint: "Önem sırasına göre",
      noFindings: "Darboğaz bulunamadı — bağlantınız sağlıklı görünüyor.",
      rec: "Öneri",
      cardsTitle: "Modül Telemetrisi",
      cardsSubtitle: "Etkileşimli ölçümler",
      footer: "NetPulse — %100 yerel, sıfır harici çalışma zamanı bağımlılığı.",
      watchTitle: "Canlı Bağlantı İzleyici",
      watchSubtitle: "Otomatik mikro-kesinti kaydıyla sürekli ağ geçidi ve internet gecikme takibi.",
      watchTarget: "Hedef",
      watchInterval: "Aralık",
      watchStart: "İzlemeyi Başlat",
      watchStop: "Durdur",
      watchChart: "Anlık Gecikme Zaman Çizelgesi",
      watchIncTitle: "Kesinti ve Gecikme Patlaması Kaydı",
      watchNoInc: "Bu oturumda kesinti veya gecikme patlaması algılanmadı.",
      histTitle: "Tanılama Geçmişi ve Puan Trendi",
      histSubtitle: "Yerel SQLite (~/.netpulse/history.db) üzerinde saklanır. İyileşmeleri ölçmek için bir testi sabitleyin.",
      histRefresh: "Yenile",
      histTableTitle: "Kayıtlı Testler",
      histEmpty: "Henüz kayıtlı test yok. Trendleri görmek için bir tanılama çalıştırın.",
      compareTitle: "Önce / Sonra Karşılaştırması",
      close: "Kapat",
      view: "Aç",
      pin: "Sabitle",
      pinned: "Sabit",
      compare: "Kıyasla",
      del: "Sil",
      subResp: "Tepkisellik",
      subStab: "Kararlılık",
      subSpeed: "Kapasite",
      vsBaseline: "baz farkı",
      ledgerDown: "İndirme",
      ledgerUp: "Yükleme",
      ledgerIdle: "Boşta Ping",
      ledgerBloat: "Bufferbloat",
      ledgerWifi: "Wi-Fi Bağlantısı",
      ledgerStack: "Yığın / MTU",
      checkNames: {
        wifi_link: "Wi-Fi Bağlantısı",
        channel_scan: "Kanal Çakışması",
        gateway_ping: "Ağ Geçidi Ping & Jitter",
        internet_ping: "İnternet Ping",
        bufferbloat: "Bufferbloat",
        traceroute: "Yol İzleme (Traceroute)",
        net_env: "IPv6, NAT ve Path MTU",
        dns_bench: "DNS Testi",
        speed_test: "Hız Testi",
        bandwidth: "Arka Plan Trafiği",
      },
      profileNames: {
        full: "Tam Denetim",
        quick: "Hızlı Kontrol",
        gaming: "Oyun & Arama",
        wifi: "Wi-Fi & Radyo",
        isp: "ISS Kanıtı",
      },
      status: { ok: "OK", warn: "UYARI", fail: "HATA", error: "HATA", skipped: "ATLANDI", running: "ÇALIŞIYOR", pending: "BEKLİYOR" },
      severity: { high: "YÜKSEK", medium: "ORTA", low: "DÜŞÜK", info: "BİLGİ" },
      labels: {
        host: "Cihaz", os: "Sistem", time: "Zaman", modules: "Modül",
        band: "Bant", channel: "Kanal", width: "Genişlik", signal: "Sinyal", rssi: "Tahm. RSSI",
        rx: "İndirme Hızı", tx: "Gönderme Hızı", adapter: "Adaptör", radio: "Radyo", auth: "Güvenlik",
        gen: "Nesil", ssid: "SSID", bssid: "BSSID",
        currentCh: "Mevcut", bestCh: "Önerilen", coCh: "Aynı K.", adj: "Komşu",
        showNets: "Yakındaki ağları göster", noNets: "Yakında ağ bulunamadı.",
        idle: "Boşta", dlLoad: "İndirme Yükü", ulLoad: "Yükleme Yükü", delta: "En Yüksek Fark",
        culprit: "Kaynak", culpritLocal: "Yerel Wi-Fi / Yönlendirici", culpritIsp: "ISS Modem / WAN",
        culpritNone: "Sağlıklı", sqmRec: "Önerilen SQM sınırları (%90)",
        down: "İndirme", up: "Yükleme", ttfb: "TTFB", streams: "Akış", edge: "Sunucu",
        ipv4: "IPv4", ipv6: "IPv6", nat: "NAT Türü", mtu: "Path MTU", stack: "Tercih",
        dnssec: "DNSSEC", hijack: "Yönlendirme", doh: "Cloudflare DoH",
        clean: "Temiz", hijacked: "ELE GEÇİRİLDİ", supported: "Destekleniyor", noData: "Ek veri yok",
        topProcs: "En Aktif Süreçler", noProcs: "Aktif dış TCP bağlantısı yok.",
        conns: "TCP", waiting: "Bekleniyor...", measuring: "Ölçülüyor...",
      },
    },
    zh: {
      subtitle: "本地网络与 Wi-Fi 瓶颈诊断仪器",
      tabDiagnose: "诊断",
      tabWatch: "实时监控",
      tabHistory: "历史记录",
      redact: "脱敏",
      redactedToast: "隐私脱敏已开启 — 已隐藏 SSID、BSSID、IP 和主机名。",
      unredactedToast: "隐私脱敏已关闭。",
      modules: "模块",
      quick: "快速",
      cancel: "取消",
      runBtn: "开始诊断",
      runningBtn: "运行中...",
      selectorTitle: "选择诊断模块",
      all: "全选",
      clear: "清空",
      preparing: "正在准备诊断...",
      runningCheck: "正在运行",
      completed: "诊断完成",
      cancelled: "已取消诊断",
      runFailed: "诊断失败",
      sseDisconnected: "实时流连接已断开。",
      noChecks: "请至少选择一个诊断模块。",
      emptyTitle: "精准定位网络变慢的根源",
      emptyDesc: "零依赖全面体检：Wi-Fi 频谱重叠、网关与运营商延迟对比、双向缓冲区膨胀、Path MTU、CGNAT、DNS 劫持检测及多线程测速。",
      emptyRun: "运行全面体检",
      emptyQuick: "快速检测",
      topologyTitle: "端到端网络路径",
      scoreLabel: "网络综合评分",
      verdictEyebrow: "总体结论",
      exportLabel: "导出",
      copyIsp: "复制报修单",
      ispTicket: "报修报告",
      copiedIsp: "运营商报修证据已复制到剪贴板。",
      workloadsTitle: "场景适用性",
      findingsTitle: "瓶颈分析与优化建议",
      findingsHint: "按严重程度排序",
      noFindings: "未检测到明显瓶颈，网络连接状态良好。",
      rec: "建议",
      cardsTitle: "模块遥测详情",
      cardsSubtitle: "交互式测量数据",
      footer: "NetPulse — 100% 本地运行，零外部依赖。",
      watchTitle: "实时连接监控",
      watchSubtitle: "持续监测网关与互联网延迟，自动记录微断流和延迟激增事件。",
      watchTarget: "目标",
      watchInterval: "间隔",
      watchStart: "开始监控",
      watchStop: "停止监控",
      watchChart: "滚动延迟时间线",
      watchIncTitle: "断流与延迟激增日志",
      watchNoInc: "当前会话未检测到断流或延迟激增。",
      histTitle: "历史记录与评分趋势",
      histSubtitle: "本地保存于 SQLite (~/.netpulse/history.db)。固定任意记录作为基线以对比优化效果。",
      histRefresh: "刷新",
      histTableTitle: "已保存记录",
      histEmpty: "暂无历史记录，完成一次诊断后即可查看趋势。",
      compareTitle: "优化前后对比",
      close: "关闭",
      view: "查看",
      pin: "设为基线",
      pinned: "基线",
      compare: "对比",
      del: "删除",
      subResp: "响应速度",
      subStab: "稳定性",
      subSpeed: "吞吐能力",
      vsBaseline: "对比基线",
      ledgerDown: "下载",
      ledgerUp: "上传",
      ledgerIdle: "空闲延迟",
      ledgerBloat: "缓冲区膨胀",
      ledgerWifi: "Wi-Fi 链路",
      ledgerStack: "协议栈 / MTU",
      checkNames: {
        wifi_link: "Wi-Fi 连接",
        channel_scan: "信道与频谱",
        gateway_ping: "网关延迟与抖动",
        internet_ping: "互联网 Ping",
        bufferbloat: "双向缓冲区膨胀",
        traceroute: "路由追踪",
        net_env: "IPv6 / NAT / MTU",
        dns_bench: "DNS 基准与安全",
        speed_test: "多线程测速",
        bandwidth: "后台流量",
      },
      profileNames: {
        full: "全面体检",
        quick: "快速检测",
        gaming: "游戏与通话",
        wifi: "Wi-Fi 调优",
        isp: "运营商举证",
      },
      status: { ok: "正常", warn: "警告", fail: "故障", error: "错误", skipped: "跳过", running: "运行中", pending: "等待中" },
      severity: { high: "高", medium: "中", low: "低", info: "信息" },
      labels: {
        host: "主机", os: "系统", time: "时间", modules: "模块",
        band: "频段", channel: "信道", width: "频宽", signal: "信号", rssi: "估算 RSSI",
        rx: "接收速率", tx: "发送速率", adapter: "网卡", radio: "无线电", auth: "加密",
        gen: "代际", ssid: "SSID", bssid: "BSSID",
        currentCh: "当前", bestCh: "推荐", coCh: "同频", adj: "邻频",
        showNets: "显示附近热点", noNets: "未发现附近热点。",
        idle: "空闲", dlLoad: "下载负载", ulLoad: "上传负载", delta: "最大增量",
        culprit: "根源", culpritLocal: "本地 Wi-Fi / 路由器", culpritIsp: "光猫 / 运营商上行",
        culpritNone: "健康", sqmRec: "建议 SQM 限速 (90%)",
        down: "下载", up: "上传", ttfb: "TTFB", streams: "并发流", edge: "边缘节点",
        ipv4: "IPv4", ipv6: "IPv6", nat: "NAT 类型", mtu: "Path MTU", stack: "首选栈",
        dnssec: "DNSSEC", hijack: "劫持检测", doh: "Cloudflare DoH",
        clean: "正常", hijacked: "检测到劫持", supported: "支持", noData: "暂无额外数据",
        topProcs: "活跃进程", noProcs: "无活跃外部 TCP 连接。",
        conns: "连接", waiting: "等待中...", measuring: "测量中...",
      },
    },
  };

  const state = {
    lang: loadPref("netpulse_lang", "en", ["en", "tr", "zh"]),
    theme: loadPref("netpulse_theme", "dark", ["dark", "light"]),
    redact: loadPref("netpulse_redact", "0", ["0", "1"]) === "1",
    view: "diagnose",
    activeProfile: "full",
    profiles: FALLBACK_PROFILES.slice(),
    availableChecks: FALLBACK_CHECKS.slice(),
    selectedIds: new Set(FALLBACK_CHECKS.map((c) => c.id)),
    modulesOpen: false,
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
    progressPhase: "idle",
    progressMessage: "",
    spectrumBand: "2.4 GHz",
    historyRuns: [],
    pinnedId: null,
    compareData: null,
    baselineDelta: null,
    watchRunning: false,
    watchSnap: null,
    watchSource: null,
    toastTimer: null,
  };

  function loadPref(key, fallback, allowed) {
    try {
      const val = window.localStorage.getItem(key);
      return allowed.includes(val) ? val : fallback;
    } catch { return fallback; }
  }
  function savePref(key, val) {
    try { window.localStorage.setItem(key, val); } catch { /* ignore */ }
  }

  const $ = (id) => document.getElementById(id);
  const tooltipEl = $("chart-tooltip");

  function t() { return I18N[state.lang] || I18N.en; }
  function checkLabel(id, fb) { return t().checkNames[id] || fb || id; }
  function isNum(v) { return typeof v === "number" && Number.isFinite(v); }
  function fmt(v, d = 1, s = "") { return isNum(v) ? `${d === 0 ? Math.round(v) : v.toFixed(d)}${s}` : "—"; }
  function esc(v) {
    if (v === null || v === undefined) return "";
    return String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  const PUBLIC_PROBE_IPV4 = new Set([
    "1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "9.9.9.9", "94.140.14.14", "208.67.222.222",
  ]);
  const PUBLIC_PROBE_IPV6 = new Set([
    "2606:4700:4700::1111", "2001:4860:4860::8888",
  ]);

  function knownSensitiveTokens() {
    const hostname = state.report && state.report.hostname ? String(state.report.hostname).trim() : "";
    const ssidSet = new Set();
    const wifi = state.resultsById && state.resultsById.wifi_link;
    if (wifi && wifi.metrics && wifi.metrics.ssid) ssidSet.add(String(wifi.metrics.ssid));
    const scan = state.resultsById && state.resultsById.channel_scan;
    if (scan && scan.metrics) {
      if (scan.metrics.current_ssid) ssidSet.add(String(scan.metrics.current_ssid));
      if (Array.isArray(scan.metrics.networks)) {
        scan.metrics.networks.forEach((n) => {
          if (n && n.ssid) ssidSet.add(String(n.ssid));
        });
      }
    }
    const ssids = Array.from(ssidSet)
      .map((s) => s.trim())
      .filter((s) => s.length >= 2)
      .sort((a, b) => b.length - a.length);
    return { hostname: hostname.length >= 2 ? hostname : "", ssids };
  }

  function maskIpv4(match) {
    const parts = match.split(".").map(Number);
    if (parts.length !== 4 || parts.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return match;
    if (PUBLIC_PROBE_IPV4.has(match)) return match;
    if (parts[0] === 192 && parts[1] === 168) return "192.168.x.x";
    if (parts[0] === 10) return "192.168.x.x";
    if (parts[0] === 172 && parts[1] >= 16 && parts[1] <= 31) return "192.168.x.x";
    if (parts[0] === 100 && parts[1] >= 64 && parts[1] <= 127) return "100.64.x.x";
    return "xxx.xxx.xxx.xxx";
  }

  // Client-side visual redaction mirror so toggling "Redact" masks live UI instantly.
  function maskStr(val, kind = "generic") {
    if (!state.redact || val === null || val === undefined || val === "") return val ?? "";
    if (kind === "ssid") return "REDACTED-WIFI";
    if (kind === "mac") return "xx:xx:xx:xx:xx:xx";
    if (kind === "host") return "REDACTED-PC";
    let out = String(val);
    const { hostname, ssids } = knownSensitiveTokens();
    if (hostname) out = out.split(hostname).join("REDACTED-PC");
    for (const ssid of ssids) {
      out = out.split(ssid).join("REDACTED-WIFI");
    }
    out = out.replace(/\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b/g, "xx:xx:xx:xx:xx:xx");
    out = out.replace(/\b(?:\d{1,3}\.){3}\d{1,3}\b/g, maskIpv4);
    out = out.replace(/\b(?:[0-9a-fA-F]{1,4}:){2,7}[0-9a-fA-F]{0,4}\b/g, (m) =>
      PUBLIC_PROBE_IPV6.has(m.toLowerCase()) ? m : "xxxx:xxxx::xxxx"
    );
    return out;
  }

  function gradeClass(g) {
    const u = String(g || "").toUpperCase();
    if (u === "A+") return "grade-aplus";
    if (u === "A") return "grade-a";
    if (u === "B") return "grade-b";
    if (u === "C") return "grade-c";
    if (u === "D") return "grade-d";
    return "grade-f";
  }
  function scoreColor(s) {
    if (!isNum(s)) return "#64748b";
    if (s >= 80) return "var(--emerald)";
    if (s >= 60) return "var(--amber)";
    return "var(--coral)";
  }
  function fmtTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    try { return d.toLocaleString(state.lang === "zh" ? "zh-CN" : state.lang === "tr" ? "tr-TR" : "en-US", { hour12: false }); }
    catch { return d.toISOString(); }
  }
  function showError(msg) {
    const el = $("error-banner");
    el.textContent = msg || "";
    el.hidden = !msg;
  }
  function showToast(msg) {
    const el = $("toast-banner");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => { el.hidden = true; }, 3200);
  }

  function kvPill(label, value, cls = "") {
    return `<span class="kv-pill ${cls}"><span>${esc(label)}:</span><strong>${esc(value)}</strong></span>`;
  }
  function statTile(label, value, sub = "") {
    return `<div class="stat-tile"><div class="stat-tile-label">${esc(label)}</div><div class="stat-tile-val">${esc(value)}</div>${sub ? `<div class="stat-tile-sub">${esc(sub)}</div>` : ""}</div>`;
  }

  /* ==================== INTERACTIVE SVG CHARTS ==================== */
  function renderSparkline(samples, opts = {}) {
    const clean = (Array.isArray(samples) ? samples : []).filter(isNum);
    if (clean.length < 2) return "";
    const w = 420, h = 112, padL = 36, padR = 10, padT = 10, padB = 18;
    const iw = w - padL - padR, ih = h - padT - padB;
    const avg = isNum(opts.avg) ? opts.avg : clean.reduce((a, b) => a + b, 0) / clean.length;
    const sec = Array.isArray(opts.secondary) ? opts.secondary.filter(isNum) : [];
    const all = sec.length ? clean.concat(sec) : clean;
    const maxV = Math.max(...all, avg * 1.15, 5);
    const minV = 0;
    const span = Math.max(maxV - minV, 1);
    const xAt = (i, len) => padL + (i / Math.max(1, len - 1)) * iw;
    const yAt = (v) => padT + ih - ((v - minV) / span) * ih;
    const color = opts.color || "var(--cyan)";
    const secColor = opts.secondaryColor || "var(--teal)";
    const unit = opts.unit || "ms";
    const midV = maxV / 2;
    const yTicks = [maxV, midV, 0].map((val) => {
      const yy = yAt(val);
      const lbl = val >= 100 ? Math.round(val) : (val === 0 ? "0" : val.toFixed(1));
      return `<line x1="${padL}" y1="${yy.toFixed(1)}" x2="${w - padR}" y2="${yy.toFixed(1)}" stroke="var(--border)" stroke-width="1"/>` +
        `<text x="${padL - 6}" y="${(yy + 3).toFixed(1)}" font-size="9.5" fill="var(--text-muted)" text-anchor="end" class="mono">${lbl}</text>`;
    }).join("");
    const pts = clean.map((v, i) => `${xAt(i, clean.length).toFixed(1)},${yAt(v).toFixed(1)}`);
    const linePath = `M ${pts.join(" L ")}`;
    const areaPath = `${linePath} L ${xAt(clean.length - 1, clean.length).toFixed(1)},${(padT + ih).toFixed(1)} L ${padL},${(padT + ih).toFixed(1)} Z`;
    const avgY = yAt(avg).toFixed(1);
    const secPath = sec.length >= 2
      ? `<path d="M ${sec.map((v, i) => `${xAt(i, sec.length).toFixed(1)},${yAt(v).toFixed(1)}`).join(" L ")}" fill="none" stroke="${secColor}" stroke-width="1.4" stroke-dasharray="3 2" opacity="0.9"/>`
      : "";
    const hitCircles = clean.map((v, i) =>
      `<circle class="pt-hit" cx="${xAt(i, clean.length).toFixed(1)}" cy="${yAt(v).toFixed(1)}" r="7" fill="transparent" data-tip="#${i + 1}: ${v.toFixed(1)} ${unit}"/>`
    ).join("");
    const spikes = opts.markSpikes
      ? clean.map((v, i) => v > Math.max(20, avg * 3) ? `<circle cx="${xAt(i, clean.length).toFixed(1)}" cy="${yAt(v).toFixed(1)}" r="2.8" fill="var(--coral)"/>` : "").join("")
      : "";
    const secLegend = sec.length >= 2 && opts.secondaryLabel
      ? `<span><i style="background:${secColor}"></i>${esc(opts.secondaryLabel)}</span>`
      : "";
    const primaryLegend = opts.primaryLabel || `avg ${fmt(avg, 1, " " + unit)}`;
    return `<div class="sparkline-box">
      <svg class="sparkline-svg" viewBox="0 0 ${w} ${h}">
        ${yTicks}
        <line x1="${padL}" y1="${avgY}" x2="${w - padR}" y2="${avgY}" stroke="var(--text-muted)" stroke-width="1" stroke-dasharray="3 3" opacity="0.45"/>
        <path d="${areaPath}" fill="${color}" fill-opacity="0.08"/>
        <path d="${linePath}" fill="none" stroke="${color}" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"/>
        ${secPath}${spikes}${hitCircles}
        <text x="${padL}" y="${h - 4}" font-size="9" fill="var(--text-muted)" class="mono">#1</text>
        <text x="${w - padR}" y="${h - 4}" font-size="9" fill="var(--text-muted)" text-anchor="end" class="mono">#${clean.length} (${esc(unit)})</text>
      </svg>
      <div class="chart-legend">
        <span><i style="background:${color}"></i>${esc(primaryLegend)}</span>
        ${secLegend}
        <span style="margin-left:auto" class="mono">${esc(opts.legendCenter || `max ${fmt(maxV, 1, " " + unit)}`)}</span>
      </div>
    </div>`;
  }

  function renderSpectrumSvg(networks, band, currentCh, recCh) {
    const filtered = (Array.isArray(networks) ? networks : []).filter((n) => {
      const b = n.band || (n.channel <= 14 ? "2.4 GHz" : n.channel <= 177 ? "5 GHz" : "6 GHz");
      return b === band && isNum(n.channel);
    });
    const w = 440, h = 164, padL = 36, padR = 14, padT = 18, padB = 26;
    const iw = w - padL - padR, ih = h - padT - padB;
    const minDb = -100, maxDb = -25;
    let minCh, maxCh, tickChs;
    if (band === "2.4 GHz") {
      minCh = -1; maxCh = 15; tickChs = [1, 3, 6, 9, 11, 13];
    } else if (band === "5 GHz") {
      minCh = 28; maxCh = 171; tickChs = [36, 48, 64, 100, 128, 149, 161];
    } else {
      minCh = 0; maxCh = 230; tickChs = [5, 37, 69, 101, 133, 165, 197];
    }
    const xCh = (ch) => padL + ((ch - minCh) / (maxCh - minCh)) * iw;
    const yDb = (db) => padT + ((maxDb - Math.max(minDb, Math.min(maxDb, db))) / (maxDb - minDb)) * ih;

    const grid = [-35, -55, -75, -95].map((db) =>
      `<line x1="${padL}" y1="${yDb(db).toFixed(1)}" x2="${w - padR}" y2="${yDb(db).toFixed(1)}" stroke="var(--border)" stroke-width="1"/>` +
      `<text x="${padL - 5}" y="${(yDb(db) + 3).toFixed(1)}" font-size="9" fill="var(--text-muted)" text-anchor="end" class="mono">${db}</text>`
    ).join("");

    const placedBoxes = [];
    const hasRec = isNum(recCh) && recCh >= minCh && recCh <= maxCh;
    const recX = hasRec ? xCh(recCh) : null;
    if (hasRec) {
      placedBoxes.push({ x: recX, y: padT - 4, w: 58 });
    }
    const recMark = hasRec
      ? `<line x1="${recX.toFixed(1)}" y1="${padT}" x2="${recX.toFixed(1)}" y2="${padT + ih}" stroke="var(--emerald)" stroke-width="1.2" stroke-dasharray="4 3"/>` +
        `<text x="${recX.toFixed(1)}" y="${padT - 5}" font-size="8.5" font-weight="600" fill="var(--emerald)" text-anchor="middle" class="mono">BEST ${recCh}</text>`
      : "";

    const entries = filtered.slice(0, 18).map((n) => {
      const ch = n.channel;
      const db = isNum(n.est_rssi_dbm) ? n.est_rssi_dbm : (isNum(n.signal_pct) ? n.signal_pct / 2 - 100 : -80);
      const halfW = band === "2.4 GHz" ? 2.2 : (n.width_mhz >= 160 ? 15 : n.width_mhz >= 80 ? 7.5 : 3.8);
      const isCur = isNum(currentCh) && ch === currentCh;
      const lbl = maskStr(n.ssid || "(hidden)", "ssid");
      return { n, ch, db, halfW, isCur, lbl, xc: xCh(ch), yp: yDb(db), x1: xCh(ch - halfW), x2: xCh(ch + halfW) };
    });

    const yb = yDb(minDb);
    const curves = entries.map((e, idx) => {
      const stroke = e.isCur ? "var(--cyan)" : (idx % 2 === 0 ? "var(--teal)" : "#71717a");
      const fillOp = e.isCur ? 0.16 : 0.08;
      const d = `M ${e.x1.toFixed(1)},${yb.toFixed(1)} Q ${e.x1.toFixed(1)},${e.yp.toFixed(1)} ${e.xc.toFixed(1)},${e.yp.toFixed(1)} Q ${e.x2.toFixed(1)},${e.yp.toFixed(1)} ${e.x2.toFixed(1)},${yb.toFixed(1)} Z`;
      const widthTxt = isNum(e.n.width_mhz) ? ` · ${e.n.width_mhz} MHz` : "";
      const tip = `${e.lbl} · Ch ${e.ch} · ${Math.round(e.db)} dBm${widthTxt}`;
      return `<path d="${d}" fill="${stroke}" fill-opacity="${fillOp}" stroke="${stroke}" stroke-width="${e.isCur ? 1.8 : 1.2}" data-tip="${esc(tip)}" class="pt-hit"/>` +
        `<circle cx="${e.xc.toFixed(1)}" cy="${e.yp.toFixed(1)}" r="2.5" fill="${stroke}" data-tip="${esc(tip)}" class="pt-hit"/>`;
    }).join("");

    // Render peak labels with horizontal collision check across two vertical stagger rows.
    const labelCandidates = entries.slice().sort((a, b) => {
      if (a.isCur !== b.isCur) return a.isCur ? -1 : 1;
      return b.db - a.db;
    });
    const labels = [];
    for (const e of labelCandidates) {
      const shortLbl = e.lbl.length > 13 ? `${e.lbl.slice(0, 12)}…` : e.lbl;
      const anchorX = Math.max(padL + 38, Math.min(w - padR - 38, e.xc));
      const candidateYs = [Math.max(padT + 9, e.yp - 6), Math.max(padT + 9, e.yp - 17)];
      let chosenY = null;
      for (const cy of candidateYs) {
        const collides = placedBoxes.some((b) => Math.abs(b.x - anchorX) < 58 && Math.abs(b.y - cy) < 11);
        if (!collides) {
          chosenY = cy;
          break;
        }
      }
      if (chosenY !== null) {
        placedBoxes.push({ x: anchorX, y: chosenY, w: 58 });
        const fill = e.isCur ? "var(--cyan)" : "var(--text-secondary)";
        labels.push(`<text x="${anchorX.toFixed(1)}" y="${chosenY.toFixed(1)}" font-size="8.5" font-weight="${e.isCur ? 600 : 500}" fill="${fill}" text-anchor="middle">${esc(shortLbl)}</text>`);
      }
    }

    const ticks = tickChs.map((c) =>
      `<text x="${xCh(c).toFixed(1)}" y="${h - 8}" font-size="9" fill="var(--text-muted)" text-anchor="middle" class="mono">${c}</text>`
    ).join("");

    return `<div class="spectrum-box">
      <svg class="spectrum-svg" viewBox="0 0 ${w} ${h}">
        ${grid}${recMark}${curves}${labels.join("")}
        <line x1="${padL}" y1="${padT + ih}" x2="${w - padR}" y2="${padT + ih}" stroke="var(--border-strong)" stroke-width="1"/>
        ${ticks}
        <text x="${padL}" y="${padT - 5}" font-size="8.5" fill="var(--text-muted)" class="mono">dBm</text>
      </svg>
    </div>`;
  }

  function renderSubscoreBar(label, value) {
    const v = isNum(value) ? Math.max(0, Math.min(100, Math.round(value))) : 0;
    const col = scoreColor(value);
    return `<div class="sub-row"><span>${esc(label)}</span><div class="sub-track"><div class="sub-fill" style="width:${v}%;background:${col}"></div></div><span class="sub-val">${isNum(value) ? v : "—"}</span></div>`;
  }

  /* ==================== MODULE CARD RENDERERS ==================== */
  function renderWifiLink(m) {
    const L = t().labels;
    const sig = isNum(m.signal_pct) ? Math.max(0, Math.min(100, m.signal_pct)) : null;
    const tiles = [
      statTile(L.band, m.band || "—"),
      statTile(L.channel, m.channel ?? "—"),
      statTile(L.width, isNum(m.est_width_mhz) ? `${m.est_width_mhz} MHz` : "—"),
      statTile(L.rx, isNum(m.rx_mbps) ? `${fmt(m.rx_mbps, 0)} Mbps` : "—"),
      statTile(L.tx, isNum(m.tx_mbps) ? `${fmt(m.tx_mbps, 0)} Mbps` : "—"),
      statTile(L.rssi, isNum(m.est_rssi_dbm) ? `${m.est_rssi_dbm} dBm` : "—"),
    ].join("");
    const meter = sig !== null ? `<div class="meter-row"><div class="meter-head"><span>${esc(L.signal)}</span><strong>${sig}%${isNum(m.est_rssi_dbm) ? ` (${m.est_rssi_dbm} dBm)` : ""}</strong></div><div class="meter-track"><div class="meter-fill ${sig >= 70 ? "fill-green" : sig >= 50 ? "fill-amber" : "fill-red"}" style="width:${sig}%"></div></div></div>` : "";
    const pills = [
      m.ssid ? kvPill(L.ssid, maskStr(m.ssid, "ssid")) : "",
      m.wifi_gen ? kvPill(L.gen, m.wifi_gen, "pill-accent") : "",
      m.radio_type ? kvPill(L.radio, m.radio_type) : "",
      m.auth ? kvPill(L.auth, m.auth) : "",
      m.adapter ? kvPill(L.adapter, m.adapter) : "",
      m.bssid ? kvPill(L.bssid, maskStr(m.bssid, "mac")) : "",
    ].filter(Boolean).join("");
    return `<div class="stat-grid">${tiles}</div>${meter}${pills ? `<div class="pill-row">${pills}</div>` : ""}`;
  }

  function renderChannelScan(m) {
    const L = t().labels;
    const nets = Array.isArray(m.networks) ? m.networks : [];
    const bc = m.band_counts || {};
    const c24 = bc["2.4 GHz"] ?? nets.filter((n) => (n.band || (n.channel <= 14 ? "2.4 GHz" : "5 GHz")) === "2.4 GHz").length;
    const c5 = bc["5 GHz"] ?? nets.filter((n) => n.band === "5 GHz" || (n.channel >= 32 && n.channel <= 177)).length;
    const c6 = bc["6 GHz"] ?? nets.filter((n) => n.band === "6 GHz" || n.channel > 177).length;

    const activeBand = state.spectrumBand === "6 GHz" && c6 === 0 && c5 > 0 ? "5 GHz" : state.spectrumBand;
    const pills = [
      m.current_channel != null ? kvPill(L.currentCh, `Ch ${m.current_channel}`, "pill-accent") : "",
      m.recommended_channel != null ? kvPill(L.bestCh, `Ch ${m.recommended_channel}`, "pill-green") : "",
      isNum(m.co_channel_count) ? kvPill(L.coCh, String(m.co_channel_count), m.co_channel_count > 0 ? "pill-amber" : "") : "",
      isNum(m.adjacent_count) ? kvPill(L.adj, String(m.adjacent_count), m.adjacent_count >= 2 ? "pill-amber" : "") : "",
    ].filter(Boolean).join("");

    const tabs = `<div class="band-tabs">
      ${["2.4 GHz", "5 GHz", "6 GHz"].map((b) => {
        const cnt = b === "2.4 GHz" ? c24 : b === "5 GHz" ? c5 : c6;
        return `<button type="button" class="band-tab ${activeBand === b ? "active" : ""}" data-band="${b}">${b} (${cnt})</button>`;
      }).join("")}
    </div>`;

    const chart = nets.length > 0
      ? renderSpectrumSvg(nets, activeBand, m.current_channel, m.recommended_channel)
      : `<div class="note-line">${esc(L.noNets)}</div>`;

    const table = nets.length > 0
      ? `<details class="sub-details"><summary>${esc(L.showNets)} (${nets.length})</summary><div class="data-table-wrap"><table class="data-table"><thead><tr><th>SSID</th><th style="text-align:right">Ch</th><th style="text-align:right">${esc(L.signal)}</th><th>${esc(L.band)}</th></tr></thead><tbody>${nets.slice().sort((a, b) => (b.signal_pct || 0) - (a.signal_pct || 0)).slice(0, 12).map((n) => `<tr><td>${esc(maskStr(n.ssid || "(hidden)", "ssid"))}</td><td class="num">${esc(n.channel ?? "—")}</td><td class="num">${esc(isNum(n.signal_pct) ? `${n.signal_pct}%` : "—")}</td><td>${esc(n.band || "—")}</td></tr>`).join("")}</tbody></table></div></details>`
      : "";

    return `${pills ? `<div class="pill-row">${pills}</div>` : ""}${tabs}${chart}${table}`;
  }

  function renderPing(m, isInet) {
    const samples = Array.isArray(m.samples_ms) ? m.samples_ms : [];
    const targets = Array.isArray(m.targets) ? m.targets : [];
    const sec = isInet && targets[1] ? targets[1].samples_ms : null;
    const primaryLbl = isInet && targets[0] ? `${targets[0].target} (${fmt(targets[0].avg_ms, 1, " ms")})` : `avg ${fmt(m.avg_ms, 1, " ms")}`;
    const secondaryLbl = isInet && targets[1] ? `${targets[1].target} (${fmt(targets[1].avg_ms, 1, " ms")})` : null;
    const spark = renderSparkline(samples, { avg: m.avg_ms, color: isInet ? "var(--cyan)" : "var(--teal)", secondary: sec, secondaryColor: "#f59e0b", markSpikes: true, primaryLabel: primaryLbl, secondaryLabel: secondaryLbl });
    const pills = [
      !isInet && m.target ? kvPill("GW", maskStr(m.target, "ip")) : "",
      kvPill("avg", fmt(m.avg_ms, 1, " ms")),
      isNum(m.p95_ms) ? kvPill("p95", fmt(m.p95_ms, 1, " ms")) : "",
      kvPill("max", fmt(m.max_ms, 1, " ms"), isNum(m.max_ms) && m.max_ms >= 60 ? "pill-amber" : ""),
      kvPill("jitter", fmt(m.jitter_ms, 1, " ms"), isNum(m.jitter_ms) && m.jitter_ms >= 10 ? "pill-amber" : ""),
      kvPill("loss", fmt(m.loss_pct, 0, "%"), isNum(m.loss_pct) && m.loss_pct > 0 ? "pill-red" : "pill-green"),
    ].filter(Boolean).join("");
    const table = isInet && targets.length > 0
      ? `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>Target</th><th style="text-align:right">Avg</th><th style="text-align:right">p95</th><th style="text-align:right">Jitter</th><th style="text-align:right">Loss</th></tr></thead><tbody>${targets.map((tg) => `<tr><td class="mono"><strong>${esc(tg.target)}</strong></td><td class="num">${esc(fmt(tg.avg_ms, 1, " ms"))}</td><td class="num">${esc(fmt(tg.p95_ms, 1, " ms"))}</td><td class="num">${esc(fmt(tg.jitter_ms, 1, " ms"))}</td><td class="num" style="color:${tg.loss_pct > 0 ? "var(--coral)" : "var(--emerald)"}">${esc(fmt(tg.loss_pct, 0, "%"))}</td></tr>`).join("")}</tbody></table></div>`
      : "";
    return `${spark}${table}<div class="pill-row">${pills}</div>`;
  }

  function renderBufferbloat(m) {
    const L = t().labels;
    const idle = m.idle_avg_ms, dlL = m.download_loaded_avg_ms ?? m.loaded_avg_ms, ulL = m.upload_loaded_avg_ms;
    const maxV = Math.max(idle || 0, dlL || 0, ulL || 0, 20);
    const barRow = (lbl, val, delta, grade) => {
      if (!isNum(val)) return "";
      const pct = Math.max(3, Math.round((val / maxV) * 100));
      const fill = isNum(delta) && delta >= 60 ? "fill-red" : isNum(delta) && delta >= 30 ? "fill-amber" : "fill-green";
      return `<div class="meter-row"><div class="meter-head"><span>${esc(lbl)}${grade ? ` (${esc(grade)})` : ""}</span><strong>${fmt(val, 1, " ms")}${isNum(delta) ? ` (+${fmt(delta, 1)})` : ""}</strong></div><div class="meter-track"><div class="meter-fill ${lbl === L.idle ? "fill-accent" : fill}" style="width:${pct}%"></div></div></div>`;
    };
    const culpritMap = { local_wifi_or_router: L.culpritLocal, isp_wan_modem: L.culpritIsp, none: L.culpritNone };
    const culpritTxt = culpritMap[m.culprit_segment];
    const speedRes = state.resultsById.speed_test;
    const sqmHtml = (isNum(m.delta_ms) && m.delta_ms >= 30 && speedRes && speedRes.metrics && isNum(speedRes.metrics.download_mbps) && isNum(speedRes.metrics.upload_mbps))
      ? `<div class="sqm-box"><strong>${esc(L.sqmRec)}:</strong> ↓ ${esc(fmt(speedRes.metrics.download_mbps * 0.9, speedRes.metrics.download_mbps * 0.9 < 100 ? 1 : 0, " Mbps"))} / ↑ ${esc(fmt(speedRes.metrics.upload_mbps * 0.9, speedRes.metrics.upload_mbps * 0.9 < 100 ? 1 : 0, " Mbps"))}</div>`
      : "";
    return `<div class="bloat-head">
      <div><div class="stat-tile-label">${esc(L.delta)}</div><div class="bloat-delta-num">${isNum(m.delta_ms) ? `+${fmt(m.delta_ms, 1, " ms")}` : "—"}</div>${culpritTxt ? `<div class="stat-tile-sub">${esc(L.culprit)}: ${esc(culpritTxt)}</div>` : ""}</div>
      <div class="bloat-grade ${gradeClass(m.bloat_grade)}">${esc(m.bloat_grade || "—")}</div>
    </div>
    ${barRow(L.idle, idle, null, null)}
    ${barRow(L.dlLoad, dlL, m.download_delta_ms ?? m.delta_ms, m.download_grade)}
    ${barRow(L.ulLoad, ulL, m.upload_delta_ms, m.upload_grade)}
    ${sqmHtml}`;
  }

  function renderTraceroute(m) {
    const hops = Array.isArray(m.hops) ? m.hops : [];
    if (!hops.length) return `<div class="note-line">${esc(t().labels.noData)}</div>`;
    const maxMs = Math.max(...hops.map((h) => (isNum(h.avg_ms) ? h.avg_ms : 0)), 10);
    const pills = [
      isNum(m.router_ms) ? kvPill("Router", fmt(m.router_ms, 1, " ms")) : "",
      isNum(m.isp_entry_ms) ? kvPill("ISP", fmt(m.isp_entry_ms, 1, " ms")) : "",
      isNum(m.max_jump_ms) ? kvPill("Max Jump", `+${fmt(m.max_jump_ms, 1, " ms")}`, m.max_jump_ms >= 40 ? "pill-amber" : "") : "",
    ].filter(Boolean).join("");
    const rows = hops.map((h) => {
      const to = Boolean(h.timeout) || (!h.ip && !isNum(h.avg_ms));
      const pct = isNum(h.avg_ms) ? Math.max(3, Math.round((h.avg_ms / maxMs) * 100)) : 0;
      const fill = h.avg_ms < 20 ? "fill-green" : h.avg_ms < 50 ? "fill-accent" : h.avg_ms < 100 ? "fill-amber" : "fill-red";
      const scopeTag = h.scope === "cgnat" ? `<span class="tiny-tag pill-amber">CGNAT</span>` : (h.hop === 1 ? `<span class="tiny-tag pill-accent">GW</span>` : (h.scope === "private" ? `<span class="tiny-tag pill-neutral">LAN</span>` : ""));
      return `<tr><td class="num muted">${esc(h.hop)}</td><td class="mono">${to ? "* timeout" : esc(maskStr(h.ip, "ip"))}</td><td class="num">${to ? "—" : esc(fmt(h.avg_ms, 1, " ms"))}</td><td class="hop-bar-cell"><div class="hop-bar-track">${to ? "" : `<div class="hop-bar-fill ${fill}" style="width:${pct}%"></div>`}</div></td><td>${scopeTag}</td></tr>`;
    }).join("");
    return `${pills ? `<div class="pill-row">${pills}</div>` : ""}<div class="data-table-wrap"><table class="data-table"><thead><tr><th style="text-align:right">#</th><th>IP</th><th style="text-align:right">RTT</th><th>Latency</th><th>Tag</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function renderNetEnv(m) {
    const L = t().labels;
    const tiles = [
      statTile(L.ipv4, m.ipv4_available ? "OK" : "OFF", isNum(m.ipv4_rtt_ms) ? `${m.ipv4_rtt_ms} ms` : ""),
      statTile(L.ipv6, m.ipv6_available ? "OK" : "OFF", isNum(m.ipv6_rtt_ms) ? `${m.ipv6_rtt_ms} ms` : ""),
      statTile(L.nat, m.nat_type || "—"),
      statTile(L.mtu, isNum(m.path_mtu) ? String(m.path_mtu) : "—", isNum(m.path_mtu) ? (m.path_mtu >= 1492 ? "Optimal" : "Reduced") : "ICMP blocked"),
    ].join("");
    const pills = [
      m.preferred_stack ? kvPill(L.stack, m.preferred_stack, "pill-accent") : "",
      m.local_ip ? kvPill("LAN IP", maskStr(m.local_ip, "ip")) : "",
      m.public_ip ? kvPill("WAN IP", maskStr(m.public_ip, "ip")) : "",
      m.edge_colo ? kvPill(L.edge, m.edge_colo, "pill-teal") : "",
    ].filter(Boolean).join("");
    return `<div class="stat-grid">${tiles}</div>${pills ? `<div class="pill-row">${pills}</div>` : ""}`;
  }

  function renderDnsBench(m) {
    const L = t().labels;
    const rows = (Array.isArray(m.results) ? m.results : []).slice().sort((a, b) => (isNum(a.avg_ms) ? a.avg_ms : 9e9) - (isNum(b.avg_ms) ? b.avg_ms : 9e9));
    const maxMs = Math.max(...rows.map((r) => (isNum(r.avg_ms) ? r.avg_ms : 0)), 10);
    const bars = rows.map((r) => {
      const pct = isNum(r.avg_ms) ? Math.max(4, Math.round((r.avg_ms / maxMs) * 100)) : 0;
      const isFast = r.ip === m.fastest_ip && isNum(r.avg_ms);
      const fill = !isNum(r.avg_ms) ? "fill-red" : isFast ? "fill-green" : r.is_system ? "fill-accent" : "fill-muted";
      return `<div class="bar-row"><div class="bar-label"><strong>${esc(r.label)}</strong>${r.is_system ? ` <span class="tiny-tag pill-accent">SYS</span>` : ""}</div><div class="bar-track"><div class="bar-fill ${fill}" style="width:${pct}%"></div></div><div class="bar-val">${esc(isNum(r.avg_ms) ? fmt(r.avg_ms, 1, " ms") : "ERR")}</div></div>`;
    }).join("");
    const pills = [
      m.nxdomain_hijacked === true ? kvPill(L.hijack, L.hijacked, "pill-red") : (m.nxdomain_hijacked === false ? kvPill(L.hijack, L.clean, "pill-green") : ""),
      m.dnssec_validated === true ? kvPill(L.dnssec, L.supported, "pill-green") : "",
      isNum(m.doh_ms) ? kvPill(L.doh, fmt(m.doh_ms, 1, " ms"), "pill-teal") : "",
    ].filter(Boolean).join("");
    return `${pills ? `<div class="pill-row">${pills}</div>` : ""}<div class="bar-chart">${bars}</div>`;
  }

  function renderSpeedTest(m) {
    const L = t().labels;
    const tiles = `<div class="speed-pair">
      <div class="speed-tile down"><div class="speed-dir">↓ ${esc(L.down)}</div><div class="speed-num">${esc(isNum(m.download_mbps) ? fmt(m.download_mbps, 1) : "—")}<span class="speed-unit">Mbps</span></div><div class="speed-sub">${isNum(m.download_p90_mbps) ? `p90 ${fmt(m.download_p90_mbps, 1)} · peak ${fmt(m.download_peak_mbps, 1)}` : ""}</div></div>
      <div class="speed-tile up"><div class="speed-dir">↑ ${esc(L.up)}</div><div class="speed-num">${esc(isNum(m.upload_mbps) ? fmt(m.upload_mbps, 1) : "—")}<span class="speed-unit">Mbps</span></div><div class="speed-sub">${isNum(m.upload_p90_mbps) ? `p90 ${fmt(m.upload_p90_mbps, 1)} · peak ${fmt(m.upload_peak_mbps, 1)}` : ""}</div></div>
    </div>`;
    const curve = Array.isArray(m.download_curve_mbps) && m.download_curve_mbps.length >= 2
      ? renderSparkline(m.download_curve_mbps, { avg: m.download_mbps, color: "var(--cyan)", secondary: m.upload_curve_mbps, secondaryColor: "var(--teal)", unit: "Mbps", primaryLabel: L.down, secondaryLabel: L.up })
      : "";
    const pills = [
      kvPill(L.ttfb, fmt(m.ttfb_ms, 0, " ms")),
      isNum(m.streams) ? kvPill(L.streams, String(m.streams)) : "",
      m.edge_colo ? kvPill(L.edge, `${m.edge_colo}${m.ip_version ? ` · ${m.ip_version}` : ""}`, "pill-teal") : "",
    ].filter(Boolean).join("");
    return `${tiles}${curve}<div class="pill-row">${pills}</div>`;
  }

  function renderBandwidth(m) {
    const L = t().labels;
    const tiles = `<div class="stat-grid">${statTile(L.down, isNum(m.down_kbps) ? `${fmt(m.down_kbps, 1)} kbps` : "—")}${statTile(L.up, isNum(m.up_kbps) ? `${fmt(m.up_kbps, 1)} kbps` : "—")}</div>`;
    const procs = Array.isArray(m.top_processes) ? m.top_processes : [];
    const maxC = Math.max(...procs.map((p) => p.connections || 0), 1);
    const procHtml = procs.length
      ? `<div class="bar-chart">${procs.map((p) => `<div class="bar-row"><div class="bar-label"><strong>${esc(p.name)}</strong></div><div class="bar-track"><div class="bar-fill fill-accent" style="width:${Math.max(4, Math.round((p.connections / maxC) * 100))}%"></div></div><div class="bar-val">${p.connections} ${L.conns}</div></div>`).join("")}</div>`
      : `<div class="note-line">${esc(L.noProcs)}</div>`;
    return `${tiles}${procHtml}`;
  }

  function renderCardBody(res) {
    const m = res.metrics || {};
    let html = "";
    switch (res.id) {
      case "wifi_link": html = renderWifiLink(m); break;
      case "channel_scan": html = renderChannelScan(m); break;
      case "gateway_ping": html = renderPing(m, false); break;
      case "internet_ping": html = renderPing(m, true); break;
      case "bufferbloat": html = renderBufferbloat(m); break;
      case "traceroute": html = renderTraceroute(m); break;
      case "net_env": html = renderNetEnv(m); break;
      case "dns_bench": html = renderDnsBench(m); break;
      case "speed_test": html = renderSpeedTest(m); break;
      case "bandwidth": html = renderBandwidth(m); break;
      default: html = `<div class="note-line">${esc(t().labels.noData)}</div>`;
    }
    if (res.error) html += `<div class="error-box">${esc(res.error)}</div>`;
    return html;
  }

  /* ==================== VIEW RENDERING ==================== */
  function renderStatic() {
    const d = t();
    document.documentElement.lang = state.lang === "zh" ? "zh-CN" : state.lang;
    document.documentElement.dataset.theme = state.theme;

    $("brand-subtitle").textContent = d.subtitle;
    $("tab-diagnose-label").textContent = d.tabDiagnose;
    $("tab-watch-label").textContent = d.tabWatch;
    $("tab-history-label").textContent = d.tabHistory;
    $("privacy-label").textContent = d.redact;
    $("privacy-toggle").classList.toggle("active", state.redact);
    $("privacy-toggle").setAttribute("aria-pressed", String(state.redact));
    $("theme-icon-dark").hidden = state.theme === "light";
    $("theme-icon-light").hidden = state.theme !== "light";

    document.querySelectorAll("#lang-toggle .lang-pill").forEach((p) => p.classList.toggle("active", p.dataset.lang === state.lang));
    document.querySelectorAll(".nav-tab").forEach((tab) => {
      const act = tab.dataset.view === state.view;
      tab.classList.toggle("active", act);
      tab.setAttribute("aria-selected", String(act));
    });
    $("view-diagnose").hidden = state.view !== "diagnose";
    $("view-watch").hidden = state.view !== "watch";
    $("view-history").hidden = state.view !== "history";

    $("btn-modules-label").textContent = d.modules;
    $("btn-quick-label").textContent = d.quick;
    $("btn-cancel-label").textContent = d.cancel;
    $("btn-run-label").textContent = state.running ? d.runningBtn : d.runBtn;
    $("btn-cancel").hidden = !state.running;
    $("selector-title").textContent = d.selectorTitle;
    $("btn-select-all").textContent = d.all;
    $("btn-clear-all").textContent = d.clear;
    $("empty-title").textContent = d.emptyTitle;
    $("empty-desc").textContent = d.emptyDesc;
    $("empty-run").textContent = d.emptyRun;
    $("empty-quick").textContent = d.emptyQuick;
    $("topology-title").textContent = d.topologyTitle;
    $("score-label").textContent = d.scoreLabel;
    $("hero-eyebrow").textContent = d.verdictEyebrow;
    $("export-label").textContent = d.exportLabel;
    $("export-isp").textContent = d.ispTicket;
    $("btn-copy-isp").textContent = d.copyIsp;
    $("workloads-title").textContent = d.workloadsTitle;
    $("findings-title").textContent = d.findingsTitle;
    $("findings-hint").textContent = d.findingsHint;
    $("cards-title").textContent = d.cardsTitle;
    $("cards-subtitle").textContent = d.cardsSubtitle;
    $("footer-text").textContent = d.footer;

    $("watch-title").textContent = d.watchTitle;
    $("watch-subtitle").textContent = d.watchSubtitle;
    $("watch-target-label").textContent = d.watchTarget;
    $("watch-interval-label").textContent = d.watchInterval;
    $("btn-watch-toggle").textContent = state.watchRunning ? d.watchStop : d.watchStart;
    $("btn-watch-toggle").className = state.watchRunning ? "btn btn-danger" : "btn btn-primary";
    $("watch-live-dot").hidden = !state.watchRunning;
    $("watch-chart-title").textContent = d.watchChart;
    $("watch-inc-title").textContent = d.watchIncTitle;

    $("hist-title").textContent = d.histTitle;
    $("hist-subtitle").textContent = d.histSubtitle;
    $("btn-hist-refresh").textContent = d.histRefresh;
    $("hist-table-title").textContent = d.histTableTitle;
    $("compare-title").textContent = d.compareTitle;
    $("btn-close-compare").textContent = d.close;
    $("history-badge").textContent = String(state.historyRuns.length);
  }

  function renderProfilesAndModules() {
    const d = t();
    $("profile-pills").innerHTML = state.profiles.map((p) =>
      `<button type="button" class="profile-pill ${state.activeProfile === p.id ? "active" : ""}" data-profile="${esc(p.id)}">${esc(d.profileNames[p.id] || p.name)}</button>`
    ).join("");
    $("selector-count").textContent = `${state.selectedIds.size}/${state.availableChecks.length}`;
    $("check-pills").innerHTML = state.availableChecks.map((c) => {
      const sel = state.selectedIds.has(c.id);
      return `<button type="button" class="check-pill ${sel ? "selected" : ""}" data-check-id="${esc(c.id)}"><span class="pill-dot"></span><span>${esc(checkLabel(c.id, c.name))}</span></button>`;
    }).join("");
    const canRun = !state.running && state.selectedIds.size > 0;
    $("btn-run").disabled = !canRun;
    $("btn-quick").disabled = !canRun;
    $("empty-run").disabled = !canRun;
    $("empty-quick").disabled = !canRun;
    const canExp = Boolean(state.runId && state.report && !state.running);
    ["export-json", "export-md", "export-html", "export-isp", "btn-copy-isp"].forEach((id) => { $(id).disabled = !canExp; });
  }

  function renderProgress() {
    if (state.progressPhase === "idle") { $("progress-panel").hidden = true; return; }
    $("progress-panel").hidden = false;
    $("progress-dot").className = `pulse-dot ${state.progressPhase === "done" ? "done" : state.progressPhase === "error" ? "error" : ""}`;
    $("progress-text").textContent = state.progressMessage || t().preparing;
    const total = Math.max(state.totalPlanned, state.completedCount, 1);
    $("progress-count").textContent = `${state.completedCount} / ${total}`;
    $("progress-fill").style.width = `${state.progressPhase === "done" ? 100 : Math.min(98, Math.round((state.completedCount / total) * 100))}%`;
    if (state.startedAt > 0) $("progress-elapsed").textContent = `${((Date.now() - state.startedAt) / 1000).toFixed(1)}s`;
  }

  function renderLedgerStrip() {
    const el = $("ledger-strip");
    if (!el) return;
    const d = t();
    const sp = (state.resultsById.speed_test && state.resultsById.speed_test.metrics) || {};
    const ip = (state.resultsById.internet_ping && state.resultsById.internet_ping.metrics) || {};
    const bb = (state.resultsById.bufferbloat && state.resultsById.bufferbloat.metrics) || {};
    const wf = (state.resultsById.wifi_link && state.resultsById.wifi_link.metrics) || {};
    const ne = (state.resultsById.net_env && state.resultsById.net_env.metrics) || {};
    const dn = (state.resultsById.dns_bench && state.resultsById.dns_bench.metrics) || {};

    const cells = [
      {
        label: d.ledgerDown,
        val: isNum(sp.download_mbps) ? fmt(sp.download_mbps, 1) : "—",
        unit: isNum(sp.download_mbps) ? "Mbps" : "",
        sub: isNum(sp.download_p90_mbps) ? `p90 ${fmt(sp.download_p90_mbps, 1)}${sp.streams ? ` · ${sp.streams} streams` : ""}` : (sp.edge_colo ? `edge ${sp.edge_colo}` : "—"),
      },
      {
        label: d.ledgerUp,
        val: isNum(sp.upload_mbps) ? fmt(sp.upload_mbps, 1) : "—",
        unit: isNum(sp.upload_mbps) ? "Mbps" : "",
        sub: isNum(sp.upload_p90_mbps) ? `p90 ${fmt(sp.upload_p90_mbps, 1)}${isNum(sp.ttfb_ms) ? ` · TTFB ${fmt(sp.ttfb_ms, 0)} ms` : ""}` : "—",
      },
      {
        label: d.ledgerIdle,
        val: isNum(ip.avg_ms) ? fmt(ip.avg_ms, 1) : "—",
        unit: isNum(ip.avg_ms) ? "ms" : "",
        sub: isNum(ip.jitter_ms) ? `p95 ${fmt(ip.p95_ms, 1)} · jit ${fmt(ip.jitter_ms, 1)}` : (isNum(ip.loss_pct) ? `loss ${fmt(ip.loss_pct, 0)}%` : "—"),
      },
      {
        label: d.ledgerBloat,
        val: bb.bloat_grade ? String(bb.bloat_grade) : "—",
        unit: isNum(bb.delta_ms) ? `+${fmt(bb.delta_ms, 0)} ms` : "",
        sub: (isNum(bb.download_delta_ms) || isNum(bb.upload_delta_ms))
          ? `DL +${fmt(bb.download_delta_ms, 0)} / UL +${fmt(bb.upload_delta_ms, 0)} ms`
          : (bb.culprit_segment === "isp_wan_modem" ? d.labels.culpritIsp : (bb.culprit_segment === "local_wifi_or_router" ? d.labels.culpritLocal : "—")),
      },
      {
        label: d.ledgerWifi,
        val: isNum(wf.signal_pct) ? `${Math.round(wf.signal_pct)}` : (wf.band || "—"),
        unit: isNum(wf.signal_pct) ? "%" : "",
        sub: wf.band ? `${wf.band}${wf.channel != null ? ` · ch ${wf.channel}` : ""}${isNum(wf.est_rssi_dbm) ? ` · ${wf.est_rssi_dbm} dBm` : ""}` : (wf.state || "—"),
      },
      {
        label: d.ledgerStack,
        val: ne.nat_type || (isNum(dn.fastest_ms) ? fmt(dn.fastest_ms, 1) : "—"),
        unit: (!ne.nat_type && isNum(dn.fastest_ms)) ? "ms DNS" : "",
        sub: isNum(ne.path_mtu)
          ? `MTU ${ne.path_mtu}${ne.ipv6_available ? " · IPv6" : " · IPv4 only"}`
          : (dn.fastest_label ? `${dn.fastest_label} (${fmt(dn.fastest_ms, 1)} ms)` : "—"),
      },
    ];

    el.innerHTML = cells.map((c) =>
      `<div class="ledger-cell"><div class="ledger-label">${esc(c.label)}</div><div class="ledger-value">${esc(c.val)}${c.unit ? `<small>${esc(c.unit)}</small>` : ""}</div><div class="ledger-sub mono">${esc(c.sub)}</div></div>`
    ).join("");
  }

  function renderHeroAndInsights() {
    const r = state.report;
    if (!r) {
      $("topology-section").hidden = true;
      $("hero-card").hidden = true;
      $("findings-section").hidden = true;
      return;
    }
    const d = t();
    renderLedgerStrip();

    // Topology
    const topo = Array.isArray(r.topology) ? r.topology : [];
    if (topo.length) {
      $("topology-section").hidden = false;
      $("topology-meta").textContent = r.profile ? `profile: ${r.profile}` : "";
      $("topology-track").innerHTML = topo.map((n) => {
        const st = ["ok", "warn", "fail"].includes(n.status) ? `st-${n.status}` : "";
        return `<div class="topo-node ${st}"><span class="topo-dot"></span><span class="topo-name">${esc(n.label)}</span><span class="topo-sub mono">${esc(maskStr(n.subtitle))}</span><span class="topo-metric mono">${esc(maskStr(n.metric))}</span></div>`;
      }).join("");
    } else {
      $("topology-section").hidden = true;
    }

    // Hero
    $("hero-card").hidden = false;
    $("grade-badge").textContent = r.grade || "—";
    $("grade-badge").className = `grade-badge ${gradeClass(r.grade)}`;
    $("score-value").textContent = isNum(r.score) ? String(r.score) : "—";
    const dc = $("score-delta-chip");
    if (state.baselineDelta !== null && state.baselineDelta !== undefined) {
      dc.hidden = false;
      dc.textContent = `${state.baselineDelta > 0 ? "+" : ""}${state.baselineDelta} ${d.vsBaseline}`;
      dc.className = `delta-chip mono ${state.baselineDelta > 0 ? "delta-good" : state.baselineDelta < 0 ? "delta-bad" : "delta-flat"}`;
    } else { dc.hidden = true; }
    $("hero-headline").textContent = maskStr(r.headline || "—");
    $("hero-meta").innerHTML = [
      `<span class="meta-chip"><span>${esc(d.labels.host)}:</span><strong>${esc(maskStr(r.hostname, "host"))}</strong></span>`,
      `<span class="meta-chip"><span>${esc(d.labels.os)}:</span><strong>${esc(r.os_info || "—")}</strong></span>`,
      `<span class="meta-chip"><span>${esc(d.labels.time)}:</span><strong>${esc(fmtTime(r.timestamp))}</strong></span>`,
    ].join("");

    const subs = r.subscores || {};
    $("subscores-row").innerHTML =
      renderSubscoreBar(d.subResp, subs.responsiveness) +
      renderSubscoreBar(d.subStab, subs.stability) +
      renderSubscoreBar(d.subSpeed, subs.speed);

    const wls = Array.isArray(r.workloads) ? r.workloads : [];
    $("workloads-grid").innerHTML = wls.map((w) => {
      const cls = w.status === "good" ? "pill-green" : w.status === "fair" ? "pill-amber" : "pill-red";
      return `<div class="wl-card"><span class="wl-name">${esc(w.name)}</span><span class="wl-verdict">${esc(w.verdict || "")}</span><span class="tiny-tag ${cls}">${esc(w.grade || "—")}</span></div>`;
    }).join("");

    // Findings
    $("findings-section").hidden = false;
    const findings = Array.isArray(r.findings) ? r.findings : [];
    $("findings-count").textContent = String(findings.length);
    $("findings-list").innerHTML = findings.length
      ? findings.map((f) => {
          const sk = ["high", "medium", "low", "info"].includes(f.severity) ? f.severity : "info";
          return `<article class="finding-item sev-${sk}"><span class="sev-pill">${esc(d.severity[sk] || sk.toUpperCase())}</span><div><div><span class="finding-title">${esc(maskStr(f.title))}</span><span class="finding-cat">[${esc(f.category)}]</span></div><div class="finding-detail">${esc(maskStr(f.detail))}</div><div class="finding-rec"><strong>${esc(d.rec)}:</strong> ${esc(maskStr(f.recommendation))}</div></div></article>`;
        }).join("")
      : `<div class="findings-empty">${esc(d.noFindings)}</div>`;
  }

  function renderCards() {
    const ids = state.runOrder.length ? state.runOrder : Object.keys(state.resultsById);
    if (!ids.length) {
      $("results-section").hidden = true;
      $("empty-state").hidden = Boolean(state.running || state.report);
      return;
    }
    $("empty-state").hidden = true;
    $("results-section").hidden = false;
    const d = t();
    $("cards-grid").innerHTML = ids.map((id) => {
      const meta = state.availableChecks.find((c) => c.id === id);
      const res = state.resultsById[id];
      const running = state.runningCheckId === id && !res;
      const title = checkLabel(id, (res && res.name) || (meta && meta.name) || id);
      if (!res) {
        return `<article class="check-card ${running ? "is-running" : ""}"><div class="card-head"><div><h4 class="card-title">${esc(title)}</h4><span class="card-id">${esc(id)}</span></div><span class="status-badge ${running ? "status-running" : "status-pending"}">${esc(running ? d.status.running : d.status.pending)}</span></div><div class="running-placeholder">${running ? '<span class="spinner"></span>' : ""}<span>${esc(running ? d.labels.measuring : d.labels.waiting)}</span></div></article>`;
      }
      const st = ["ok", "warn", "fail", "error", "skipped"].includes(res.status) ? res.status : "ok";
      const dur = isNum(res.duration_ms) && res.duration_ms > 0 ? `${res.duration_ms} ms` : "";
      return `<article class="check-card status-${st}"><div class="card-head"><div><h4 class="card-title">${esc(title)}</h4><span class="card-id">${esc(id)}</span></div><div class="card-badges">${dur ? `<span class="duration-tag">${esc(dur)}</span>` : ""}<span class="status-badge status-${st}">${esc(d.status[st] || st)}</span></div></div><div class="card-summary">${esc(maskStr(res.summary || ""))}</div><div class="card-body">${renderCardBody(res)}</div></article>`;
    }).join("");
  }

  function renderWatchView() {
    const snap = state.watchSnap;
    const st = (snap && snap.stats) || {};
    const h = (st.health || (state.watchRunning ? "healthy" : "idle")).toUpperCase();
    $("wk-health").textContent = h;
    $("wk-health").className = `kpi-val ${st.health || ""}`;
    $("wk-cur").textContent = isNum(st.current_ms) ? `${st.current_ms} ms` : "—";
    $("wk-p95").textContent = isNum(st.p95_ms) ? `${st.p95_ms} ms` : "—";
    $("wk-jit").textContent = isNum(st.jitter_ms) ? `${st.jitter_ms} ms` : "—";
    $("wk-loss").textContent = isNum(st.loss_pct) ? `${st.loss_pct}%` : "—";
    $("wk-up").textContent = isNum(st.uptime_pct) ? `${st.uptime_pct}%` : "—";

    const samples = (snap && Array.isArray(snap.samples)) ? snap.samples.slice(-120) : [];
    const box = $("watch-chart-box");
    if (samples.length < 2) {
      box.innerHTML = `<div class="note-line" style="padding:56px 0;text-align:center">${state.watchRunning ? "Collecting samples..." : "Start the monitor to stream live latency."}</div>`;
    } else {
      const w = 900, ht = 190, px = 36, py = 14, iw = w - px - 12, ih = ht - py - 24;
      const vals = samples.flatMap((s) => [s.inet_ms, s.gw_ms]).filter(isNum);
      const maxV = Math.max(...vals, 30);
      const x = (i) => px + (i / Math.max(1, samples.length - 1)) * iw;
      const y = (v) => py + ih - (v / maxV) * ih;
      const buildLine = (key) => {
        let segs = [], cur = [];
        samples.forEach((s, i) => {
          if (isNum(s[key])) cur.push(`${x(i).toFixed(1)},${y(s[key]).toFixed(1)}`);
          else if (cur.length) { segs.push(`M ${cur.join(" L ")}`); cur = []; }
        });
        if (cur.length) segs.push(`M ${cur.join(" L ")}`);
        return segs.join(" ");
      };
      const drops = samples.map((s, i) => s.inet_lost ? `<line x1="${x(i).toFixed(1)}" y1="${py}" x2="${x(i).toFixed(1)}" y2="${py + ih}" stroke="var(--coral)" stroke-width="2" opacity="0.65"/>` : "").join("");
      box.innerHTML = `<svg viewBox="0 0 ${w} ${ht}" style="width:100%;height:190px;display:block">
        <line x1="${px}" y1="${py + ih}" x2="${w - 12}" y2="${py + ih}" stroke="var(--border-strong)"/>
        <text x="${px - 6}" y="${py + 8}" font-size="10" fill="var(--text-muted)" text-anchor="end">${Math.round(maxV)}ms</text>
        <text x="${px - 6}" y="${py + ih}" font-size="10" fill="var(--text-muted)" text-anchor="end">0</text>
        ${drops}
        <path d="${buildLine("gw_ms")}" fill="none" stroke="var(--teal)" stroke-width="2" stroke-linejoin="round"/>
        <path d="${buildLine("inet_ms")}" fill="none" stroke="var(--cyan)" stroke-width="2.2" stroke-linejoin="round"/>
      </svg>`;
    }

    const incs = (snap && Array.isArray(snap.incidents)) ? snap.incidents : [];
    $("watch-inc-count").textContent = String(incs.length);
    $("watch-incidents").innerHTML = incs.length
      ? `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>Type</th><th>Likely Cause</th><th>Start</th><th>End</th><th style="text-align:right">Samples</th><th style="text-align:right">Peak</th></tr></thead><tbody>${incs.map((ic) => `<tr><td><span class="tiny-tag ${ic.type === "outage" ? "pill-red" : "pill-amber"}">${esc(ic.type)}</span></td><td>${esc(ic.cause)}</td><td class="mono">${esc(fmtTime(ic.start_ts))}</td><td class="mono">${esc(ic.end_ts ? fmtTime(ic.end_ts) : "active")}</td><td class="num">${ic.samples}</td><td class="num">${isNum(ic.peak_ms) ? `${ic.peak_ms} ms` : "—"}</td></tr>`).join("")}</tbody></table></div>`
      : `<div class="note-line">${esc(t().watchNoInc)}</div>`;
  }

  function renderHistoryView() {
    const d = t();
    const runs = state.historyRuns;
    $("hist-count-lbl").textContent = String(runs.length);
    const trendBox = $("history-trend-box");
    if (runs.length < 2) {
      trendBox.innerHTML = `<div class="note-line" style="padding:52px 0;text-align:center">${esc(d.histEmpty)}</div>`;
    } else {
      const chrono = runs.slice().reverse();
      const w = 900, ht = 150, px = 34, py = 14, iw = w - px - 14, ih = ht - py - 24;
      const x = (i) => px + (i / (chrono.length - 1)) * iw;
      const y = (s) => py + ih - (Math.max(0, Math.min(100, s)) / 100) * ih;
      const path = `M ${chrono.map((r, i) => `${x(i).toFixed(1)},${y(r.score).toFixed(1)}`).join(" L ")}`;
      const dots = chrono.map((r, i) => `<circle class="pt-hit" cx="${x(i).toFixed(1)}" cy="${y(r.score).toFixed(1)}" r="4.5" fill="${r.pinned ? "var(--emerald)" : "var(--cyan)"}" data-tip="${esc(`${fmtTime(r.timestamp)} · ${r.grade} (${r.score}/100)`)}"/>`).join("");
      trendBox.innerHTML = `<svg viewBox="0 0 ${w} ${ht}" style="width:100%;height:150px;display:block">
        <line x1="${px}" y1="${y(100)}" x2="${w - 14}" y2="${y(100)}" stroke="var(--border)" stroke-dasharray="3 3"/>
        <line x1="${px}" y1="${y(50)}" x2="${w - 14}" y2="${y(50)}" stroke="var(--border)" stroke-dasharray="3 3"/>
        <text x="${px - 5}" y="${y(100) + 3}" font-size="9.5" fill="var(--text-muted)" text-anchor="end">100</text>
        <text x="${px - 5}" y="${y(50) + 3}" font-size="9.5" fill="var(--text-muted)" text-anchor="end">50</text>
        <path d="${path}" fill="none" stroke="var(--cyan)" stroke-width="2.2" stroke-linejoin="round"/>
        ${dots}
      </svg>`;
    }

    const cp = $("compare-panel");
    if (state.compareData) {
      cp.hidden = false;
      const c = state.compareData;
      const tiles = (c.metrics || []).map((m) => {
        const cls = m.improved === true ? "delta-good" : m.improved === false ? "delta-bad" : "delta-flat";
        const deltaStr = isNum(m.delta) ? `${m.delta > 0 ? "+" : ""}${m.delta} ${m.unit}` : "—";
        return `<div class="compare-tile"><div class="micro-label">${esc(m.label)}</div><div class="compare-vals"><span>${esc(m.before ?? "—")} → <strong>${esc(m.after ?? "—")}</strong></span><span class="delta-chip ${cls}">${esc(deltaStr)}</span></div></div>`;
      }).join("");
      $("compare-body").innerHTML = `<div class="pill-row" style="margin-bottom:10px">${kvPill("Baseline", `${c.grade_before} (${c.score_before})`)}${kvPill("Current", `${c.grade_after} (${c.score_after})`, c.score_delta >= 0 ? "pill-green" : "pill-red")}</div><div class="compare-grid">${tiles}</div>`;
    } else { cp.hidden = true; }

    const wrap = $("history-table-wrap");
    if (!runs.length) {
      wrap.innerHTML = `<div class="note-line" style="padding:14px">${esc(d.histEmpty)}</div>`;
      return;
    }
    wrap.innerHTML = `<table class="data-table"><thead><tr><th>Time</th><th>Profile</th><th>Grade</th><th style="text-align:right">Down</th><th style="text-align:right">Up</th><th style="text-align:right">Ping</th><th>Bloat</th><th>Actions</th></tr></thead><tbody>${runs.map((r) => `<tr class="${r.run_id === state.runId ? "is-current" : ""}">
      <td class="mono">${esc(fmtTime(r.timestamp))}</td>
      <td>${esc(r.profile || "full")}</td>
      <td><span class="tiny-tag ${r.score >= 80 ? "pill-green" : r.score >= 65 ? "pill-amber" : "pill-red"}">${esc(r.grade)} · ${r.score}</span>${r.pinned ? ` <span class="tiny-tag pill-accent">${esc(d.pinned)}</span>` : ""}</td>
      <td class="num">${esc(isNum(r.download_mbps) ? `${fmt(r.download_mbps, 1)}` : "—")}</td>
      <td class="num">${esc(isNum(r.upload_mbps) ? `${fmt(r.upload_mbps, 1)}` : "—")}</td>
      <td class="num">${esc(isNum(r.internet_ping_ms) ? `${fmt(r.internet_ping_ms, 1)} ms` : "—")}</td>
      <td>${esc(r.bloat_grade || "—")}</td>
      <td><div class="action-btns">
        <button class="mini-btn" data-h-act="view" data-rid="${esc(r.run_id)}">${esc(d.view)}</button>
        <button class="mini-btn ${r.pinned ? "pinned" : ""}" data-h-act="pin" data-rid="${esc(r.run_id)}">${esc(r.pinned ? d.pinned : d.pin)}</button>
        <button class="mini-btn" data-h-act="compare" data-rid="${esc(r.run_id)}" ${state.pinnedId && state.pinnedId !== r.run_id ? "" : "disabled"}>${esc(d.compare)}</button>
        <button class="mini-btn danger" data-h-act="del" data-rid="${esc(r.run_id)}">${esc(d.del)}</button>
      </div></td>
    </tr>`).join("")}</tbody></table>`;
  }

  function renderAll() {
    renderStatic();
    renderProfilesAndModules();
    renderProgress();
    renderHeroAndInsights();
    renderCards();
    if (state.view === "watch") renderWatchView();
    if (state.view === "history") renderHistoryView();
  }

  /* ==================== API FLOWS ==================== */
  function stopStream() {
    if (state.eventSource) { state.eventSource.close(); state.eventSource = null; }
    if (state.elapsedTimer) { clearInterval(state.elapsedTimer); state.elapsedTimer = null; }
  }

  async function startRun(quickOverride) {
    if (state.running) return;
    const selected = state.availableChecks.map((c) => c.id).filter((id) => state.selectedIds.has(id));
    if (!selected.length) { showError(t().noChecks); return; }

    stopStream();
    showError("");
    state.running = true;
    state.runId = null;
    state.report = null;
    state.baselineDelta = null;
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
      if (state.running && state.startedAt > 0) $("progress-elapsed").textContent = `${((Date.now() - state.startedAt) / 1000).toFixed(1)}s`;
    }, 100);

    try {
      const resp = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          profile: state.activeProfile,
          checks: selected.length === state.availableChecks.length ? null : selected,
          quick: Boolean(quickOverride),
          save: true,
        }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      state.runId = data.run_id;
      openStream(data.run_id);
    } catch (err) {
      stopStream();
      state.running = false;
      state.progressPhase = "error";
      state.progressMessage = t().runFailed;
      showError(err.message || t().runFailed);
      renderAll();
    }
  }

  async function cancelRun() {
    if (!state.running || !state.runId) return;
    try {
      await fetch("/api/cancel", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ run_id: state.runId }) });
    } catch { /* ignore */ }
  }

  function openStream(runId) {
    const es = new EventSource(`/api/stream?run_id=${encodeURIComponent(runId)}`);
    state.eventSource = es;
    es.addEventListener("check_start", (ev) => {
      try {
        const d = JSON.parse(ev.data);
        state.runningCheckId = d.id;
        state.totalPlanned = d.total || state.totalPlanned;
        state.progressMessage = `${t().runningCheck}: ${checkLabel(d.id, d.name)}`;
        renderProgress(); renderCards();
      } catch { /* ignore */ }
    });
    es.addEventListener("check_done", (ev) => {
      try {
        const d = JSON.parse(ev.data);
        if (d.id) {
          if (!state.runOrder.includes(d.id)) state.runOrder.push(d.id);
          state.resultsById[d.id] = d;
          if (state.runningCheckId === d.id) state.runningCheckId = null;
          state.completedCount = Object.keys(state.resultsById).length;
        }
        renderProgress(); renderCards();
      } catch { /* ignore */ }
    });
    es.addEventListener("report_done", async (ev) => {
      try {
        const r = JSON.parse(ev.data);
        applyReport(r);
      } finally {
        stopStream();
        state.running = false;
        state.runningCheckId = null;
        state.progressPhase = "done";
        state.progressMessage = t().completed;
        await loadHistory();
        if (state.pinnedId && state.pinnedId !== state.runId) {
          try {
            const cr = await fetch(`/api/diff?current=${encodeURIComponent(state.runId)}&baseline=${encodeURIComponent(state.pinnedId)}`);
            if (cr.ok) state.baselineDelta = (await cr.json()).score_delta;
          } catch { /* ignore */ }
        }
        renderAll();
      }
    });
    es.addEventListener("run_cancelled", () => {
      stopStream();
      state.running = false;
      state.runningCheckId = null;
      state.progressPhase = "error";
      state.progressMessage = t().cancelled;
      renderAll();
    });
    es.addEventListener("run_error", (ev) => {
      stopStream();
      state.running = false;
      state.runningCheckId = null;
      state.progressPhase = "error";
      state.progressMessage = t().runFailed;
      try { showError(JSON.parse(ev.data).error || t().runFailed); } catch { showError(t().runFailed); }
      renderAll();
    });
    es.onerror = () => {
      if (!state.running) return;
      stopStream();
      state.running = false;
      state.progressPhase = "error";
      state.progressMessage = t().sseDisconnected;
      showError(t().sseDisconnected);
      renderAll();
    };
  }

  function applyReport(r) {
    state.report = r;
    state.resultsById = {};
    state.runOrder = [];
    (r.checks || []).forEach((c) => {
      if (c && c.id) { state.runOrder.push(c.id); state.resultsById[c.id] = c; }
    });
    state.completedCount = state.runOrder.length;
    state.totalPlanned = Math.max(state.totalPlanned, state.completedCount);
    const wifi = state.resultsById.wifi_link;
    if (wifi && wifi.metrics && wifi.metrics.band) state.spectrumBand = wifi.metrics.band;
  }

  function exportFile(format) {
    if (!state.runId || !state.report) return;
    const url = `/api/report?run_id=${encodeURIComponent(state.runId)}&format=${encodeURIComponent(format)}&redact=${state.redact ? "1" : "0"}`;
    const a = document.createElement("a");
    a.href = url;
    a.download = format === "isp" ? "netpulse-isp-ticket.txt" : `netpulse-report.${format}`;
    document.body.appendChild(a); a.click(); a.remove();
  }

  async function copyIspTicket() {
    if (!state.runId || !state.report) return;
    try {
      const resp = await fetch(`/api/report?run_id=${encodeURIComponent(state.runId)}&format=isp&redact=${state.redact ? "1" : "0"}`);
      const text = await resp.text();
      if (navigator.clipboard) await navigator.clipboard.writeText(text);
      showToast(t().copiedIsp);
    } catch { showError("Failed to copy ISP ticket."); }
  }

  async function loadHistory() {
    try {
      const resp = await fetch("/api/runs?limit=50");
      if (!resp.ok) return;
      const data = await resp.json();
      state.historyRuns = Array.isArray(data.runs) ? data.runs : [];
      state.pinnedId = data.pinned_id || null;
      $("history-badge").textContent = String(state.historyRuns.length);
      if (state.view === "history") renderHistoryView();
    } catch { /* ignore */ }
  }

  async function openHistoryRun(runId) {
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(runId)}`);
      if (!resp.ok) return;
      const data = await resp.json();
      state.runId = data.run_id;
      applyReport(data.report);
      state.baselineDelta = null;
      state.view = "diagnose";
      state.progressPhase = "idle";
      renderAll();
    } catch { /* ignore */ }
  }

  function connectWatchStream() {
    if (state.watchSource) return;
    const es = new EventSource("/api/watch/stream");
    state.watchSource = es;
    es.addEventListener("snapshot", (ev) => {
      try {
        state.watchSnap = JSON.parse(ev.data);
        state.watchRunning = Boolean(state.watchSnap.running);
        renderStatic();
        if (state.view === "watch") renderWatchView();
      } catch { /* ignore */ }
    });
    es.addEventListener("sample", (ev) => {
      try {
        const d = JSON.parse(ev.data);
        if (!state.watchSnap) state.watchSnap = { samples: [], incidents: [], stats: {} };
        state.watchSnap.samples.push(d.sample);
        if (state.watchSnap.samples.length > 300) state.watchSnap.samples.shift();
        state.watchSnap.stats = d.stats;
        state.watchSnap.incidents = d.incidents;
        state.watchRunning = true;
        if (state.view === "watch") renderWatchView();
      } catch { /* ignore */ }
    });
  }

  async function toggleWatch() {
    if (state.watchRunning) {
      await fetch("/api/watch/stop", { method: "POST" });
      state.watchRunning = false;
      if (state.watchSource) { state.watchSource.close(); state.watchSource = null; }
      renderAll();
    } else {
      const target = $("watch-target").value.trim() || "1.1.1.1";
      const interval = Number($("watch-interval").value) || 1;
      const resp = await fetch("/api/watch/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target, interval }),
      });
      if (resp.ok) {
        state.watchSnap = await resp.json();
        state.watchRunning = true;
        connectWatchStream();
        renderAll();
      }
    }
  }

  /* ==================== BOOTSTRAP & EVENTS ==================== */
  async function bootstrap() {
    try {
      const [cRes, pRes, wRes] = await Promise.all([
        fetch("/api/checks"),
        fetch("/api/profiles"),
        fetch("/api/watch/status"),
      ]);
      if (cRes.ok) {
        const list = await cRes.json();
        if (Array.isArray(list) && list.length) {
          state.availableChecks = list;
          state.selectedIds = new Set(list.filter((c) => c.default_enabled !== false).map((c) => c.id));
        }
      }
      if (pRes.ok) {
        const plist = await pRes.json();
        if (Array.isArray(plist) && plist.length) state.profiles = plist;
      }
      if (wRes.ok) {
        state.watchSnap = await wRes.json();
        state.watchRunning = Boolean(state.watchSnap.running);
        if (state.watchRunning) connectWatchStream();
      }
    } catch { /* fallback defaults stay usable */ }
    await loadHistory();
    // Auto-load the latest saved run so returning users see immediate telemetry.
    if (!state.report && state.historyRuns.length > 0) {
      try {
        const rResp = await fetch(`/api/runs/${encodeURIComponent(state.historyRuns[0].run_id)}`);
        if (rResp.ok) {
          const data = await rResp.json();
          state.runId = data.run_id;
          applyReport(data.report);
          if (state.pinnedId && state.pinnedId !== state.runId) {
            try {
              const cr = await fetch(`/api/diff?current=${encodeURIComponent(state.runId)}&baseline=${encodeURIComponent(state.pinnedId)}`);
              if (cr.ok) state.baselineDelta = (await cr.json()).score_delta;
            } catch { /* ignore */ }
          }
        }
      } catch { /* ignore */ }
    }
    renderAll();
  }

  document.querySelectorAll(".nav-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      state.view = tab.dataset.view;
      if (state.view === "history") loadHistory();
      renderAll();
    });
  });

  $("lang-toggle").addEventListener("click", (ev) => {
    const pill = ev.target.closest("[data-lang]");
    if (pill) {
      state.lang = pill.dataset.lang;
    } else {
      const order = ["en", "tr", "zh"];
      state.lang = order[(order.indexOf(state.lang) + 1) % order.length];
    }
    savePref("netpulse_lang", state.lang);
    renderAll();
  });

  $("theme-toggle").addEventListener("click", () => {
    state.theme = state.theme === "dark" ? "light" : "dark";
    savePref("netpulse_theme", state.theme);
    renderAll();
  });

  $("privacy-toggle").addEventListener("click", () => {
    state.redact = !state.redact;
    savePref("netpulse_redact", state.redact ? "1" : "0");
    showToast(state.redact ? t().redactedToast : t().unredactedToast);
    renderAll();
  });

  $("btn-modules-toggle").addEventListener("click", () => {
    state.modulesOpen = !state.modulesOpen;
    $("selector-bar").hidden = !state.modulesOpen;
    $("btn-modules-toggle").setAttribute("aria-expanded", String(state.modulesOpen));
  });

  $("profile-pills").addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-profile]");
    if (!btn) return;
    const prof = state.profiles.find((p) => p.id === btn.dataset.profile);
    if (!prof) return;
    state.activeProfile = prof.id;
    state.selectedIds = prof.checks
      ? new Set(prof.checks)
      : new Set(state.availableChecks.map((c) => c.id));
    renderProfilesAndModules();
  });

  $("check-pills").addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-check-id]");
    if (!btn) return;
    const id = btn.dataset.checkId;
    if (state.selectedIds.has(id)) state.selectedIds.delete(id);
    else state.selectedIds.add(id);
    renderProfilesAndModules();
  });

  $("btn-select-all").addEventListener("click", () => {
    state.selectedIds = new Set(state.availableChecks.map((c) => c.id));
    renderProfilesAndModules();
  });
  $("btn-clear-all").addEventListener("click", () => {
    state.selectedIds.clear();
    renderProfilesAndModules();
  });

  $("btn-run").addEventListener("click", () => {
    const prof = state.profiles.find((p) => p.id === state.activeProfile);
    startRun(Boolean(prof && prof.quick));
  });
  $("btn-quick").addEventListener("click", () => startRun(true));
  $("btn-cancel").addEventListener("click", cancelRun);
  $("empty-run").addEventListener("click", () => startRun(false));
  $("empty-quick").addEventListener("click", () => startRun(true));

  ["export-json", "export-md", "export-html", "export-isp"].forEach((id) => {
    $(id).addEventListener("click", (ev) => exportFile(ev.currentTarget.dataset.format));
  });
  $("btn-copy-isp").addEventListener("click", copyIspTicket);

  $("cards-grid").addEventListener("click", (ev) => {
    const tab = ev.target.closest("[data-band]");
    if (!tab) return;
    state.spectrumBand = tab.dataset.band;
    renderCards();
  });

  $("btn-watch-toggle").addEventListener("click", toggleWatch);
  $("btn-hist-refresh").addEventListener("click", loadHistory);
  $("btn-close-compare").addEventListener("click", () => { state.compareData = null; renderHistoryView(); });

  $("history-table-wrap").addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-h-act]");
    if (!btn) return;
    const act = btn.dataset.hAct, rid = btn.dataset.rid;
    if (act === "view") await openHistoryRun(rid);
    else if (act === "pin") {
      await fetch(`/api/runs/${encodeURIComponent(rid)}/pin`, { method: "POST" });
      await loadHistory();
    } else if (act === "compare" && state.pinnedId) {
      const resp = await fetch(`/api/diff?current=${encodeURIComponent(rid)}&baseline=${encodeURIComponent(state.pinnedId)}`);
      if (resp.ok) { state.compareData = await resp.json(); renderHistoryView(); }
    } else if (act === "del") {
      await fetch(`/api/runs/${encodeURIComponent(rid)}`, { method: "DELETE" });
      await loadHistory();
    }
  });

  // Floating tooltip for interactive SVG elements
  document.addEventListener("mousemove", (ev) => {
    const tgt = ev.target.closest && ev.target.closest("[data-tip]");
    if (!tgt) { tooltipEl.hidden = true; return; }
    tooltipEl.textContent = tgt.getAttribute("data-tip") || "";
    tooltipEl.hidden = false;
    tooltipEl.style.left = `${Math.min(window.innerWidth - 180, ev.clientX + 12)}px`;
    tooltipEl.style.top = `${Math.max(8, ev.clientY - 28)}px`;
  });

  renderAll();
  bootstrap();
})();
