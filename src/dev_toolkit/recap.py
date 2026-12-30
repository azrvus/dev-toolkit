"""One aggregate report shared by plain, animated and offline HTML renderers."""

import os
import sys
from html import escape

from .analytics import contributions, git_activity, github_activity, usage

MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


def collect(args):
    sections = {}
    errors = []
    months = []
    try:
        sections["Git · HEAD"], months = git_activity(args.repo, args.year)
    except (ValueError, OverflowError, OSError) as exc:
        errors.append(f"Git unavailable — {exc}")
    if args.github:
        try:
            sections[f"GitHub · {args.github}"] = github_activity(
                args.github, args.year
            )
        except (ValueError, OverflowError) as exc:
            errors.append(f"GitHub unavailable — {exc}")
    if args.account:
        try:
            sections[f"Account · {args.account}"] = contributions(
                args.account, args.year
            )
        except ValueError as exc:
            errors.append(f"Contributions unavailable — {exc}")
    if args.usage:
        try:
            sections["AI · user export"] = usage(args.usage, args.year)
        except (OSError, UnicodeError, RecursionError):
            errors.append("Usage unavailable — cannot read UTF-8 JSON")
        except ValueError as exc:
            errors.append(f"Usage unavailable — {exc}")
    return sections, months, errors


def pulse(months):
    peak = max(months, default=0) or 1
    return "".join("·▁▂▃▄▅▆▇█"[(n * 8 + peak - 1) // peak] for n in months)


def render(title, sections, months, animate):
    if animate:
        try:
            from time import sleep

            from rich.live import Live
            from rich.panel import Panel
            from rich.text import Text
        except ImportError:
            animate = False
    if not animate:
        print(title)
        for name, metrics in sections.items():
            print(name)
            for label, value in metrics.items():
                print(f"  {label}: {value:,}")
        if months:
            print("Monthly commits (Jan–Dec):", *months)
        return
    with Live(auto_refresh=False) as live:
        for step in range(19):
            body = Text()
            if months:
                body.append(
                    "JAN  " + pulse(months)[:step] + "  DEC   •   commits\n",
                    style="bold bright_cyan",
                )
            for name, metrics in sections.items():
                body.append("\n" + name + "\n", style="bold bright_magenta")
                for index, (label, value) in enumerate(metrics.items()):
                    if step < min(index + 1, 18):
                        continue
                    body.append(f"  {value:>15,}  ", style="bold bright_cyan")
                    body.append(label + "\n")
            live.update(
                Panel(body, title=title, border_style="cyan", expand=False),
                refresh=True,
            )
            sleep(0.04)


STYLE = """
:root{color-scheme:dark;background:#081220;color:#eef7ff;font:16px system-ui}
body{max-width:880px;margin:6vh auto;padding:0 5%}
h1{font-size:clamp(2rem,6vw,4rem);letter-spacing:-.05em}
h2{color:#c0acff;font:600 1rem monospace;margin-top:2rem}
dl,figure{display:grid;gap:.6rem;margin:0;grid-template-columns:repeat(auto-fit,minmax(min(180px,100%),1fr))}
dl div{background:#112137;padding:1rem;border-radius:12px;overflow-wrap:anywhere}
dd{margin:.3rem 0;color:#6df1da;font:bold 1.7rem monospace}
figure{grid-template-columns:repeat(12,1fr);align-items:end;text-align:center;font:clamp(8px,2vw,14px) monospace;gap:2px}
i{display:block;background:linear-gradient(#76ffe0,#8775ff);transform-origin:bottom;margin:.4rem 10%;border-radius:4px}
p{color:#ffc997}
@media(prefers-reduced-motion:no-preference){i{animation:grow .85s ease-out}dl{animation:appear .7s}}
@keyframes grow{from{transform:scaleY(0)}}@keyframes appear{from{opacity:0;transform:translateY(12px)}}
"""


def html_report(title, sections, months, errors):
    parts = [
        f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{STYLE}</style><body><h1>{title}</h1>'
    ]
    parts.extend(f"<p>{escape(error)}</p>" for error in errors)
    if months:
        parts.append("<h2>Commits by month</h2><figure>")
        for name, n in zip(MONTHS, months):
            height = round(120 * n / (max(months) or 1))
            parts.append(f'<div>{n}<i style="height:{height}px"></i>{name}</div>')
        parts.append("</figure>")
    for name, metrics in sections.items():
        parts.append(f"<h2>{escape(name)}</h2><dl>")
        for key, value in metrics.items():
            parts.append(f"<div><dt>{escape(key)}</dt><dd>{value:,}</dd></div>")
        parts.append("</dl>")
    return "".join(parts) + "</body></html>"


def run(args):
    sections, months, errors = collect(args)
    title = f"DEV TOOLKIT  /  {args.year}  ·  UTC"
    render(
        title,
        sections,
        months,
        sys.stdout.isatty()
        and not (
            args.no_motion
            or args.no_art
            or "NO_COLOR" in os.environ
            or os.getenv("TERM") == "dumb"
        ),
    )
    for error in errors:
        print(error, file=sys.stderr)
    if args.html and sections:
        try:
            with args.html.open("x", encoding="utf8") as out:
                out.write(html_report(title, sections, months, errors))
        except OSError as exc:
            print(f"Cannot create report: {exc}", file=sys.stderr)
            return 1
    return int(bool(errors))
