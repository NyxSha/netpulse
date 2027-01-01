"""Command-line interface for NetPulse."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .exporters import export_html, export_json, export_markdown
from .models import CHECK_META_BY_ID, CHECK_REGISTRY_META, DiagnosticReport
from .runner import run_diagnostics

_SHORTCUT_CHECKS: dict[str, list[str]] = {
    "wifi": ["wifi_link"],
    "scan": ["channel_scan"],
    "ping": ["gateway_ping", "internet_ping"],
    "dns": ["dns_bench"],
    "speed": ["speed_test"],
    "bloat": ["bufferbloat"],
    "trace": ["traceroute"],
    "bandwidth": ["bandwidth"],
}

_STATUS_TAGS: dict[str, tuple[str, str]] = {
    "ok": ("[OK]", "32"),
    "warn": ("[WARN]", "33"),
    "fail": ("[FAIL]", "31"),
    "error": ("[ERR]", "31"),
    "skipped": ("[SKIP]", "90"),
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
        "--no-color",
        action="store_true",
        help="Disable ANSI color codes in terminal output.",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netpulse",
        description="Zero-dependency Windows Wi-Fi and network bottleneck diagnostics.",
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
    _add_report_args(p_run)

    p_ui = sub.add_parser("ui", help="Launch the local NetPulse web dashboard.")
    p_ui.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    p_ui.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765).")
    p_ui.add_argument("--no-open", action="store_true", help="Do not automatically open a browser tab.")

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


def _print_summary(report: DiagnosticReport, use_color: bool) -> None:
    grade_code = "32" if report.grade in ("A", "B") else ("33" if report.grade == "C" else "31")
    banner = f"=== NetPulse Report | Grade: {report.grade} ({report.score}/100) ==="
    print()
    print(_colorize(banner, f"1;{grade_code}", use_color))
    print(f"Host: {report.hostname} | Time: {report.timestamp}")
    print(f"Summary: {report.headline}")
    print()

    print("Checks:")
    for check in report.checks:
        tag_text, tag_code = _STATUS_TAGS.get(check.status, (f"[{check.status.upper()}]", "90"))
        tag = _colorize(f"{tag_text:<6}", tag_code, use_color)
        print(f"  {tag} {check.name:<22} ({check.duration_ms:>5} ms)  {check.summary}")
    print()

    if report.findings:
        print("Findings & Recommendations:")
        for item in report.findings:
            sev_code = _SEVERITY_COLORS.get(item.severity, "90")
            sev_tag = _colorize(f"[{item.severity.upper()}]", sev_code, use_color)
            print(f"  {sev_tag} {item.title}")
            print(f"         Detail: {item.detail}")
            print(f"         Fix:    {item.recommendation}")
    else:
        print("Findings: None — connection looks healthy.")
    print()


def _handle_exports(report: DiagnosticReport, args: argparse.Namespace) -> list[str]:
    saved: list[str] = []
    if args.json is not None:
        payload = export_json(report)
        if args.json == "":
            print(payload)
        else:
            p = _write_text(args.json, payload)
            saved.append(f"JSON report saved to {p}")

    if args.md is not None:
        target = args.md if args.md != "" else "netpulse-report.md"
        p = _write_text(target, export_markdown(report))
        saved.append(f"Markdown report saved to {p}")

    if args.html is not None:
        target = args.html if args.html != "" else "netpulse-report.html"
        p = _write_text(target, export_html(report))
        saved.append(f"HTML report saved to {p}")

    return saved


def _cmd_list() -> int:
    print("Available NetPulse checks:")
    for meta in CHECK_REGISTRY_META:
        print(f"  {meta['id']:<15} {meta['name']:<23} {meta['description']}")
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    from .ui.server import serve_ui

    serve_ui(host=args.host, port=args.port, open_browser=not args.no_open)
    return 0


def _cmd_run(args: argparse.Namespace, check_ids: list[str] | None) -> int:
    json_to_stdout = args.json == ""
    use_color = _supports_color(args.no_color) and not json_to_stdout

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
            stream = sys.stderr if json_to_stdout else sys.stdout
            idx = payload.get("index", 0)
            total = payload.get("total", 0)
            name = payload.get("name", payload.get("id", ""))
            print(f"[{idx}/{total}] Running {name}...", file=stream, flush=True)

    report = run_diagnostics(check_ids=check_ids, quick=args.quick, on_event=on_event)

    if not json_to_stdout:
        _print_summary(report, use_color=use_color)

    saved = _handle_exports(report, args)
    out_stream = sys.stderr if json_to_stdout else sys.stdout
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

    if args.command == "run":
        if args.checks:
            parsed_ids = [c.strip() for c in args.checks.split(",") if c.strip()]
            return _cmd_run(args, parsed_ids)
        return _cmd_run(args, None)

    if args.command in _SHORTCUT_CHECKS:
        return _cmd_run(args, _SHORTCUT_CHECKS[args.command])

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
