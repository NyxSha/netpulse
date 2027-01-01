"""Report exporters (JSON, Markdown, standalone HTML, ISP Ticket) for NetPulse."""

from __future__ import annotations

import html
import json

from .models import DiagnosticReport
from .privacy import format_isp_ticket, redact_report


def _md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _grade_color(grade: str) -> str:
    g = grade.upper()
    if g in ("A", "A+", "B"):
        return "#10b981"
    if g == "C":
        return "#f59e0b"
    return "#f43f5e"


def _status_color(status: str) -> str:
    s = status.lower()
    if s in ("ok", "good"):
        return "#10b981"
    if s in ("warn", "fair"):
        return "#f59e0b"
    if s in ("fail", "error", "poor"):
        return "#f43f5e"
    return "#94a3b8"


def _severity_color(severity: str) -> str:
    s = severity.lower()
    if s == "high":
        return "#f43f5e"
    if s == "medium":
        return "#f59e0b"
    if s == "low":
        return "#38bdf8"
    return "#94a3b8"


def export_json(report: DiagnosticReport, *, redact: bool = False) -> str:
    """Serialize report to pretty UTF-8 JSON (optionally redacted)."""
    src = redact_report(report) if redact else report
    return json.dumps(src.to_dict(), indent=2, ensure_ascii=False)


def export_isp_ticket(report: DiagnosticReport, *, redact: bool = True) -> str:
    """Render an ISP-ready plain-text evidence summary (redacted by default)."""
    return format_isp_ticket(report, redact=redact)


def export_markdown(report: DiagnosticReport, *, redact: bool = False) -> str:
    """Render report as GitHub-flavored Markdown (optionally redacted)."""
    src = redact_report(report) if redact else report
    lines: list[str] = [
        "# NetPulse Diagnostic Report",
        "",
        f"- **Timestamp:** `{src.timestamp}`",
        f"- **Host:** `{src.hostname}`",
        f"- **OS:** {src.os_info}",
        f"- **Grade:** **{src.grade}** ({src.score}/100)",
        f"- **Summary:** {src.headline}",
    ]
    if src.subscores:
        lines.append(
            "- **Sub-Scores:** "
            f"Responsiveness `{src.subscores.get('responsiveness', '-')}/100` · "
            f"Stability `{src.subscores.get('stability', '-')}/100` · "
            f"Speed `{src.subscores.get('speed', '-')}/100`"
        )
    lines.append("")

    if src.topology:
        path_str = " → ".join(
            f"**{n.get('label', n.get('id'))}** (`{n.get('metric', '-')}`)" for n in src.topology
        )
        lines.extend(["## End-to-End Path", "", path_str, ""])

    if src.workloads:
        lines.extend(
            [
                "## Workload Readiness",
                "",
                "| Workload | Grade | Status | Verdict |",
                "| --- | --- | --- | --- |",
            ]
        )
        for wl in src.workloads:
            lines.append(
                f"| {_md_cell(str(wl.get('name', '')))} "
                f"| **{wl.get('grade', '-')}** "
                f"| `{str(wl.get('status', '')).upper()}` "
                f"| {_md_cell(str(wl.get('verdict', '')))} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Checks",
            "",
            "| Check | ID | Status | Duration | Summary |",
            "| --- | --- | --- | ---: | --- |",
        ]
    )

    for check in src.checks:
        lines.append(
            f"| {_md_cell(check.name)} "
            f"| `{_md_cell(check.id)}` "
            f"| `{check.status.upper()}` "
            f"| {check.duration_ms} ms "
            f"| {_md_cell(check.summary)} |"
        )

    lines.extend(["", "## Findings & Recommendations", ""])

    if not src.findings:
        lines.append("No bottlenecks or warnings were detected.")
    else:
        for idx, item in enumerate(src.findings, start=1):
            sev = item.severity.upper()
            lines.append(f"### {idx}. [{sev}] {item.title}")
            lines.append("")
            lines.append(f"- **Category:** `{item.category}`")
            lines.append(f"- **Detail:** {item.detail}")
            lines.append(f"- **Recommendation:** {item.recommendation}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def export_html(report: DiagnosticReport, *, redact: bool = False) -> str:
    """Render report as a standalone dark-mode printable HTML document."""
    src = redact_report(report) if redact else report
    esc = html.escape
    grade_col = _grade_color(src.grade)

    subscore_html = ""
    if src.subscores:
        items = [
            ("Responsiveness", src.subscores.get("responsiveness")),
            ("Stability", src.subscores.get("stability")),
            ("Speed", src.subscores.get("speed")),
        ]
        cards = "".join(
            f"<div class='sub-tile'><span class='muted'>{esc(label)}</span><strong class='mono'>{esc(str(val if val is not None else '-'))}/100</strong></div>"
            for label, val in items
        )
        subscore_html = f"<div class='sub-grid'>{cards}</div>"

    topo_html = ""
    if src.topology:
        nodes_html = []
        for idx, node in enumerate(src.topology):
            sc = _status_color(str(node.get("status", "neutral")))
            if idx > 0:
                nodes_html.append("<span class='topo-arrow'>→</span>")
            nodes_html.append(
                f"<div class='topo-node' style='border-top:2px solid {sc}'>"
                f"<div class='topo-lbl'>{esc(str(node.get('label', '')))}</div>"
                f"<div class='muted mono'>{esc(str(node.get('subtitle', '')))}</div>"
                f"<div class='topo-met mono'>{esc(str(node.get('metric', '')))}</div>"
                "</div>"
            )
        topo_html = f"<section><h2>End-to-End Network Path</h2><div class='topo-row'>{''.join(nodes_html)}</div></section>"

    wl_html = ""
    if src.workloads:
        wcards = "".join(
            f"<div class='wl-card'><div class='wl-top'><strong>{esc(str(w.get('name', '')))}</strong>"
            f"<span class='pill' style='color:{_status_color(str(w.get('status', '')))};border-color:{_status_color(str(w.get('status', '')))}'>{esc(str(w.get('grade', '-')))}</span></div>"
            f"<div class='muted'>{esc(str(w.get('verdict', '')))}</div></div>"
            for w in src.workloads
        )
        wl_html = f"<section><h2>Workload Readiness</h2><div class='wl-grid'>{wcards}</div></section>"

    check_rows: list[str] = []
    for check in src.checks:
        sc = _status_color(check.status)
        details_html = ""
        if check.details:
            detail_items = "".join(f"<li>{esc(d)}</li>" for d in check.details)
            details_html = f'<ul class="details">{detail_items}</ul>'
        error_html = f'<div class="err-note">{esc(check.error)}</div>' if check.error else ""
        check_rows.append(
            "<tr>"
            f"<td><strong>{esc(check.name)}</strong><div class='muted mono'>{esc(check.id)}</div></td>"
            f"<td><span class='pill' style='color:{sc};border-color:{sc}'>{esc(check.status.upper())}</span></td>"
            f"<td class='mono num'>{check.duration_ms} ms</td>"
            f"<td>{esc(check.summary)}{error_html}{details_html}</td>"
            "</tr>"
        )

    finding_cards: list[str] = []
    if not src.findings:
        finding_cards.append("<p class='muted'>No bottlenecks or warnings were detected.</p>")
    else:
        for item in src.findings:
            fc = _severity_color(item.severity)
            finding_cards.append(
                "<article class='finding'>"
                "<div class='finding-head'>"
                f"<span class='pill' style='color:{fc};border-color:{fc}'>{esc(item.severity.upper())}</span>"
                f"<h3>{esc(item.title)}</h3>"
                f"<span class='muted mono cat'>{esc(item.category)}</span>"
                "</div>"
                f"<p class='detail'>{esc(item.detail)}</p>"
                f"<p class='rec'><strong>Recommendation:</strong> {esc(item.recommendation)}</p>"
                "</article>"
            )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>NetPulse Report — {esc(src.hostname)}</title>
  <style>
    :root {{
      --bg: #080d16;
      --card: #0f1726;
      --surface: #141f33;
      --border: #1e2d45;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 2rem 1rem;
      background: var(--bg);
      color: var(--text);
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      line-height: 1.5;
    }}
    .wrap {{ max-width: 1020px; margin: 0 auto; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }}
    .muted {{ color: var(--muted); font-size: 0.85rem; }}
    header {{
      display: flex; justify-content: space-between; align-items: center; gap: 1rem;
      margin-bottom: 1.25rem; flex-wrap: wrap;
    }}
    header h1 {{ margin: 0; font-size: 1.55rem; letter-spacing: -0.02em; }}
    .brand-dot {{ color: var(--accent); }}
    .hero {{
      display: flex; align-items: center; gap: 1.5rem;
      background: var(--card); border: 1px solid var(--border); border-radius: 14px;
      padding: 1.25rem 1.5rem; margin-bottom: 1.25rem; flex-wrap: wrap;
    }}
    .grade {{
      width: 78px; height: 78px; border-radius: 16px;
      display: flex; align-items: center; justify-content: center;
      font-size: 2.5rem; font-weight: 800; border: 2px solid {grade_col};
      color: {grade_col}; background: rgba(255,255,255,0.02); flex-shrink: 0;
    }}
    .hero-body {{ flex: 1; min-width: 240px; }}
    .score {{ font-size: 1.1rem; font-weight: 700; margin-bottom: 0.25rem; }}
    .headline {{ margin: 0 0 0.4rem 0; font-size: 1.05rem; }}
    .meta {{ display: flex; gap: 1rem; flex-wrap: wrap; }}
    .sub-grid {{ display: flex; gap: 0.75rem; flex-wrap: wrap; margin-top: 0.85rem; }}
    .sub-tile {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 8px;
      padding: 0.45rem 0.75rem; display: flex; gap: 0.5rem; align-items: baseline; font-size: 0.85rem;
    }}
    section {{
      background: var(--card); border: 1px solid var(--border); border-radius: 14px;
      padding: 1.25rem 1.5rem; margin-bottom: 1.15rem;
    }}
    section h2 {{ margin: 0 0 0.9rem 0; font-size: 1.05rem; }}
    .topo-row {{ display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }}
    .topo-node {{
      flex: 1; min-width: 150px; background: var(--surface); border: 1px solid var(--border);
      border-radius: 10px; padding: 0.7rem 0.85rem;
    }}
    .topo-lbl {{ font-weight: 700; font-size: 0.9rem; }}
    .topo-met {{ margin-top: 0.25rem; font-size: 0.85rem; color: var(--accent); }}
    .topo-arrow {{ color: var(--muted); font-weight: 700; }}
    .wl-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 0.75rem; }}
    .wl-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 0.75rem 0.9rem; }}
    .wl-top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.3rem; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ text-align: left; padding: 0.65rem 0.6rem; border-bottom: 1px solid var(--border); vertical-align: top; font-size: 0.9rem; }}
    th {{ color: var(--muted); font-weight: 600; font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; }}
    td.num {{ text-align: right; white-space: nowrap; }}
    tr:last-child td {{ border-bottom: none; }}
    .pill {{
      display: inline-block; padding: 0.12rem 0.5rem; border-radius: 999px;
      border: 1px solid currentColor; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.04em; white-space: nowrap;
    }}
    .details {{ margin: 0.35rem 0 0 1rem; padding: 0; color: var(--muted); font-size: 0.82rem; }}
    .err-note {{ color: #fda4af; font-size: 0.82rem; margin-top: 0.25rem; }}
    .finding {{
      border: 1px solid var(--border); border-radius: 10px; padding: 0.85rem 1rem;
      margin-bottom: 0.75rem; background: rgba(255,255,255,0.015);
    }}
    .finding:last-child {{ margin-bottom: 0; }}
    .finding-head {{ display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; margin-bottom: 0.35rem; }}
    .finding-head h3 {{ margin: 0; font-size: 0.96rem; flex: 1; }}
    .detail, .rec {{ margin: 0.22rem 0; font-size: 0.88rem; }}
    .rec {{ color: #cbd5e1; }}
    @media print {{
      body {{ background: #ffffff; color: #0f172a; padding: 0; }}
      .hero, section, .finding, .topo-node, .wl-card, .sub-tile {{
        background: #ffffff; border-color: #cbd5e1; break-inside: avoid;
      }}
      .muted, .details, .rec {{ color: #475569; }}
      th, td {{ border-color: #e2e8f0; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1><span class="brand-dot">&#9679;</span> NetPulse Diagnostic Report</h1>
      <div class="muted mono">{esc(src.timestamp)}</div>
    </header>

    <div class="hero">
      <div class="grade">{esc(src.grade)}</div>
      <div class="hero-body">
        <div class="score mono">Score: {src.score} / 100</div>
        <p class="headline">{esc(src.headline)}</p>
        <div class="meta muted">
          <span>Host: <strong class="mono">{esc(src.hostname)}</strong></span>
          <span>OS: {esc(src.os_info)}</span>
        </div>
        {subscore_html}
      </div>
    </div>

    {topo_html}
    {wl_html}

    <section>
      <h2>Findings &amp; Recommendations</h2>
      {"".join(finding_cards)}
    </section>

    <section>
      <h2>Diagnostic Checks</h2>
      <table>
        <thead>
          <tr>
            <th>Check</th>
            <th>Status</th>
            <th style="text-align:right">Duration</th>
            <th>Summary</th>
          </tr>
        </thead>
        <tbody>
          {"".join(check_rows)}
        </tbody>
      </table>
    </section>
  </div>
</body>
</html>
"""
