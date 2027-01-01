"""Privacy redaction and ISP support ticket formatting for NetPulse reports."""

from __future__ import annotations

import copy
import re

from .models import CheckResult, DiagnosisItem, DiagnosticReport

_MAC_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_PUBLIC_KEEP = {"1.1.1.1", "8.8.8.8", "9.9.9.9", "94.140.14.14", "1.0.0.1", "8.8.4.4", "0.0.0.0"}


def _mask_ip(ip: str | None, is_local: bool = False) -> str | None:
    if not ip:
        return ip
    if ip in _PUBLIC_KEEP:
        return ip
    if ":" in ip:
        return "xxxx:xxxx::xxxx"
    return "192.168.x.x" if is_local else "xxx.xxx.xxx.xxx"


def _scrub_text(text: str, replacements: list[tuple[str, str]]) -> str:
    out = text
    for old, new in replacements:
        if old and len(old) >= 2:
            out = out.replace(old, new)
    out = _MAC_RE.sub("xx:xx:xx:xx:xx:xx", out)
    return out


def redact_report(report: DiagnosticReport) -> DiagnosticReport:
    """Return a copy of `report` with personal identifiers (SSID, BSSID, hostname, IPs) masked."""
    cloned = copy.deepcopy(report)
    replacements: list[tuple[str, str]] = []

    if cloned.hostname:
        replacements.append((cloned.hostname, "REDACTED-PC"))
        cloned.hostname = "REDACTED-PC"

    neighbor_map: dict[str, str] = {}
    neighbor_idx = 0

    for check in cloned.checks:
        m = check.metrics or {}
        if check.id == "wifi_link":
            ssid = m.get("ssid")
            if isinstance(ssid, str) and ssid.strip():
                replacements.append((ssid, "REDACTED-WIFI"))
                m["ssid"] = "REDACTED-WIFI"
            if m.get("bssid"):
                replacements.append((str(m["bssid"]), "xx:xx:xx:xx:xx:xx"))
                m["bssid"] = "xx:xx:xx:xx:xx:xx"
        elif check.id == "channel_scan":
            if m.get("current_ssid"):
                old = str(m["current_ssid"])
                replacements.append((old, "REDACTED-WIFI"))
                m["current_ssid"] = "REDACTED-WIFI"
            for net in m.get("networks") or []:
                if not isinstance(net, dict):
                    continue
                if net.get("bssid"):
                    net["bssid"] = "xx:xx:xx:xx:xx:xx"
                nssid = str(net.get("ssid") or "").strip()
                if nssid and nssid != "REDACTED-WIFI":
                    if any(old == nssid for old, _ in replacements):
                        net["ssid"] = "REDACTED-WIFI"
                    else:
                        if nssid not in neighbor_map:
                            neighbor_idx += 1
                            neighbor_map[nssid] = f"Neighbor-{neighbor_idx}"
                        net["ssid"] = neighbor_map[nssid]
        elif check.id == "gateway_ping":
            tgt = m.get("target")
            if isinstance(tgt, str) and tgt:
                masked = _mask_ip(tgt, is_local=True) or "192.168.x.x"
                replacements.append((tgt, masked))
                m["target"] = masked
        elif check.id == "net_env":
            if m.get("local_ip"):
                old = str(m["local_ip"])
                masked = _mask_ip(old, is_local=True) or "192.168.x.x"
                replacements.append((old, masked))
                m["local_ip"] = masked
            if m.get("public_ip"):
                old = str(m["public_ip"])
                masked = _mask_ip(old, is_local=False) or "xxx.xxx.xxx.xxx"
                replacements.append((old, masked))
                m["public_ip"] = masked
            if isinstance(m.get("early_hops"), list):
                m["early_hops"] = [_mask_ip(str(ip), is_local=str(ip).startswith(("10.", "192.168.", "172."))) for ip in m["early_hops"]]
        elif check.id == "speed_test":
            if m.get("client_ip"):
                old = str(m["client_ip"])
                masked = _mask_ip(old, is_local=False) or "xxx.xxx.xxx.xxx"
                replacements.append((old, masked))
                m["client_ip"] = masked
        elif check.id == "bufferbloat":
            if m.get("gateway"):
                old = str(m["gateway"])
                masked = _mask_ip(old, is_local=True) or "192.168.x.x"
                replacements.append((old, masked))
                m["gateway"] = masked
        elif check.id == "traceroute":
            for hop in m.get("hops") or []:
                if isinstance(hop, dict) and hop.get("ip"):
                    ip_str = str(hop["ip"])
                    if ip_str not in _PUBLIC_KEEP:
                        hop["ip"] = _mask_ip(ip_str, is_local=hop.get("scope") == "private")
        elif check.id == "dns_bench":
            sys_ip = m.get("system_dns")
            if isinstance(sys_ip, str) and sys_ip and sys_ip not in _PUBLIC_KEEP:
                masked = _mask_ip(sys_ip, is_local=True) or "192.168.x.x"
                replacements.append((sys_ip, masked))
                m["system_dns"] = masked
                for row in m.get("results") or []:
                    if isinstance(row, dict) and row.get("ip") == sys_ip:
                        row["ip"] = masked

    # Sort replacements longest-first to avoid partial substring collisions.
    replacements.sort(key=lambda pair: len(pair[0]), reverse=True)

    cloned.headline = _scrub_text(cloned.headline, replacements)
    cloned.checks = [
        CheckResult(
            id=c.id,
            name=c.name,
            status=c.status,
            summary=_scrub_text(c.summary, replacements),
            metrics=c.metrics,
            duration_ms=c.duration_ms,
            details=[_scrub_text(d, replacements) for d in c.details],
            error=_scrub_text(c.error, replacements) if c.error else None,
        )
        for c in cloned.checks
    ]
    cloned.findings = [
        DiagnosisItem(
            severity=f.severity,
            category=f.category,
            title=_scrub_text(f.title, replacements),
            detail=_scrub_text(f.detail, replacements),
            recommendation=_scrub_text(f.recommendation, replacements),
        )
        for f in cloned.findings
    ]
    for node in cloned.topology:
        for k in ("subtitle", "metric"):
            if isinstance(node.get(k), str):
                node[k] = _scrub_text(node[k], replacements)

    return cloned


def format_isp_ticket(report: DiagnosticReport, *, redact: bool = True) -> str:
    """Render a concise, evidence-backed ISP support ticket summary."""
    src = redact_report(report) if redact else report
    by_id = {c.id: c for c in src.checks}

    lines = [
        "=== ISP Network Quality Evidence Report (Generated by NetPulse) ===",
        f"Timestamp : {src.timestamp}",
        f"Score     : Grade {src.grade} ({src.score}/100)",
    ]
    if src.subscores:
        lines.append(
            "Subscores : "
            f"Responsiveness {src.subscores.get('responsiveness', '-')}/100 | "
            f"Stability {src.subscores.get('stability', '-')}/100 | "
            f"Speed {src.subscores.get('speed', '-')}/100"
        )
    lines.append(f"Summary   : {src.headline}")
    lines.append("")

    for cid in ("gateway_ping", "internet_ping", "bufferbloat", "speed_test", "net_env", "dns_bench", "traceroute"):
        chk = by_id.get(cid)
        if chk is None or chk.status == "skipped":
            continue
        lines.append(f"- {chk.name} [{chk.status.upper()}]: {chk.summary}")

    if src.findings:
        lines.append("")
        lines.append("Detected Issues:")
        for item in src.findings:
            if item.severity == "info":
                continue
            lines.append(f"  * [{item.severity.upper()}] {item.title}: {item.detail}")

    lines.append("")
    lines.append("Note: Personal identifiers redacted." if redact else "Note: Unredacted local report.")
    return "\n".join(lines) + "\n"
