"""Pulse — an optional keyboard-first workspace."""

import platform
import shutil
from datetime import UTC, datetime
from itertools import islice
from math import cos, sin
from pathlib import Path
from typing import ClassVar

from rich.table import Table
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Input, Static, TabbedContent, TabPane

from ._version import __version__
from .analytics import git_activity
from .jsonl import validate_jsonl
from .path_utils import find_files, get_tree
from .recap import MONTHS

ACCENT = "#c2b4ff"
MUTED = "#9b9fab"
ROUTES = {"home": "home", "files": "files", "jsonl": "dataset", "health": "system"}


def orbit(frame):
    """Project a rotating loop onto a fixed ASCII canvas."""
    grid = [{} for _ in range(5)]
    phase = frame * 0.055
    for i in range(116):
        theta = i * 6.283185 / 116
        depth = cos(theta + phase)
        x = round(15 + 13 * cos(theta))
        y = round(2 + 1.7 * sin(2 * theta + phase))
        if depth > grid[y].get(x, (-2,))[0]:
            grid[y][x] = (depth, ".,:+*"[round(2 + 2 * depth)])
    art = Text(no_wrap=True)
    for row, points in enumerate(grid):
        if row:
            art.append("\n")
        for x in range(31):
            z, char = points.get(x, (-1, " "))
            art.append(
                char,
                style=("#525467", "#8d86bb", ACCENT, "#f2eeff")[round((z + 1) * 1.5)],
            )
    return art


class Overview:
    def __init__(self, year, metrics, months):
        self.year, self.metrics, self.months = year, metrics, months

    def __rich_console__(self, console, options):
        width = options.max_width
        yield Text(f"Repository activity     {self.year} UTC", style="bold #ececf2")
        yield Text("")
        if width < 62:
            for key, value in self.metrics.items():
                yield Text(f"{key}   {value:,}")
        else:
            table = Table.grid(expand=True)
            for _ in self.metrics:
                table.add_column(ratio=1)
            table.add_row(
                *(
                    Text(f"{value:,}", style="bold " + ACCENT)
                    for value in self.metrics.values()
                )
            )
            table.add_row(*(Text(key, style=MUTED) for key in self.metrics))
            yield table
        yield Text("\nCommits by month", style="bold #ececf2")
        columns = 12 if width >= 68 else 6 if width >= 36 else 3
        months = Table.grid(expand=True)
        for _ in range(columns):
            months.add_column(ratio=1)
        for i in range(0, 12, columns):
            months.add_row(*(Text(m, style=MUTED) for m in MONTHS[i : i + columns]))
            months.add_row(
                *(
                    Text(f"{n:,}", style=ACCENT if n else "#777b88")
                    for n in self.months[i : i + columns]
                )
            )
        yield months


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
    count = "50+" if len(issues) > 50 else str(len(issues))
    output = Text(
        f"{count} issue{'s' if len(issues) != 1 else ''} found", style="bold #ffbc9d"
    )
    for issue in issues[:50]:
        location = f"Line {issue.line}" if issue.line else "File"
        output.append(f"\n{location:<12}", style=MUTED)
        output.append(issue.message, style="#e9e9f0")
    if len(issues) > 50:
        output.append("\nShowing the first 50 issues.", style=MUTED)
    return output


class WorkspaceScreen(Screen):
    def on_resize(self):
        self.set_class(self.size.width < 58 or self.size.height < 23, "compact")


class Workspace(App):
    BINDINGS: ClassVar = [
        ("f1", "panel('home')", "Home"),
        ("f2", "panel('files')", "Files"),
        ("f3", "panel('dataset')", "JSONL"),
        ("f4", "panel('system')", "Health"),
        ("ctrl+r", "refresh_data", "Refresh"),
        ("ctrl+q", "quit", "Quit"),
        Binding("ctrl+k", "command", "Command", priority=True),
        ("escape", "back", "Back"),
    ]
    CSS = """
    Screen { background: #111216; color: #e9e9f0; align-horizontal: center; }
    #desk { width: 100%; max-width: 96; padding: 0 3; }
    #brand { height: 5; margin: 1 0; }
    #identity { width: 1fr; height: 5; padding-top: 1; }
    #orbit { width: 31; height: 5; }
    Screen.compact #brand { height: 2; margin: 0; }
    Screen.compact #identity { height: 2; padding: 0; }
    Screen.compact #orbit { display: none; }
    Screen.compact #desk { padding: 0 1; }
    Screen.compact TabPane { padding: 1 0 0 0; }
    TabbedContent, ContentSwitcher { height: 1fr; }
    TabPane { padding: 2 0 0 0; height: 1fr; }
    Tabs { height: 1; }
    Tabs Underline { display: none; }
    Tab { background: #111216; color: #999da9; padding: 0 2; }
    Tab.-active { background: #292638; color: #d1c6ff; text-style: bold; }
    Tab:hover { background: #24252c; }
    .heading { text-style: bold; margin-bottom: 1; }
    .field { height: 1; background: #1c1e24; margin-bottom: 1; }
    .field:focus-within { background: #252633; }
    .field Static { width: 12; padding-left: 1; color: #b7bac7; }
    Input, Input:focus { height: 1; width: 1fr; border: none; background: transparent; padding: 0 1; }
    Input > .input--placeholder { color: #999dab; }
    Input > .input--cursor { background: #c2b4ff; color: #111216; }
    VerticalScroll { scrollbar-size: 1 1; }
    #commandbar { height: 3; background: #1e2028; padding: 1; }
    #commandbar:focus-within { background: #282737; }
    #commandbar Static { width: 2; color: #c2b4ff; text-style: bold; }
    #hint { height: 1; margin: 1 0; color: #969aa8; }
    Screen.compact #hint { margin: 0; }
    Screen.compact #commandbar { height: 1; padding: 0; }
    """

    def __init__(self, no_motion=False):
        super().__init__()
        self.still = no_motion
        self.frame = 0
        self.requests = {}

    def get_default_screen(self):
        return WorkspaceScreen()

    def compose(self) -> ComposeResult:
        with Vertical(id="desk"):
            with Horizontal(id="brand"):
                title = Text("//  ", style="bold " + ACCENT)
                title.append("Dev Toolkit", style="bold #f7f7fa")
                title.append("   /   " + (Path.cwd().name or "/"), style=MUTED)
                yield Static(title, id="identity")
                yield Static(id="orbit")
            with TabbedContent():
                with TabPane("Overview", id="home"), VerticalScroll():
                    yield Static(id="summary", markup=False)
                with TabPane("Files", id="files"):
                    yield Static("Explore files", classes="heading")
                    with Horizontal(classes="field"):
                        yield Static("Directory")
                        yield Input(".", id="root")
                    with Horizontal(classes="field"):
                        yield Static("Pattern")
                        yield Input(
                            id="glob", placeholder="*.py   or leave blank for a tree"
                        )
                    with VerticalScroll():
                        yield Static(
                            "Press Enter to preview files.", id="matches", markup=False
                        )
                with TabPane("JSONL", id="dataset"):
                    yield Static("Validate a dataset", classes="heading")
                    with Horizontal(classes="field"):
                        yield Static("File")
                        yield Input(id="path", placeholder="Path to a .jsonl file")
                    with Horizontal(classes="field"):
                        yield Static("Required")
                        yield Input(id="keys", placeholder="prompt, expected")
                    with VerticalScroll():
                        yield Static(
                            "Press Enter to check this file locally.",
                            id="result",
                            markup=False,
                        )
                with TabPane("Health", id="system"), VerticalScroll():
                    yield Static("Local diagnostics", classes="heading")
                    yield Static(id="health", markup=False)
            with Horizontal(id="commandbar"):
                yield Static(">")
                yield Input(
                    id="command", placeholder="/home    /files    /jsonl    /health"
                )
            yield Static(
                "Ctrl K  Commands     Ctrl R  Refresh     Ctrl Q  Quit", id="hint"
            )

    def on_mount(self):
        self.tick_brand()
        if self.still:
            self.animation_level = "none"
        else:
            self.set_interval(0.14, self.tick_brand)
        self.action_refresh_data()
        self.action_command()

    def tick_brand(self):
        mark = self.query_one("#orbit", Static)
        if mark.display:
            mark.update(orbit(self.frame))
        self.frame += 1

    def action_command(self):
        self.query_one("#command", Input).focus()

    def action_back(self):
        self.query_one("#command", Input).value = ""
        self.action_panel(self.query_one(TabbedContent).active)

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
        if event.input.id == "command":
            name = event.value.strip().lower().removeprefix("/")
            if name not in ROUTES:
                event.input.value = ""
                event.input.placeholder = "Try /home, /files, /jsonl or /health"
                return
            event.input.value = ""
            event.input.placeholder = "/home    /files    /jsonl    /health"
            self.action_panel(ROUTES[name])
            return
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
