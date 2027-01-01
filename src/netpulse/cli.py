"""Command-line interface and modern boxed TUI output for NetPulse v0.2.0."""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path
from typing import Any

from . import __version__
from .exporters import export_html, export_isp_ticket, export_json, export_markdown
from .history import HistoryDB, compare_report_dicts
from .models import CHECK_META_BY_ID, CHECK_REGISTRY_META, RUN_PROFILES, DiagnosticReport
from .privacy import redact_report
from .runner import run_diagnostics
from .watch import render_sparkline, run_cli_watch

_SHORTCUT_CHECKS: dict[str, list[str]] = {
    "wifi": ["wifi_link"],
    "scan": ["channel_scan"],
    "ping": ["gateway_ping", "internet_ping"],
    "dns": ["dns_bench"],
    "speed": ["speed_test"],
    "bloat": ["bufferbloat"],
    "trace": ["traceroute"],
    "env": ["net_env"],
    "bandwidth": ["bandwidth"],
}

_STATUS_COLOR: dict[str, str] = {
    "ok": "32",
    "warn": "33",
    "fail": "31",
    "error": "31",
    "skipped": "90",
}

_SEVERITY_COLORS: dict[str, str] = {
    "high": "31",
    "medium": "33",
    "low": "36",
    "info": "90",
}


def _supports_color(no_color: bool) -> bool:
    if no_color or os.environ.get("NO_COLOR"):
        return False
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


def _supports_unicode(ascii_only: bool) -> bool:
    if ascii_only:
        return False
    enc = (getattr(sys.stdout, "encoding", None) or "").lower()
    return "utf" in enc


def _colorize(text: str, code: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"\033[{code}m{text}\033[0m"


def _add_report_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Run faster probes with fewer samples and smaller transfers.",
    )
    parser.add_argument(
        "--parallel",
        dest="parallel",
        action="store_true",
        default=True,
        help="Run non-competing checks in parallel stages (default).",
    )
    parser.add_argument(
        "--sequential",
        dest="parallel",
        action="store_false",
        help="Run checks strictly sequentially.",
    )
    parser.add_argument(
        "--json",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Export report as JSON (prints to stdout if PATH is omitted).",
    )
    parser.add_argument(
        "--md",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Export report as Markdown (defaults to netpulse-report.md).",
    )
    parser.add_argument(
        "--html",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Export report as HTML (defaults to netpulse-report.html).",
    )
    parser.add_argument(
        "--isp-ticket",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Export plain-text ISP evidence summary (redacted by default unless unredacted requested).",
    )
    parser.add_argument(
        "--redact",
        action="store_true",
        help="Mask SSID, BSSID, hostname, and private/public IPs in output and exports.",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not persist this run to ~/.netpulse/history.db.",
    )
    parser.add_argument(
        "--compare",
        nargs="?",
        const="pinned",
        default=None,
        metavar="RUN_ID",
        help="Compare against pinned baseline run (or a specific RUN_ID).",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color codes in terminal output.",
    )
    parser.add_argument(
        "--ascii",
        action="store_true",
        help="Use ASCII box borders and sparklines instead of Unicode.",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netpulse",
        description="Zero-dependency Wi-Fi and home network bottleneck diagnostics.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"netpulse {__version__}",
    )
    sub = parser.add_subparsers(dest="command")

    p_run = sub.add_parser("run", help="Run all or selected diagnostic checks.")
    p_run.add_argument(
        "--checks",
        default=None,
        help="Comma-separated list of check IDs (e.g. wifi_link,gateway_ping,dns_bench).",
    )
    p_run.add_argument(
        "--profile",
        choices=list(RUN_PROFILES.keys()),
        default="full",
        help="Run a curated diagnostic profile.",
    )
    _add_report_args(p_run)

    p_ui = sub.add_parser("ui", help="Launch the local NetPulse web dashboard.")
    p_ui.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    p_ui.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765).")
    p_ui.add_argument("--no-open", action="store_true", help="Do not automatically open a browser tab.")

    p_watch = sub.add_parser("watch", help="Run live continuous latency & outage monitor.")
    p_watch.add_argument("--target", default="1.1.1.1", help="Public ping target (default: 1.1.1.1).")
    p_watch.add_argument("--interval", type=float, default=1.0, help="Probe interval in seconds (default: 1.0).")
    p_watch.add_argument("--duration", type=float, default=None, help="Stop after N seconds (optional).")
    p_watch.add_argument("--no-color", action="store_true", help="Disable ANSI color codes.")
    p_watch.add_argument("--ascii", action="store_true", help="Use ASCII sparklines.")

    p_hist = sub.add_parser("history", help="View, pin, compare, or clear saved runs.")
    p_hist.add_argument("--limit", type=int, default=20, help="Max runs to display.")
    p_hist.add_argument("--pin", metavar="RUN_ID", default=None, help="Toggle baseline pin on a run.")
    p_hist.add_argument("--compare", metavar="RUN_ID", default=None, help="Compare RUN_ID against pinned baseline.")
    p_hist.add_argument("--clear", action="store_true", help="Delete all saved diagnostic runs.")
    p_hist.add_argument("--no-color", action="store_true", help="Disable ANSI color codes.")

    sub.add_parser("list", help="List all available diagnostic checks.")

    for shortcut, cids in _SHORTCUT_CHECKS.items():
        desc = f"Shortcut to run: {', '.join(cids)}."
        p_sc = sub.add_parser(shortcut, help=desc)
        _add_report_args(p_sc)

    return parser


def _write_text(path_str: str, content: str) -> Path:
    path = Path(path_str)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _print_box_lines(text: str, width: int, b_v: str) -> None:
    import textwrap

    wrapped = textwrap.wrap(text, width=width) or [""]
    for line in wrapped:
        print(f"{b_v} {line:<{width}} {b_v}")


def _print_summary(
    report: DiagnosticReport,
    *,
    use_color: bool,
    ascii_only: bool = False,
    redact: bool = False,
    compare_diff: dict[str, Any] | None = None,
) -> None:
    src = redact_report(report) if redact else report
    uni = _supports_unicode(ascii_only)
    tl, tr, bl, br, h, v = ("┌", "┐", "└", "┘", "─", "│") if not uni else ("╭", "╮", "╰", "╯", "─", "│")
    if ascii_only:
        tl, tr, bl, br, h, v = "+", "+", "+", "+", "-", "|"
    width = 78
    grade_code = "32" if src.grade in ("A", "B") else ("33" if src.grade == "C" else "31")
    top_border = _colorize(f"{tl}{h * (width + 2)}{tr}", f"1;{grade_code}", use_color)
    bot_border = _colorize(f"{bl}{h * (width + 2)}{br}", f"1;{grade_code}", use_color)

    print()
    print(top_border)
    title_line = f"NetPulse v{__version__}   Grade {src.grade} ({src.score}/100)   Profile: {src.profile}"
    _print_box_lines(title_line, width, v)
    _print_box_lines(f"Host: {src.hostname}  |  {src.timestamp}", width, v)
    if src.subscores:
        sub_line = (
            f"Responsiveness: {src.subscores.get('responsiveness', '-'):>3}/100   "
            f"Stability: {src.subscores.get('stability', '-'):>3}/100   "
            f"Throughput: {src.subscores.get('speed', '-'):>3}/100"
        )
        _print_box_lines(sub_line, width, v)
    _print_box_lines(src.headline, width, v)
    print(bot_border)

    if src.topology:
        arrow = " -> " if ascii_only else " ──▶ "
        chain = arrow.join(f"{n.get('label', '')} ({n.get('metric', '-')})" for n in src.topology)
        print(f"  Path: {chain}")
        print()

    print("  Checks:")
    for check in src.checks:
        st_code = _STATUS_COLOR.get(check.status, "90")
        sym = {"ok": "OK", "warn": "WARN", "fail": "FAIL", "error": "ERR", "skipped": "SKIP"}.get(check.status, check.status.upper())
        if uni:
            sym = {"ok": "✓", "warn": "!", "fail": "✗", "error": "✗", "skipped": "·"}.get(check.status, sym)
        tag = _colorize(f"{sym:<4}" if not uni else f" {sym} ", st_code, use_color)
        extra = ""
        if check.id in ("gateway_ping", "internet_ping") and check.metrics.get("samples_ms"):
            sp = render_sparkline(check.metrics["samples_ms"][-12:], width=12, ascii_only=ascii_only)
            if sp:
                extra = f"  {sp}"
        print(f"  {tag} {check.name:<21} {check.duration_ms:>5} ms  {check.summary}{extra}")
    print()

    if src.workloads:
        wl_parts = []
        for wl in src.workloads:
            code = "32" if wl.get("status") == "good" else ("33" if wl.get("status") == "fair" else "31")
            wl_parts.append(f"{wl.get('name')}: {_colorize(str(wl.get('grade', '-')), code, use_color)}")
        print("  Good for: " + "  |  ".join(wl_parts))
        print()

    if compare_diff:
        sd = compare_diff.get("score_delta", 0)
        sign = "+" if sd > 0 else ""
        print(
            f"  Baseline Delta: {compare_diff.get('grade_before')} ({compare_diff.get('score_before')}) "
            f"-> {compare_diff.get('grade_after')} ({compare_diff.get('score_after')}) [{sign}{sd}]"
        )
        for m in compare_diff.get("metrics") or []:
            if m.get("delta") is None:
                continue
            ds = f"{m['delta']:+g} {m['unit']}"
            print(f"    - {m['label']:<20} {m['before']} -> {m['after']} ({ds})")
        print()

    if src.findings:
        print("  Findings & Action Plan:")
        for item in src.findings:
            sev_code = _SEVERITY_COLORS.get(item.severity, "90")
            sev_tag = _colorize(f"[{item.severity.upper()}]", sev_code, use_color)
            print(f"    {sev_tag} {item.title}")
            print(f"           Detail: {item.detail}")
            print(f"           Fix:    {item.recommendation}")
    else:
        print("  Findings: None — connection looks healthy.")
    print()


def _handle_exports(report: DiagnosticReport, args: argparse.Namespace) -> list[str]:
    saved: list[str] = []
    redact = bool(getattr(args, "redact", False))
    if args.json is not None:
        payload = export_json(report, redact=redact)
        if args.json == "":
            print(payload)
        else:
            p = _write_text(args.json, payload)
            saved.append(f"JSON report saved to {p}")

    if args.md is not None:
        target = args.md if args.md != "" else "netpulse-report.md"
        p = _write_text(target, export_markdown(report, redact=redact))
        saved.append(f"Markdown report saved to {p}")

    if args.html is not None:
        target = args.html if args.html != "" else "netpulse-report.html"
        p = _write_text(target, export_html(report, redact=redact))
        saved.append(f"HTML report saved to {p}")

    if args.isp_ticket is not None:
        # ISP tickets default to redacted unless the user explicitly inspects unredacted reports.
        ticket = export_isp_ticket(report, redact=True)
        if args.isp_ticket == "":
            print(ticket)
        else:
            p = _write_text(args.isp_ticket, ticket)
            saved.append(f"ISP ticket saved to {p}")

    return saved


def _cmd_list() -> int:
    print(f"Available NetPulse checks (v{__version__}):")
    for meta in CHECK_REGISTRY_META:
        print(f"  {meta['id']:<15} {meta['name']:<23} {meta['description']}")
    print("\nProfiles:")
    for pid, prof in RUN_PROFILES.items():
        c_desc = "all checks" if prof["checks"] is None else ", ".join(prof["checks"])
        print(f"  {pid:<10} {prof['name']:<20} ({c_desc})")
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    from .ui.server import serve_ui

    serve_ui(host=args.host, port=args.port, open_browser=not args.no_open)
    return 0


def _cmd_history(args: argparse.Namespace) -> int:
    db = HistoryDB()
    try:
        if args.clear:
            n = db.clear()
            print(f"Cleared {n} saved run(s).")
            return 0
        if args.pin:
            if not db.pin_run(args.pin):
                print(f"Error: run_id '{args.pin}' not found.", file=sys.stderr)
                return 1
            pinned = db.get_pinned_run_id()
            print(f"Pinned baseline: {pinned or 'none (unpinned)'}")
            return 0
        if args.compare:
            base_id = db.get_pinned_run_id()
            if not base_id:
                print("Error: no baseline run pinned. Use `netpulse history --pin <RUN_ID>` first.", file=sys.stderr)
                return 1
            cur = db.get_report_dict(args.compare)
            base = db.get_report_dict(base_id)
            if cur is None or base is None:
                print("Error: run not found for comparison.", file=sys.stderr)
                return 1
            diff = compare_report_dicts(cur, base)
            print(f"Comparison: {diff['grade_before']} ({diff['score_before']}) -> {diff['grade_after']} ({diff['score_after']}) [{diff['score_delta']:+d}]")
            for m in diff["metrics"]:
                ds = f"{m['delta']:+g} {m['unit']}" if m["delta"] is not None else "n/a"
                print(f"  {m['label']:<20} {m['before']} -> {m['after']} ({ds})")
            return 0

        runs = db.list_runs(limit=args.limit)
        if not runs:
            print("No saved runs in ~/.netpulse/history.db yet.")
            return 0
        print(f"{'RUN ID':<10} {'TIME':<21} {'PROFILE':<8} {'GRADE':<8} {'DOWN':<9} {'PING':<9} {'BLOAT':<6} PIN")
        for r in runs:
            rid = r["run_id"][:8]
            dl = f"{r['download_mbps']:.1f}" if r["download_mbps"] is not None else "-"
            pg = f"{r['internet_ping_ms']:.1f}ms" if r["internet_ping_ms"] is not None else "-"
            pin = "*" if r["pinned"] else ""
            print(
                f"{rid:<10} {r['timestamp'][:19]:<21} {r['profile']:<8} "
                f"{r['grade']} ({r['score']:>3})  {dl:<9} {pg:<9} {str(r['bloat_grade'] or '-'):<6} {pin}"
            )
        return 0
    finally:
        db.close()


def _cmd_run(args: argparse.Namespace, check_ids: list[str] | None, profile: str = "full") -> int:
    raw_stdout_export = args.json == "" or args.isp_ticket == ""
    use_color = _supports_color(args.no_color) and not raw_stdout_export

    if check_ids is not None:
        unknown = [cid for cid in check_ids if cid not in CHECK_META_BY_ID]
        if unknown:
            print(
                f"Error: unknown check ID(s): {', '.join(unknown)}. "
                "Run `netpulse list` to see available checks.",
                file=sys.stderr,
            )
            return 2

    def on_event(event: str, payload: dict) -> None:
        if event == "check_start":
            stream = sys.stderr if raw_stdout_export else sys.stdout
            idx = payload.get("index", 0)
            total = payload.get("total", 0)
            name = payload.get("name", payload.get("id", ""))
            print(f"[{idx}/{total}] Running {name}...", file=stream, flush=True)

    report = run_diagnostics(
        check_ids=check_ids,
        quick=args.quick,
        on_event=on_event,
        profile=profile,
        parallel=bool(getattr(args, "parallel", True)),
    )

    compare_diff: dict[str, Any] | None = None
    if not getattr(args, "no_save", False) or getattr(args, "compare", None):
        db = HistoryDB()
        try:
            run_id = str(uuid.uuid4())
            if not getattr(args, "no_save", False):
                db.save_report(run_id, report)
            cmp_target = getattr(args, "compare", None)
            if cmp_target:
                base_id = db.get_pinned_run_id() if cmp_target == "pinned" else cmp_target
                if base_id and base_id != run_id:
                    base_dict = db.get_report_dict(base_id)
                    if base_dict is not None:
                        compare_diff = compare_report_dicts(report.to_dict(), base_dict)
        finally:
            db.close()

    if not raw_stdout_export:
        _print_summary(
            report,
            use_color=use_color,
            ascii_only=bool(getattr(args, "ascii", False)),
            redact=bool(getattr(args, "redact", False)),
            compare_diff=compare_diff,
        )

    saved = _handle_exports(report, args)
    out_stream = sys.stderr if raw_stdout_export else sys.stdout
    for line in saved:
        print(line, file=out_stream)

    return 0


def main(argv: list[str] | None = None) -> int:
    """Entrypoint for the `netpulse` CLI."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "list":
        return _cmd_list()

    if args.command == "ui":
        return _cmd_ui(args)

    if args.command == "watch":
        return run_cli_watch(
            target=args.target,
            interval=args.interval,
            duration=args.duration,
            use_color=_supports_color(args.no_color),
            ascii_only=args.ascii,
        )

    if args.command == "history":
        return _cmd_history(args)

    if args.command == "run":
        profile = args.profile
        if args.checks:
            parsed_ids = [c.strip() for c in args.checks.split(",") if c.strip()]
            return _cmd_run(args, parsed_ids, profile=profile)
        prof_meta = RUN_PROFILES.get(profile, RUN_PROFILES["full"])
        if prof_meta["quick"] and not args.quick:
            args.quick = True
        return _cmd_run(args, prof_meta["checks"], profile=profile)

    if args.command in _SHORTCUT_CHECKS:
        return _cmd_run(args, _SHORTCUT_CHECKS[args.command], profile=args.command)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
