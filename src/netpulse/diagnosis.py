"""Rule-based bottleneck interpreter, sub-scores, workload grades, and topology builder."""

from __future__ import annotations

from typing import Any

from .models import CheckResult, DiagnosisItem

_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def _num(mapping: dict[str, Any], key: str) -> float | None:
    val = mapping.get(key)
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _grade_from_score(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 65:
        return "C"
    if score >= 50:
        return "D"
    return "F"


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> int:
    return int(round(max(lo, min(hi, val))))


def _is_legacy_radio(radio_type: str) -> bool:
    rt = radio_type.strip().lower()
    if not rt:
        return False
    modern_tokens = (
        "802.11n",
        "802.11ac",
        "802.11ax",
        "802.11be",
        "wi-fi 4",
        "wi-fi 5",
        "wi-fi 6",
        "wi-fi 7",
    )
    if any(tok in rt for tok in modern_tokens):
        return False
    legacy_tokens = ("802.11b", "802.11g", "802.11a")
    return any(tok in rt for tok in legacy_tokens)


def _find_system_dns_ms(metrics: dict[str, Any]) -> tuple[str | None, float | None]:
    """Return (label_or_ip, avg_ms) for the system DNS entry, if present."""
    results = metrics.get("results") or []
    if not isinstance(results, list):
        return None, None
    system_ip = metrics.get("system_dns")
    for row in results:
        if not isinstance(row, dict):
            continue
        if row.get("is_system"):
            avg = _num(row, "avg_ms")
            if avg is not None:
                label = str(row.get("label") or system_ip or "System DNS")
                return label, avg
    if system_ip:
        for row in results:
            if isinstance(row, dict) and str(row.get("ip")) == str(system_ip):
                avg = _num(row, "avg_ms")
                if avg is not None:
                    return str(row.get("label") or system_ip), avg
    return None, None


def _build_headline(findings: list[DiagnosisItem]) -> str:
    actionable = [f for f in findings if f.severity in ("high", "medium")]
    if actionable:
        top = actionable[0]
        extra = len(actionable) - 1
        if extra == 0:
            return f"Primary bottleneck: {top.title}."
        noun = "issue" if extra == 1 else "issues"
        return f"Primary bottleneck: {top.title} (+{extra} other {noun} detected)."

    minor = [f for f in findings if f.severity == "low"]
    if minor:
        return "Connection looks mostly healthy, with minor tuning opportunities."

    return "Connection looks healthy — no major bottlenecks detected."


def _format_sqm_rate(mbps: float) -> str:
    target = max(1.0, mbps * 0.9)
    if target < 100.0:
        return f"{target:.1f} Mbps"
    return f"{int(round(target))} Mbps"


def diagnose(checks: list[CheckResult]) -> tuple[str, int, str, list[DiagnosisItem]]:
    """Interpret check results into (grade, score, headline, sorted_findings)."""
    score = 100
    findings: list[DiagnosisItem] = []
    by_id: dict[str, CheckResult] = {c.id: c for c in checks}

    gw = by_id.get("gateway_ping")
    gw_loss_val: float | None = None
    if gw is not None and gw.status not in ("error", "skipped"):
        gw_loss_val = _num(gw.metrics or {}, "loss_pct")

    speed_check = by_id.get("speed_test")
    speed_dl_val: float | None = None
    speed_ul_val: float | None = None
    if speed_check is not None and speed_check.status not in ("error", "skipped"):
        sm = speed_check.metrics or {}
        speed_dl_val = _num(sm, "download_mbps")
        speed_ul_val = _num(sm, "upload_mbps")

    # --- Wi-Fi Link ---
    wifi = by_id.get("wifi_link")
    wifi_rx_mbps: float | None = None
    if wifi is not None:
        m = wifi.metrics or {}
        if wifi.status == "error":
            findings.append(
                DiagnosisItem(
                    severity="info",
                    category="wifi_link",
                    title="Wi-Fi link check failed",
                    detail=wifi.error or wifi.summary,
                    recommendation="Verify the Wi-Fi adapter is enabled and retry the check.",
                )
            )
        elif wifi.status == "skipped":
            findings.append(
                DiagnosisItem(
                    severity="info",
                    category="wifi_link",
                    title="Not connected over Wi-Fi",
                    detail=wifi.summary or "Wi-Fi adapter is disconnected or Ethernet is active.",
                    recommendation="No wireless tuning needed if using Ethernet; reconnect Wi-Fi to inspect radio metrics.",
                )
            )
        else:
            state = str(m.get("state") or "").lower()
            band = str(m.get("band") or "")
            radio_type = str(m.get("radio_type") or "")
            signal_pct = _num(m, "signal_pct")
            rx_mbps = _num(m, "rx_mbps")
            tx_mbps = _num(m, "tx_mbps")
            est_width = _num(m, "est_width_mhz")
            wifi_rx_mbps = rx_mbps

            disconnected_hint = (
                "disconnect" in state
                or (
                    not band
                    and signal_pct is None
                    and rx_mbps is None
                    and any(
                        tok in (wifi.summary or "").lower()
                        for tok in ("disconnect", "ethernet", "no wi-fi", "no wireless")
                    )
                )
            )

            if disconnected_hint:
                findings.append(
                    DiagnosisItem(
                        severity="info",
                        category="wifi_link",
                        title="Not connected over Wi-Fi",
                        detail=wifi.summary or "Wi-Fi appears disconnected or Ethernet is in use.",
                        recommendation="No Wi-Fi link adjustments apply while disconnected or on Ethernet.",
                    )
                )
            else:
                if _is_legacy_radio(radio_type):
                    score -= 20
                    findings.append(
                        DiagnosisItem(
                            severity="high",
                            category="wifi_link",
                            title=f"Legacy Wi-Fi standard ({radio_type})",
                            detail=(
                                f"Adapter is connected using {radio_type}, which severely limits throughput "
                                "and increases airtime contention."
                            ),
                            recommendation=(
                                "Enable 802.11n/ac/ax (Wi-Fi 4/5/6) on your router and update the Wi-Fi adapter driver."
                            ),
                        )
                    )

                if band == "2.4 GHz" and rx_mbps is not None and rx_mbps <= 72:
                    is_severe = rx_mbps <= 54
                    score -= 18 if is_severe else 14
                    width_note = f" (~{int(est_width)} MHz)" if est_width else ""
                    tx_note = f" / Tx {tx_mbps:.0f} Mbps" if tx_mbps is not None else ""
                    findings.append(
                        DiagnosisItem(
                            severity="high" if is_severe else "medium",
                            category="wifi_link",
                            title="2.4 GHz single-stream/narrow link bottleneck",
                            detail=(
                                f"Connected on 2.4 GHz{width_note} at Rx {rx_mbps:.0f} Mbps{tx_note}. "
                                "This caps real-world throughput well below link speed."
                            ),
                            recommendation=(
                                "Connect to a 5 GHz or 6 GHz network if available, move closer to the router, "
                                "or check router/adapter settings to allow wider channels and modern radio modes."
                            ),
                        )
                    )

                if signal_pct is not None:
                    if signal_pct < 40:
                        score -= 20
                        rssi = m.get("est_rssi_dbm")
                        rssi_txt = f" (~{rssi} dBm)" if rssi is not None else ""
                        findings.append(
                            DiagnosisItem(
                                severity="high",
                                category="wifi_link",
                                title="Very weak Wi-Fi signal",
                                detail=f"Signal strength is {int(signal_pct)}%{rssi_txt}, causing retries and drops.",
                                recommendation=(
                                    "Move closer to the access point, reduce obstructions, or add a mesh node/repeater."
                                ),
                            )
                        )
                    elif signal_pct < 60:
                        score -= 10
                        rssi = m.get("est_rssi_dbm")
                        rssi_txt = f" (~{rssi} dBm)" if rssi is not None else ""
                        findings.append(
                            DiagnosisItem(
                                severity="medium",
                                category="wifi_link",
                                title="Moderate/weak Wi-Fi signal",
                                detail=f"Signal strength is {int(signal_pct)}%{rssi_txt}, which can reduce link rate.",
                                recommendation=(
                                    "Reposition the router or PC antenna for a cleaner line of sight."
                                ),
                            )
                        )

    # --- Channel Scan ---
    scan = by_id.get("channel_scan")
    if scan is not None and scan.status not in ("error", "skipped"):
        m = scan.metrics or {}
        co_ch = _num(m, "co_channel_count") or 0
        adj = _num(m, "adjacent_count") or 0
        cur_ch = m.get("current_channel")
        rec_ch = m.get("recommended_channel")

        if co_ch >= 1 or adj >= 2:
            if co_ch >= 4 or (co_ch >= 2 and adj >= 2):
                sev = "high"
                score -= 14
            elif co_ch >= 2 or adj >= 4:
                sev = "medium"
                score -= 9
            else:
                sev = "low"
                score -= 5

            cur_txt = f" on channel {cur_ch}" if cur_ch is not None else ""
            if rec_ch is not None and rec_ch != cur_ch:
                rec = f"Switch your router to channel {rec_ch} (or move to 5 GHz if available)."
            else:
                rec = "Move to 5 GHz if supported, or choose a less crowded non-overlapping channel (1, 6, or 11)."

            findings.append(
                DiagnosisItem(
                    severity=sev,
                    category="channel_scan",
                    title="Wi-Fi channel congestion detected",
                    detail=(
                        f"Found {int(co_ch)} co-channel and {int(adj)} adjacent-channel "
                        f"networks{cur_txt}."
                    ),
                    recommendation=rec,
                )
            )

    # --- Gateway Ping ---
    if gw is not None and gw.status not in ("error", "skipped"):
        m = gw.metrics or {}
        loss = _num(m, "loss_pct") or 0.0
        max_ms = _num(m, "max_ms") or 0.0
        jitter = _num(m, "jitter_ms") or 0.0
        avg_ms = _num(m, "avg_ms")

        if loss > 0:
            sev = "high" if loss >= 5 else "medium"
            score -= 22 if sev == "high" else 12
            findings.append(
                DiagnosisItem(
                    severity=sev,
                    category="gateway_ping",
                    title="Packet loss to local router",
                    detail=f"{loss:.1f}% packet loss reached your default gateway.",
                    recommendation=(
                        "Check Wi-Fi interference/signal strength or test with an Ethernet cable to rule out wireless drops."
                    ),
                )
            )

        if max_ms >= 40 or jitter >= 10:
            severe_spike = max_ms >= 80 or jitter >= 20
            sev = "medium" if severe_spike else "low"
            score -= 10 if severe_spike else 5
            avg_txt = f", avg {avg_ms:.1f} ms" if avg_ms is not None else ""
            findings.append(
                DiagnosisItem(
                    severity=sev,
                    category="gateway_ping",
                    title="Unstable local router latency",
                    detail=f"Gateway max RTT {max_ms:.1f} ms, jitter {jitter:.1f} ms{avg_txt}.",
                    recommendation=(
                        "Check for Wi-Fi congestion, power-saving mode on the Wi-Fi adapter, or router CPU load."
                    ),
                )
            )

    # --- Internet Ping (cross-correlated with Gateway Ping) ---
    inet = by_id.get("internet_ping")
    if inet is not None and inet.status not in ("error", "skipped"):
        m = inet.metrics or {}
        loss = _num(m, "loss_pct") or 0.0
        avg_ms = _num(m, "avg_ms")
        jitter = _num(m, "jitter_ms") or 0.0

        if loss > 0:
            score -= 20
            if gw_loss_val is not None and gw_loss_val == 0:
                blame_detail = " Local router showed 0% loss, pointing to an upstream ISP line issue."
                rec = "Share the gateway vs internet packet-loss evidence with your ISP."
            elif gw_loss_val is not None and gw_loss_val > 0:
                blame_detail = f" Local router also dropped {gw_loss_val:.1f}% of packets, indicating a local Wi-Fi/router fault."
                rec = "Fix the local Wi-Fi/router drop first (or re-test over Ethernet) before escalating to your ISP."
            else:
                blame_detail = ""
                rec = "Compare against gateway ping; if gateway loss is 0%, contact your ISP about line quality."
            findings.append(
                DiagnosisItem(
                    severity="high",
                    category="internet_ping",
                    title="Internet packet loss detected",
                    detail=f"{loss:.1f}% packet loss measured to public DNS targets.{blame_detail}",
                    recommendation=rec,
                )
            )

        if avg_ms is not None and avg_ms >= 80:
            score -= 10
            findings.append(
                DiagnosisItem(
                    severity="medium",
                    category="internet_ping",
                    title="High internet latency",
                    detail=f"Average internet RTT is {avg_ms:.1f} ms.",
                    recommendation=(
                        "Check for active downloads, VPN routing, or ISP upstream congestion."
                    ),
                )
            )

        if jitter >= 15:
            score -= 8
            findings.append(
                DiagnosisItem(
                    severity="medium",
                    category="internet_ping",
                    title="High internet jitter",
                    detail=f"Internet latency jitter is {jitter:.1f} ms, which degrades calls and gaming.",
                    recommendation=(
                        "Reduce competing traffic and consider enabling QoS/SQM on your router."
                    ),
                )
            )

    # --- Bufferbloat (bidirectional + culprit segment + SQM calculator) ---
    bloat = by_id.get("bufferbloat")
    if bloat is not None and bloat.status not in ("error", "skipped"):
        m = bloat.metrics or {}
        delta = _num(m, "delta_ms")
        idle_ms = _num(m, "idle_avg_ms")
        loaded_ms = _num(m, "loaded_avg_ms")
        bloat_grade = m.get("bloat_grade")
        worst_dir = str(m.get("worst_direction") or "").lower()
        culprit = str(m.get("culprit_segment") or "").lower()
        grade_txt = f" (grade {bloat_grade})" if bloat_grade else ""
        range_txt = (
            f" ({idle_ms:.1f} ms idle -> {loaded_ms:.1f} ms loaded)"
            if idle_ms is not None and loaded_ms is not None
            else ""
        )
        phase_txt = worst_dir if worst_dir in ("download", "upload") else "download"
        culprit_note = ""
        if culprit == "local_wifi_or_router":
            culprit_note = " Spike also appeared at the local router (likely Wi-Fi/router queue)."
        elif culprit == "isp_wan_modem":
            culprit_note = " Local router stayed low, pointing to the ISP modem/WAN uplink queue."

        sqm_note = ""
        if delta is not None and delta >= 30 and speed_dl_val and speed_ul_val:
            sqm_note = (
                f" Suggested SQM limits (~90%): Download {_format_sqm_rate(speed_dl_val)}, "
                f"Upload {_format_sqm_rate(speed_ul_val)}."
            )

        if delta is not None:
            if delta >= 80:
                score -= 20
                findings.append(
                    DiagnosisItem(
                        severity="high",
                        category="bufferbloat",
                        title=f"Severe bufferbloat under load{grade_txt}",
                        detail=f"Latency jumped +{delta:.1f} ms during {phase_txt}{range_txt}.{culprit_note}",
                        recommendation=(
                            "Enable SQM/CAKE/FQ-CoDel QoS on your router and cap bandwidth slightly below line speed."
                            + sqm_note
                        ),
                    )
                )
            elif delta >= 30:
                score -= 12
                findings.append(
                    DiagnosisItem(
                        severity="medium",
                        category="bufferbloat",
                        title=f"Moderate bufferbloat under load{grade_txt}",
                        detail=f"Latency increased +{delta:.1f} ms during {phase_txt}{range_txt}.{culprit_note}",
                        recommendation=(
                            "Enable router QoS/SQM or limit large background downloads while gaming or on calls."
                            + sqm_note
                        ),
                    )
                )
            elif delta >= 15:
                score -= 5
                findings.append(
                    DiagnosisItem(
                        severity="low",
                        category="bufferbloat",
                        title=f"Mild bufferbloat under load{grade_txt}",
                        detail=f"Latency rose +{delta:.1f} ms under {phase_txt} load{range_txt}.{culprit_note}",
                        recommendation=(
                            "Usually acceptable, though QoS can help keep real-time traffic ultra-responsive."
                        ),
                    )
                )

    # --- Traceroute ---
    trace = by_id.get("traceroute")
    if trace is not None and trace.status not in ("error", "skipped"):
        m = trace.metrics or {}
        router_ms = _num(m, "router_ms")
        max_jump_ms = _num(m, "max_jump_ms")
        max_jump_hop = m.get("max_jump_hop")

        if router_ms is not None and router_ms >= 10:
            score -= 8
            findings.append(
                DiagnosisItem(
                    severity="medium",
                    category="traceroute",
                    title="High latency at home router hop",
                    detail=f"Hop 1 (local router) averaged {router_ms:.1f} ms.",
                    recommendation=(
                        "This indicates a local Wi-Fi or router issue rather than your ISP. Test wired or reboot the router."
                    ),
                )
            )

        if max_jump_ms is not None and max_jump_ms >= 40:
            score -= 8
            hop_txt = f" at hop {max_jump_hop}" if max_jump_hop is not None else ""
            findings.append(
                DiagnosisItem(
                    severity="medium",
                    category="traceroute",
                    title="Large upstream latency jump",
                    detail=f"Latency jumped +{max_jump_ms:.1f} ms{hop_txt} along the route.",
                    recommendation=(
                        "Share this traceroute with your ISP if the jump happens on early ISP hops and persists over time."
                    ),
                )
            )

    # --- Network Environment (IPv6, NAT, Path MTU) ---
    env = by_id.get("net_env")
    if env is not None and env.status not in ("error", "skipped"):
        m = env.metrics or {}
        if m.get("double_nat_detected") is True:
            score -= 8
            findings.append(
                DiagnosisItem(
                    severity="medium",
                    category="net_env",
                    title="Double NAT detected",
                    detail="Two private-subnet routers appear to be performing NAT on your outgoing path.",
                    recommendation=(
                        "Put your inner router or ISP modem/router into Bridge Mode or Access Point mode to avoid NAT issues in gaming and VoIP."
                    ),
                )
            )
        elif m.get("cgnat_detected") is True:
            findings.append(
                DiagnosisItem(
                    severity="info",
                    category="net_env",
                    title="Carrier-Grade NAT (CGNAT) active",
                    detail="Your ISP shares one public IPv4 address across customers (100.64.0.0/10 detected).",
                    recommendation=(
                        "Normal for browsing; inbound port forwarding requires IPv6 or requesting a static/public IPv4 from your ISP."
                    ),
                )
            )
        path_mtu = _num(m, "path_mtu")
        if path_mtu is not None and path_mtu < 1492:
            score -= 8
            findings.append(
                DiagnosisItem(
                    severity="medium",
                    category="net_env",
                    title=f"Reduced Path MTU ({int(path_mtu)} bytes)",
                    detail=f"Non-fragmented packets larger than {int(path_mtu)} bytes were dropped or required fragmentation.",
                    recommendation=(
                        "Check VPN tunnel overhead or enable TCP MSS clamping on your PPPoE/WAN router interface."
                    ),
                )
            )

    # --- DNS Benchmark ---
    dns = by_id.get("dns_bench")
    if dns is not None and dns.status not in ("error", "skipped"):
        m = dns.metrics or {}
        fastest_ms = _num(m, "fastest_ms")
        fastest_label = m.get("fastest_label")
        fastest_ip = m.get("fastest_ip")
        sys_label, sys_ms = _find_system_dns_ms(m)

        if sys_ms is not None and fastest_ms is not None and fastest_ip:
            diff = sys_ms - fastest_ms
            if diff >= 25:
                sev = "medium" if diff >= 60 else "low"
                score -= 8 if sev == "medium" else 4
                target_desc = f"{fastest_label} ({fastest_ip})" if fastest_label else str(fastest_ip)
                findings.append(
                    DiagnosisItem(
                        severity=sev,
                        category="dns_bench",
                        title="System DNS is slower than fastest public DNS",
                        detail=(
                            f"{sys_label or 'System DNS'} averaged {sys_ms:.1f} ms vs "
                            f"{target_desc} at {fastest_ms:.1f} ms (+{diff:.1f} ms slower)."
                        ),
                        recommendation=f"Consider switching DNS to {target_desc} on your adapter or router.",
                    )
                )

        if m.get("nxdomain_hijacked") is True:
            score -= 8
            findings.append(
                DiagnosisItem(
                    severity="medium",
                    category="dns_bench",
                    title="DNS NXDOMAIN hijacking detected",
                    detail="Your resolver returned valid answers for randomly generated non-existent domains.",
                    recommendation=(
                        "Switch to an honest encrypted DNS resolver (DoH/DoT) such as Cloudflare (1.1.1.1) or Quad9 (9.9.9.9)."
                    ),
                )
            )

    # --- Speed Test ---
    if speed_check is not None and speed_check.status not in ("error", "skipped"):
        dl = speed_dl_val
        ul = speed_ul_val
        if dl is not None:
            if dl < 10:
                score -= 18
                ul_txt = f" / {ul:.1f} Mbps up" if ul is not None else ""
                findings.append(
                    DiagnosisItem(
                        severity="high",
                        category="speed_test",
                        title="Very low download throughput",
                        detail=f"Measured {dl:.1f} Mbps down{ul_txt}.",
                        recommendation=(
                            "Pause background downloads, move closer to the router or test via Ethernet, "
                            "and verify your ISP plan speed."
                        ),
                    )
                )
            elif wifi_rx_mbps is not None and wifi_rx_mbps >= 40 and dl < wifi_rx_mbps * 0.25:
                score -= 8
                ratio_pct = (dl / wifi_rx_mbps) * 100
                findings.append(
                    DiagnosisItem(
                        severity="medium",
                        category="speed_test",
                        title="Download speed well below Wi-Fi link rate",
                        detail=(
                            f"Download measured {dl:.1f} Mbps ({ratio_pct:.0f}% of the "
                            f"{wifi_rx_mbps:.0f} Mbps Wi-Fi link rate)."
                        ),
                        recommendation=(
                            "This may reflect your ISP plan limit, upstream congestion, or wireless retransmissions. "
                            "Compare with an Ethernet test if possible."
                        ),
                    )
                )

    # --- Background Traffic ---
    bw = by_id.get("bandwidth")
    if bw is not None and bw.status not in ("error", "skipped"):
        m = bw.metrics or {}
        down_kbps = _num(m, "down_kbps") or 0.0
        up_kbps = _num(m, "up_kbps") or 0.0
        total_kbps = down_kbps + up_kbps
        if total_kbps >= 500:
            score -= 6
            top_procs = m.get("top_processes") or []
            proc_names = [
                str(p.get("name"))
                for p in top_procs[:3]
                if isinstance(p, dict) and p.get("name")
            ]
            proc_txt = f" Active processes: {', '.join(proc_names)}." if proc_names else ""
            findings.append(
                DiagnosisItem(
                    severity="medium",
                    category="bandwidth",
                    title="High background network traffic",
                    detail=(
                        f"Measured {down_kbps:.0f} kbps down and {up_kbps:.0f} kbps up "
                        f"({total_kbps:.0f} kbps total) while idle.{proc_txt}"
                    ),
                    recommendation=(
                        "Close updaters, cloud sync, or streaming apps before re-running diagnostics for accurate results."
                    ),
                )
            )

    # Note any other errored checks without penalizing network score
    already_noted = {f.category for f in findings if "failed" in f.title.lower()}
    for check in checks:
        if check.status == "error" and check.id not in already_noted:
            findings.append(
                DiagnosisItem(
                    severity="info",
                    category=check.id,
                    title=f"{check.name} check could not complete",
                    detail=check.error or check.summary,
                    recommendation="Retry this check when the network interface and internet access are available.",
                )
            )

    score = _clamp(score)
    grade = _grade_from_score(score)
    findings.sort(key=lambda item: _SEVERITY_ORDER.get(item.severity, 99))
    headline = _build_headline(findings)
    return grade, score, headline, findings


def build_report_insights(
    checks: list[CheckResult],
    overall_score: int,
) -> tuple[dict[str, int], list[dict[str, Any]], list[dict[str, Any]]]:
    """Build Orb-style subscores, workload readiness verdicts, and 4-node path topology."""
    by_id = {c.id: c for c in checks}

    gw = by_id.get("gateway_ping")
    inet = by_id.get("internet_ping")
    bloat = by_id.get("bufferbloat")
    wifi = by_id.get("wifi_link")
    scan = by_id.get("channel_scan")
    trace = by_id.get("traceroute")
    env = by_id.get("net_env")
    dns = by_id.get("dns_bench")
    speed = by_id.get("speed_test")

    gw_m = (gw.metrics or {}) if gw and gw.status not in ("error", "skipped") else {}
    inet_m = (inet.metrics or {}) if inet and inet.status not in ("error", "skipped") else {}
    bloat_m = (bloat.metrics or {}) if bloat and bloat.status not in ("error", "skipped") else {}
    wifi_m = (wifi.metrics or {}) if wifi and wifi.status not in ("error", "skipped") else {}
    scan_m = (scan.metrics or {}) if scan and scan.status not in ("error", "skipped") else {}
    trace_m = (trace.metrics or {}) if trace and trace.status not in ("error", "skipped") else {}
    env_m = (env.metrics or {}) if env and env.status not in ("error", "skipped") else {}
    dns_m = (dns.metrics or {}) if dns and dns.status not in ("error", "skipped") else {}
    speed_m = (speed.metrics or {}) if speed and speed.status not in ("error", "skipped") else {}

    inet_avg = _num(inet_m, "avg_ms")
    inet_jit = _num(inet_m, "jitter_ms") or 0.0
    inet_loss = _num(inet_m, "loss_pct") or 0.0
    gw_avg = _num(gw_m, "avg_ms")
    gw_jit = _num(gw_m, "jitter_ms") or 0.0
    gw_loss = _num(gw_m, "loss_pct") or 0.0
    bloat_delta = _num(bloat_m, "delta_ms")
    dl = _num(speed_m, "download_mbps")
    ul = _num(speed_m, "upload_mbps")
    wifi_sig = _num(wifi_m, "signal_pct")
    _, sys_dns_ms = _find_system_dns_ms(dns_m)

    # --- 1. Sub-scores ---
    resp_score = 100.0
    if inet_avg is not None:
        resp_score -= max(0.0, (inet_avg - 20.0) * 0.45)
    if gw_avg is not None:
        resp_score -= max(0.0, (gw_avg - 4.0) * 1.4)
    if bloat_delta is not None:
        resp_score -= max(0.0, (bloat_delta - 10.0) * 0.35)
    if sys_dns_ms is not None:
        resp_score -= max(0.0, (sys_dns_ms - 25.0) * 0.2)

    stab_score = 100.0
    stab_score -= min(55.0, inet_loss * 6.0)
    stab_score -= min(45.0, gw_loss * 6.0)
    stab_score -= min(25.0, max(0.0, inet_jit - 3.0) * 1.2)
    stab_score -= min(20.0, max(0.0, gw_jit - 2.0) * 1.2)
    if wifi_sig is not None and wifi_sig < 65:
        stab_score -= (65.0 - wifi_sig) * 0.5
    if scan_m.get("co_channel_count", 0):
        stab_score -= min(12.0, float(scan_m.get("co_channel_count") or 0) * 2.5)

    spd_score = float(overall_score)
    if dl is not None:
        if dl >= 250:
            dl_part = 100.0
        elif dl >= 100:
            dl_part = 85.0 + (dl - 100.0) / 150.0 * 15.0
        elif dl >= 35:
            dl_part = 65.0 + (dl - 35.0) / 65.0 * 20.0
        elif dl >= 10:
            dl_part = 35.0 + (dl - 10.0) / 25.0 * 30.0
        else:
            dl_part = max(5.0, dl * 3.5)
        if ul is not None:
            ul_part = min(100.0, 45.0 + ul * 1.8) if ul < 30 else 100.0
            spd_score = dl_part * 0.72 + ul_part * 0.28
        else:
            spd_score = dl_part

    subscores = {
        "responsiveness": _clamp(resp_score),
        "stability": _clamp(stab_score),
        "speed": _clamp(spd_score),
    }

    # --- 2. Workload Readiness ---
    def _wl(wid: str, name: str, w_score: float, verdict: str) -> dict[str, Any]:
        s = _clamp(w_score)
        status = "good" if s >= 80 else ("fair" if s >= 60 else "poor")
        return {"id": wid, "name": name, "status": status, "grade": _grade_from_score(s), "score": s, "verdict": verdict}

    # Competitive Gaming
    g_score = 100.0
    g_reasons: list[str] = []
    if inet_loss > 0 or gw_loss > 0:
        g_score -= max(inet_loss, gw_loss) * 8.0
        g_reasons.append("packet loss")
    if inet_avg is not None and inet_avg > 35:
        g_score -= (inet_avg - 35.0) * 0.65
        if inet_avg >= 70:
            g_reasons.append(f"{inet_avg:.0f} ms ping")
    if inet_jit > 8 or gw_jit > 8:
        g_score -= (max(inet_jit, gw_jit) - 8.0) * 1.8
        g_reasons.append("jitter")
    if bloat_delta is not None and bloat_delta > 20:
        g_score -= (bloat_delta - 20.0) * 0.45
        if bloat_delta >= 40:
            g_reasons.append("bufferbloat")
    g_verdict = f"Limited by {', '.join(g_reasons[:2])}" if g_reasons else "Low ping & steady timing"

    # Video Calls & VoIP
    c_score = 100.0
    c_reasons: list[str] = []
    if max(inet_loss, gw_loss) > 0:
        c_score -= max(inet_loss, gw_loss) * 7.0
        c_reasons.append("drops")
    if max(inet_jit, gw_jit) > 12:
        c_score -= (max(inet_jit, gw_jit) - 12.0) * 1.5
        c_reasons.append("jitter")
    if ul is not None and ul < 5:
        c_score -= (5.0 - ul) * 10.0
        c_reasons.append("low upload")
    if bloat_delta is not None and bloat_delta > 35:
        c_score -= (bloat_delta - 35.0) * 0.4
        c_reasons.append("loaded lag")
    c_verdict = f"Watch for {', '.join(c_reasons[:2])}" if c_reasons else "Clear audio & smooth video"

    # 4K Streaming
    s_score = 100.0
    s_reasons: list[str] = []
    if dl is not None:
        if dl < 25:
            s_score -= (25.0 - dl) * 2.5
            s_reasons.append(f"{dl:.0f} Mbps down")
        elif dl < 45:
            s_score -= 10.0
            s_reasons.append("tight for multiple 4K streams")
    if inet_loss >= 3:
        s_score -= 25.0
        s_reasons.append("packet loss")
    s_verdict = s_reasons[0].capitalize() if s_reasons else "Plenty of sustained bandwidth"

    # Cloud & Dev Workflows
    w_score = 100.0
    w_reasons: list[str] = []
    if dl is not None and dl < 20:
        w_score -= 25.0
        w_reasons.append("slow downloads")
    if ul is not None and ul < 10:
        w_score -= 20.0
        w_reasons.append("slow uploads")
    if sys_dns_ms is not None and sys_dns_ms > 60:
        w_score -= 12.0
        w_reasons.append("slow DNS")
    if env_m.get("double_nat_detected"):
        w_score -= 10.0
        w_reasons.append("double NAT")
    if dns_m.get("nxdomain_hijacked"):
        w_score -= 15.0
        w_reasons.append("DNS hijack")
    w_verdict = f"Check {', '.join(w_reasons[:2])}" if w_reasons else "Snappy browsing, git & VPN"

    workloads = [
        _wl("gaming", "Gaming", g_score, g_verdict),
        _wl("calls", "Video Calls", c_score, c_verdict),
        _wl("streaming", "4K Video", s_score, s_verdict),
        _wl("work", "Cloud & Dev", w_score, w_verdict),
    ]

    # --- 3. 4-Node Path Topology ---
    # Client / Wi-Fi
    if wifi is not None and wifi.status not in ("error", "skipped") and wifi_m.get("band"):
        c_st = "ok"
        if (wifi_sig is not None and wifi_sig < 40) or wifi.status == "fail":
            c_st = "fail"
        elif (wifi_sig is not None and wifi_sig < 60) or wifi.status == "warn" or scan_m.get("co_channel_count", 0) >= 2:
            c_st = "warn"
        c_sub = f"{wifi_m.get('band')} · ch {wifi_m.get('channel') or '—'}"
        c_metric = f"{int(wifi_sig)}% ({wifi_m.get('est_rssi_dbm')} dBm)" if wifi_sig is not None and wifi_m.get("est_rssi_dbm") is not None else (wifi_m.get("wifi_gen") or "Wi-Fi")
    else:
        c_st = "ok"
        c_sub = "Ethernet / Local"
        c_metric = "Wired / Direct"

    # Home Router
    if gw is not None and gw.status not in ("error", "skipped"):
        r_st = "fail" if gw_loss >= 5 else ("warn" if gw_loss > 0 or gw_jit >= 10 or (gw_avg or 0) >= 15 else "ok")
        r_sub = str(gw_m.get("target") or "Gateway")
        r_metric = f"{gw_avg:.1f} ms · {gw_loss:g}% loss" if gw_avg is not None else "unreachable"
    else:
        r_st = "neutral"
        r_sub = "Gateway"
        r_metric = "not tested"

    # ISP / NAT Edge
    isp_ms = _num(trace_m, "isp_entry_ms")
    max_jump = _num(trace_m, "max_jump_ms")
    if env is not None and env.status not in ("error", "skipped"):
        i_st = "warn" if (env_m.get("double_nat_detected") or env_m.get("mtu_reduced") or (max_jump or 0) >= 40) else "ok"
        i_sub = str(env_m.get("nat_type") or "ISP Edge")
        i_metric = f"MTU {env_m['path_mtu']}" if env_m.get("path_mtu") else (f"hop {isp_ms:.0f} ms" if isp_ms is not None else i_sub)
    elif trace is not None and trace.status not in ("error", "skipped"):
        i_st = "warn" if (max_jump or 0) >= 40 else "ok"
        i_sub = "ISP Hop"
        i_metric = f"{isp_ms:.1f} ms" if isp_ms is not None else "traced"
    else:
        i_st = "neutral"
        i_sub = "ISP / WAN"
        i_metric = "not tested"

    # Internet & DNS
    if inet is not None and inet.status not in ("error", "skipped"):
        n_st = "fail" if inet_loss >= 10 else ("warn" if inet_loss > 0 or (inet_avg or 0) >= 80 or dns_m.get("nxdomain_hijacked") else "ok")
        n_sub = f"1.1.1.1{' · IPv6' if env_m.get('ipv6_available') else ''}"
        dns_txt = f" · DNS {sys_dns_ms:.0f} ms" if sys_dns_ms is not None else ""
        n_metric = (f"{inet_avg:.1f} ms{dns_txt}" if inet_avg is not None else "unreachable")
    else:
        n_st = "neutral"
        n_sub = "Internet & DNS"
        n_metric = "not tested"

    topology = [
        {"id": "client", "label": "This PC", "subtitle": c_sub, "metric": c_metric, "status": c_st},
        {"id": "router", "label": "Home Router", "subtitle": r_sub, "metric": r_metric, "status": r_st},
        {"id": "isp", "label": "ISP / NAT Edge", "subtitle": i_sub, "metric": i_metric, "status": i_st},
        {"id": "internet", "label": "Internet & DNS", "subtitle": n_sub, "metric": n_metric, "status": n_st},
    ]

    return subscores, workloads, topology
