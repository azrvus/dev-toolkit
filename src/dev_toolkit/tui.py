"""Pulse — an optional keyboard-first workspace."""

import platform
import shutil
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from typing import ClassVar

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Footer, Input, Static, TabbedContent, TabPane

from ._version import __version__
from .analytics import git_activity
from .jsonl import validate_jsonl
from .path_utils import find_files, get_tree
from .recap import pulse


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
    Screen { background: #081220; color: #eafffb; }
    #brand { background: #14253d; color: #6df1da; text-style: bold; height: 3; padding: 1 2; }
    TabPane { padding: 1 2; height: 1fr; }
    TabbedContent, ContentSwitcher { height: 1fr; }
    Tab.-active { color: #6df1da; text-style: bold; }
    Tabs Underline { color: #ae99ff; }
    Input { border: tall #354769; background: #112137; }
    Input:focus { border: tall #6df1da; }
    .label { color: #c0acff; text-style: bold; margin-bottom: 1; }
    VerticalScroll { margin-top: 1; border-left: thick #436376; padding-left: 2; }
    Footer { background: #14253d; }
    """

    def __init__(self, no_motion=False):
        super().__init__()
        self.still = no_motion
        self.frame = 0
        self.requests = {}

    def compose(self) -> ComposeResult:
        yield Static(id="brand")
        with TabbedContent():
            with TabPane("Overview", id="home"):
                yield Static(
                    "WORKSPACE    /    " + str(Path.cwd()),
                    classes="label",
                    markup=False,
                )
                with VerticalScroll():
                    yield Static(id="summary", markup=False)
            with TabPane("Files", id="files"):
                yield Static(
                    "Directory and optional glob  ·  Enter to preview or search",
                    classes="label",
                )
                yield Input(".", id="root", placeholder="Directory")
                yield Input(id="glob", placeholder="Blank for tree or e.g. *.py")
                with VerticalScroll():
                    yield Static(id="matches", markup=False)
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
                    yield Static(id="result", markup=False)
            with TabPane("Diagnostics", id="system"):
                yield Static("RUNTIME    /    LOCAL ONLY", classes="label")
                with VerticalScroll():
                    yield Static(id="health", markup=False)
        yield Footer()

    def on_mount(self):
        self.tick_brand()
        if self.still:
            self.animation_level = "none"
        else:
            self.set_interval(0.12, self.tick_brand, repeat=15)
        self.action_refresh_data()

    def tick_brand(self):
        wave = "▁▂▃▅▇█▆▄▂▁"
        i = self.frame % len(wave)
        self.query_one("#brand", Static).update(
            f"{wave[i:] + wave[:i]}   DEV TOOLKIT   /   PULSE"
        )
        self.frame += 1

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
                result = Text(
                    f"{year}   /   HEAD   ·   UTC\n\nJAN  {pulse(months)}  DEC\n\n",
                    "bold #6df1da",
                )
                for label, value in metrics.items():
                    result.append(f"{value:>8,}    {label}\n", style="#eafffb")
                result.append(
                    "\nF2   Explore files     F3   Check a dataset", style="#c0acff"
                )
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
