"""Pulse — an optional keyboard-first workspace."""

import platform
import shutil
from datetime import UTC, datetime
from itertools import islice
from math import cos, sin
from pathlib import Path
from typing import ClassVar

from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Input, Static, TabbedContent, TabPane

from ._version import __version__
from .analytics import git_activity
from .jsonl import validate_jsonl
from .lagoon import Lagoon
from .path_utils import find_files, get_tree
from .recap import MONTHS

INK = "#10111b"
PALETTE = ("#68eedc", "#65baff", "#ad93ff", "#ff90cb")


def mix(a, b, t):
    t = min(1, max(0, t))
    return "#" + "".join(
        f"{round(int(a[i : i + 2], 16) * (1 - t) + int(b[i : i + 2], 16) * t):02x}"
        for i in (1, 3, 5)
    )


def ribbon(width, frame):
    """Paint two independent samples per cell, with a moving light along the fold."""
    phase = frame * 0.09

    def sample(x, y):
        u = x / width
        center = 4.5 + 2.75 * sin(8 * u - phase) + 1.2 * cos(12 * u + phase)
        distance = abs(y - center)
        glow = 0.5 + 0.5 * cos(6 * u + phase)
        hue = mix(
            mix(PALETTE[0], PALETTE[1], 2 * u),
            mix(PALETTE[2], PALETTE[3], glow),
            u + 0.25 * sin(phase),
        )
        light = 0.18 + 0.82 * max(0, 1 - distance / 3.6) ** 2
        return mix(INK, hue, min(1, u * 6) * light)

    art = Text(no_wrap=True, overflow="crop")
    for row in range(5):
        if row:
            art.append("\n")
        for x in range(width):
            art.append("▀", style=f"{sample(x, row * 2)} on {sample(x, row * 2 + 1)}")
    return art


class Overview:
    def __init__(self, year, metrics, months):
        self.year, self.metrics, self.months = year, metrics, months
        self.wide = overview(year, metrics, months)

    def __rich_console__(self, console, options):
        if options.max_width >= 72:
            yield self.wide
            return
        for (name, value), color in zip(self.metrics.items(), PALETTE):
            yield Text(f"{name}   {value:,}", style=color)
        yield Text(f"Monthly commits · {self.year} UTC · HEAD", style="bold")
        for name, count in zip(MONTHS, self.months):
            yield Text(f"{name}   {count:,}", style="#adb3cd")


def overview(year, metrics, months):
    layout = Table.grid(expand=True)
    layout.add_column()
    cards = Table.grid(expand=True, padding=(0, 1))
    for _ in metrics:
        cards.add_column(ratio=1)
    cells = []
    for (label, value), color in zip(metrics.items(), PALETTE):
        content = Text(f"{value:,}\n", style=f"bold {color}")
        content.append(label, style="#c3c6dc")
        cells.append(
            Panel(content, border_style=mix(INK, color, 0.5), style="on #1a1c2b")
        )
    layout.add_row(cards)
    cards.add_row(*cells)
    layout.add_row(
        Text(
            f"\n  Monthly commits    ·    {year} UTC    ·    HEAD",
            style="bold #e5e6fa",
        )
    )
    strip = Table.grid(expand=True, padding=(0, 1))
    for _ in months:
        strip.add_column(justify="center", ratio=1)
    peak = max(months) or 1
    strip.add_row(*(Text(m, style="#aeb3cc") for m in MONTHS))
    strip.add_row(
        *(
            Text(
                "   ", style="on " + mix("#26293c", PALETTE[i // 3], (n / peak) ** 0.5)
            )
            for i, n in enumerate(months)
        )
    )
    strip.add_row(
        *(
            Text(str(n), style=PALETTE[i // 3] if n else "#8589a3")
            for i, n in enumerate(months)
        )
    )
    layout.add_row(strip)
    return layout


def inspect_files(path, pattern):
    if not pattern:
        return get_tree(path, max_depth=1)
    files = list(islice(find_files(path, [pattern]), 101))
    return (
        "\n".join(map(str, files[:100])) + ("\n… first 100" if len(files) > 100 else "")
        if files
        else "No matches"
    )


def validate(path, fields):
    if not path.is_file():
        return "Choose a readable file"
    keys = [key.strip() for key in fields.split(",") if key.strip()]
    issues = list(islice(validate_jsonl(path, keys), 51))
    if not issues:
        return "✓ Valid JSONL"
    lines = [f"{i.line or 'file'}  ·  {i.message}" for i in issues[:50]]
    if len(issues) > 50:
        lines.append("… first 50 errors")
    return "\n".join(lines)


class WorkspaceScreen(Screen):
    def on_resize(self):
        if self.query("#identity"):
            self.app.paint_header()


class Workspace(App):
    BINDINGS: ClassVar = [
        ("f1", "panel('home')", "Home"),
        ("f2", "panel('files')", "Files"),
        ("f3", "panel('dataset')", "JSONL"),
        ("f4", "panel('system')", "Health"),
        ("ctrl+r", "refresh_data", "Refresh"),
        ("ctrl+q", "quit", "Quit"),
    ]
    CSS = """
    Screen { background: #10111b; color: #f1f1ff; }
    #brand { height: 5; layout: horizontal; }
    #identity { width: 30; height: 5; padding: 1 0 0 3; }
    #ribbon { width: 1fr; height: 5; }
    Screen.compact #brand, Screen.compact #identity { height: 1; padding: 0 1; }
    Screen.compact #ribbon { display: none; }
    TabPane { padding: 1 2 0 2; height: 1fr; }
    TabbedContent, ContentSwitcher { height: 1fr; }
    Tab { background: #191b29; color: #b6bcd6; }
    Tab.-active { background: #302b50; color: #e5dfff; text-style: bold; }
    Tabs Underline { color: #b397ff; background: #25283d; }
    Input { border: round #393c58; background: #191c2b; padding: 0 1; }
    Input:focus { border: round #80dfff; background: #20233a; }
    .label { color: #b7bde0; text-style: bold; margin-bottom: 1; }
    Lagoon { height: auto; min-height: 100%; }
    VerticalScroll { background: #10111b; padding: 0; scrollbar-size: 1 1; }
    #result, #matches { color: #92e8dc; }
    Footer { background: #1b1d2d; }
    """

    def __init__(self, no_motion=False):
        super().__init__()
        self.still = no_motion
        self.frame = 0
        self.requests = {}

    def get_default_screen(self):
        return WorkspaceScreen()

    def compose(self) -> ComposeResult:
        with Horizontal(id="brand"):
            yield Static(id="identity")
            yield Static(id="ribbon")
        with TabbedContent():
            with TabPane("Overview", id="home"):
                yield Static(
                    "  " + (Path.cwd().name or "/") + "    ·    Local workspace",
                    classes="label",
                    markup=False,
                )
                with VerticalScroll():
                    yield Lagoon(id="summary", markup=False)
            with TabPane("Files", id="files"):
                yield Static(
                    "Directory and optional glob  ·  Enter to preview or search",
                    classes="label",
                )
                yield Input(".", id="root", placeholder="Directory")
                yield Input(id="glob", placeholder="Blank for tree or e.g. *.py")
                with VerticalScroll():
                    yield Lagoon(id="matches", markup=False)
            with TabPane("JSONL", id="dataset"):
                yield Static(
                    "Local dataset  ·  Enter to check structure and fields",
                    classes="label",
                )
                yield Input(id="path", placeholder="Path to .jsonl")
                yield Input(
                    id="keys", placeholder="Required keys, e.g. prompt, expected"
                )
                with VerticalScroll():
                    yield Lagoon(id="result", markup=False)
            with TabPane("Diagnostics", id="system"):
                yield Static("Runtime and local tools", classes="label")
                with VerticalScroll():
                    yield Lagoon(id="health", markup=False)
        yield Footer()

    def on_mount(self):
        self.tick_brand()
        if self.still:
            self.animation_level = "none"
        else:
            self.set_interval(0.16, self.tick_brand)
        self.action_refresh_data()

    def tick_brand(self):
        if self.frame % 2 == 0:
            self.paint_header()
        for scene in self.query(Lagoon):
            if scene.region.area and scene.size.height <= scene.parent.size.height:
                scene.refresh()
        self.frame += 1

    def paint_header(self):
        compact = self.size.height < 22 or self.size.width < 46
        self.screen.set_class(compact, "compact")
        title = Text("◆  ", style="#9b89ff")
        title.append("Dev Toolkit", style="bold #ffffff")
        if not compact:
            title.append("\n\n   Pulse", style="bold #83e9e4")
            title.append("   /   Workspace", style="#adb3cd")
            self.query_one("#ribbon", Static).update(
                ribbon(self.size.width - 30, self.frame)
            )
        self.query_one("#identity", Static).update(title)

    def action_panel(self, panel):
        self.query_one(TabbedContent).active = panel
        self.call_after_refresh(
            self.query_one(
                f"#{panel} Input"
                if panel in ("files", "dataset")
                else f"#{panel} VerticalScroll"
            ).focus
        )

    def action_refresh_data(self):
        self.query_one("#health", Static).update(
            f"Toolkit   {__version__}\nPython    {platform.python_version()}\nOS        {platform.system()} {platform.machine()}\n"
            + "\n".join(
                f"{name:<10}{shutil.which(name) or 'not found'}"
                for name in ("git", "gh")
            )
            + f"\nDisk      {shutil.disk_usage('.').free / 2**30:.1f} GiB free"
        )
        self.query_one("#summary", Static).update("Reading local Git history…")
        self.calculate("summary", Path.cwd(), "")

    def on_input_submitted(self, event: Input.Submitted):
        files = event.input.id in ("root", "glob")
        output, field, option = (
            ("matches", "root", "glob") if files else ("result", "path", "keys")
        )
        path = self.query_one("#" + field, Input).value
        self.query_one("#" + output, Static).update("Working…")
        self.calculate(output, Path(path), self.query_one("#" + option, Input).value)

    def calculate(self, output, path, option):
        ticket = object()
        self.requests[output] = ticket
        self._calculate(output, path, option, ticket)

    @work(thread=True)
    def _calculate(self, output, path, option, ticket):
        try:
            path = path.expanduser()
            if output == "summary":
                year = datetime.now(UTC).year
                metrics, months = git_activity(path, year)
                result = Overview(year, metrics, months)
            elif output == "matches":
                result = inspect_files(path, option)
            else:
                result = validate(path, option)
        except (
            ValueError,
            OSError,
            RuntimeError,
            OverflowError,
            NotImplementedError,
        ) as exc:
            result = f"Unavailable · {exc}"

        def finish():
            if self.requests.get(output) is ticket:
                self.query_one("#" + output, Static).update(result)

        self.call_from_thread(finish)
