"""Report exporters (JSON, Markdown, standalone HTML) for NetPulse."""

from __future__ import annotations

import html
import json

from .models import DiagnosticReport


def _md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _grade_color(grade: str) -> str:
    g = grade.upper()
    if g in ("A", "B"):
        return "#22c55e"
    if g == "C":
        return "#f59e0b"
    return "#ef4444"


def _status_color(status: str) -> str:
    s = status.lower()
    if s == "ok":
        return "#22c55e"
    if s == "warn":
        return "#f59e0b"
    if s in ("fail", "error"):
        return "#ef4444"
    return "#94a3b8"


def _severity_color(severity: str) -> str:
    s = severity.lower()
    if s == "high":
        return "#ef4444"
    if s == "medium":
        return "#f59e0b"
    if s == "low":
        return "#38bdf8"
    return "#94a3b8"


def export_json(report: DiagnosticReport) -> str:
    """Serialize report to pretty UTF-8 JSON."""
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)


def export_markdown(report: DiagnosticReport) -> str:
    """Render report as GitHub-flavored Markdown."""
    lines: list[str] = [
        "# NetPulse Diagnostic Report",
        "",
        f"- **Timestamp:** `{report.timestamp}`",
        f"- **Host:** `{report.hostname}`",
        f"- **OS:** {report.os_info}",
        f"- **Grade:** **{report.grade}** ({report.score}/100)",
        f"- **Summary:** {report.headline}",
        "",
        "## Checks",
        "",
        "| Check | ID | Status | Duration | Summary |",
        "| --- | --- | --- | ---: | --- |",
    ]

    for check in report.checks:
        lines.append(
            f"| {_md_cell(check.name)} "
            f"| `{_md_cell(check.id)}` "
            f"| `{check.status.upper()}` "
            f"| {check.duration_ms} ms "
            f"| {_md_cell(check.summary)} |"
        )

    lines.extend(["", "## Findings & Recommendations", ""])

    if not report.findings:
        lines.append("No bottlenecks or warnings were detected.")
    else:
        for idx, item in enumerate(report.findings, start=1):
            sev = item.severity.upper()
            lines.append(f"### {idx}. [{sev}] {item.title}")
            lines.append("")
            lines.append(f"- **Category:** `{item.category}`")
            lines.append(f"- **Detail:** {item.detail}")
            lines.append(f"- **Recommendation:** {item.recommendation}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def export_html(report: DiagnosticReport) -> str:
    """Render report as a standalone dark-mode printable HTML document."""
    esc = html.escape
    grade_col = _grade_color(report.grade)

    check_rows: list[str] = []
    for check in report.checks:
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
    if not report.findings:
        finding_cards.append("<p class='muted'>No bottlenecks or warnings were detected.</p>")
    else:
        for item in report.findings:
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
  <title>NetPulse Report — {esc(report.hostname)}</title>
  <style>
    :root {{
      --bg: #0b1120;
      --card: #111827;
      --border: #1f2937;
      --text: #e5e7eb;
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
    .wrap {{
      max-width: 980px;
      margin: 0 auto;
    }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .muted {{ color: var(--muted); font-size: 0.85rem; }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 1rem;
      margin-bottom: 1.5rem;
      flex-wrap: wrap;
    }}
    header h1 {{
      margin: 0;
      font-size: 1.6rem;
      letter-spacing: -0.02em;
    }}
    .brand-dot {{ color: var(--accent); }}
    .hero {{
      display: flex;
      align-items: center;
      gap: 1.5rem;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 1.25rem 1.5rem;
      margin-bottom: 1.5rem;
      flex-wrap: wrap;
    }}
    .grade {{
      width: 78px;
      height: 78px;
      border-radius: 16px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 2.5rem;
      font-weight: 800;
      border: 2px solid {grade_col};
      color: {grade_col};
      background: rgba(255, 255, 255, 0.02);
      flex-shrink: 0;
    }}
    .hero-body {{ flex: 1; min-width: 240px; }}
    .score {{ font-size: 1.1rem; font-weight: 700; margin-bottom: 0.25rem; }}
    .headline {{ margin: 0 0 0.4rem 0; font-size: 1.05rem; }}
    .meta {{ display: flex; gap: 1rem; flex-wrap: wrap; }}
    section {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 1.25rem 1.5rem;
      margin-bottom: 1.25rem;
    }}
    section h2 {{
      margin: 0 0 1rem 0;
      font-size: 1.1rem;
      color: var(--text);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
    }}
    th, td {{
      text-align: left;
      padding: 0.65rem 0.6rem;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
      font-size: 0.92rem;
    }}
    th {{
      color: var(--muted);
      font-weight: 600;
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    td.num {{ text-align: right; white-space: nowrap; }}
    tr:last-child td {{ border-bottom: none; }}
    .pill {{
      display: inline-block;
      padding: 0.15rem 0.5rem;
      border-radius: 999px;
      border: 1px solid currentColor;
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      white-space: nowrap;
    }}
    .details {{
      margin: 0.4rem 0 0 1rem;
      padding: 0;
      color: var(--muted);
      font-size: 0.82rem;
    }}
    .err-note {{
      color: #fca5a5;
      font-size: 0.82rem;
      margin-top: 0.25rem;
    }}
    .finding {{
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 0.9rem 1rem;
      margin-bottom: 0.75rem;
      background: rgba(255, 255, 255, 0.015);
    }}
    .finding:last-child {{ margin-bottom: 0; }}
    .finding-head {{
      display: flex;
      align-items: center;
      gap: 0.6rem;
      flex-wrap: wrap;
      margin-bottom: 0.4rem;
    }}
    .finding-head h3 {{
      margin: 0;
      font-size: 0.98rem;
      flex: 1;
    }}
    .detail, .rec {{
      margin: 0.25rem 0;
      font-size: 0.9rem;
    }}
    .rec {{ color: #cbd5e1; }}
    @media print {{
      body {{ background: #ffffff; color: #0f172a; padding: 0; }}
      .hero, section, .finding {{
        background: #ffffff;
        border-color: #cbd5e1;
        break-inside: avoid;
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
      <div class="muted mono">{esc(report.timestamp)}</div>
    </header>

    <div class="hero">
      <div class="grade">{esc(report.grade)}</div>
      <div class="hero-body">
        <div class="score mono">Score: {report.score} / 100</div>
        <p class="headline">{esc(report.headline)}</p>
        <div class="meta muted">
          <span>Host: <strong class="mono">{esc(report.hostname)}</strong></span>
          <span>OS: {esc(report.os_info)}</span>
        </div>
      </div>
    </div>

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
