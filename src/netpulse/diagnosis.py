"""Rule-based diagnostic interpreter and scoring engine for NetPulse."""

from __future__ import annotations

from typing import Any

from .models import CheckResult, DiagnosisItem

_SEVERITY_ORDER = {
    "high": 0,
    "medium": 1,
    "low": 2,
    "info": 3,
}


def _num(metrics: dict[str, Any], key: str) -> float | None:
    """Return a metric value as float, or None if missing/non-numeric."""
    val = metrics.get(key)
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


def _is_legacy_radio(radio_type: str) -> bool:
    rt = radio_type.strip().lower()
    if not rt:
        return False
    modern_tokens = ("802.11n", "802.11ac", "802.11ax", "802.11be", "wi-fi 4", "wi-fi 5", "wi-fi 6", "wi-fi 7")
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


def diagnose(checks: list[CheckResult]) -> tuple[str, int, str, list[DiagnosisItem]]:
    """Interpret check results into (grade, score, headline, sorted_findings)."""
    score = 100
    findings: list[DiagnosisItem] = []
    by_id: dict[str, CheckResult] = {c.id: c for c in checks}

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
                                "Connect to a 5 GHz network if available, move closer to the router, "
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
    gw = by_id.get("gateway_ping")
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

    # --- Internet Ping ---
    inet = by_id.get("internet_ping")
    if inet is not None and inet.status not in ("error", "skipped"):
        m = inet.metrics or {}
        loss = _num(m, "loss_pct") or 0.0
        avg_ms = _num(m, "avg_ms")
        jitter = _num(m, "jitter_ms") or 0.0

        if loss > 0:
            score -= 20
            findings.append(
                DiagnosisItem(
                    severity="high",
                    category="internet_ping",
                    title="Internet packet loss detected",
                    detail=f"{loss:.1f}% packet loss measured to public DNS targets.",
                    recommendation=(
                        "Compare against gateway ping; if gateway loss is 0%, contact your ISP about line quality."
                    ),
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

    # --- Bufferbloat ---
    bloat = by_id.get("bufferbloat")
    if bloat is not None and bloat.status not in ("error", "skipped"):
        m = bloat.metrics or {}
        delta = _num(m, "delta_ms")
        idle_ms = _num(m, "idle_avg_ms")
        loaded_ms = _num(m, "loaded_avg_ms")
        bloat_grade = m.get("bloat_grade")
        grade_txt = f" (grade {bloat_grade})" if bloat_grade else ""
        range_txt = (
            f" ({idle_ms:.1f} ms idle -> {loaded_ms:.1f} ms loaded)"
            if idle_ms is not None and loaded_ms is not None
            else ""
        )

        if delta is not None:
            if delta >= 80:
                score -= 20
                findings.append(
                    DiagnosisItem(
                        severity="high",
                        category="bufferbloat",
                        title=f"Severe bufferbloat under load{grade_txt}",
                        detail=f"Latency jumped +{delta:.1f} ms during download{range_txt}.",
                        recommendation=(
                            "Enable SQM/CAKE/FQ-CoDel QoS on your router and cap bandwidth slightly below line speed."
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
                        detail=f"Latency increased +{delta:.1f} ms during download{range_txt}.",
                        recommendation=(
                            "Enable router QoS/SQM or limit large background downloads while gaming or on calls."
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
                        detail=f"Latency rose +{delta:.1f} ms under download load{range_txt}.",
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

    # --- Speed Test ---
    speed = by_id.get("speed_test")
    if speed is not None and speed.status not in ("error", "skipped"):
        m = speed.metrics or {}
        dl = _num(m, "download_mbps")
        ul = _num(m, "upload_mbps")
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

    score = max(0, min(100, int(round(score))))
    grade = _grade_from_score(score)
    findings.sort(key=lambda item: _SEVERITY_ORDER.get(item.severity, 99))
    headline = _build_headline(findings)
    return grade, score, headline, findings
