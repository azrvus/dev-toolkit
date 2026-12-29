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
from textual.app import App, ComposeResult, SuspendNotSupported
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Input, Static, TabbedContent, TabPane

from ._version import __version__
from .analytics import git_activity
from .desktop import THEMES, catalog, launch
from .jsonl import validate_jsonl
from .path_utils import find_files, get_tree
from .recap import MONTHS

ACCENT = "#ffffff"
MUTED = "#aaaaaa"
ROUTES = {
    "home": "home",
    "files": "files",
    "jsonl": "dataset",
    "health": "system",
    "library": "library",
}


def orbit(frame, theme="Mono"):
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
                style=THEMES[theme][
                    (round((z + 1) * 1.5) + (frame // 7 if theme != "Mono" else 0)) % 4
                ],
            )
    return art


class Overview:
    def __init__(self, year, metrics, months):
        self.year, self.metrics, self.months = year, metrics, months

    def __rich_console__(self, console, options):
        width = options.max_width
        yield Text(f"Repository activity     {self.year} UTC", style="bold #ececec")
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
        yield Text("\nCommits by month", style="bold #ececec")
        columns = 12 if width >= 68 else 6 if width >= 36 else 3
        months = Table.grid(expand=True)
        for _ in range(columns):
            months.add_column(ratio=1)
        for i in range(0, 12, columns):
            months.add_row(*(Text(m, style=MUTED) for m in MONTHS[i : i + columns]))
            months.add_row(
                *(
                    Text(f"{n:,}", style=ACCENT if n else "#888888")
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
        f"{count} issue{'s' if len(issues) != 1 else ''} found", style="bold #ffffff"
    )
    for issue in issues[:50]:
        location = f"Line {issue.line}" if issue.line else "File"
        output.append(f"\n{location:<12}", style=MUTED)
        output.append(issue.message, style="#f2f2f2")
    if len(issues) > 50:
        output.append("\nShowing the first 50 issues.", style=MUTED)
    return output


class WorkspaceScreen(Screen):
    def on_resize(self):
        self.set_class(self.size.width < 58 or self.size.height < 23, "compact")


class Workspace(App):
    BINDINGS: ClassVar = [
        ("f5", "panel('library')", "Library"),
        Binding("ctrl+t", "terminal", "Shell", priority=True),
        Binding("ctrl+y", "cycle", "Theme", priority=True),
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
    Screen { background: #090909; color: #f2f2f2; align-horizontal: center; }
    Screen { layers: desk transition; }
    #desk { layer: desk; }
    #wipe { layer: transition; position: absolute; display: none; background: #090909; }
    #rail { height: 1; background: #181818; }
    #rail Static { width: 1fr; padding-left: 1; text-style: bold; }
    Button, Button:focus, Button:hover, Button.-active {
        height: 1; min-width: 8; width: auto; border: none; padding: 0 1;
        background: #181818; color: #eeeeee; text-style: none;
    }
    Button:hover, Button:focus { background: #ffffff; color: #090909; }
    Screen.aurora Tab.-active { background: #bbaaff; color: #101018; }
    Screen.aurora #commandbar:focus-within { background: #282338; }
    Screen.aurora .heading { color: #8fe5dc; }
    Screen.ember Tab.-active { background: #ffb577; color: #100c08; }
    Screen.ember #commandbar:focus-within { background: #362720; }
    Screen.ember .heading { color: #ffbd91; }
    #desk { width: 100%; max-width: 108; padding: 0 3; }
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
    Tab { background: #090909; color: #aaaaaa; padding: 0 1; }
    Tab.-active { background: #ffffff; color: #080808; text-style: bold; }
    Tab:hover { background: #282828; }
    .heading { text-style: bold; margin-bottom: 1; }
    .field { height: 1; background: #181818; margin-bottom: 1; }
    .field:focus-within { background: #222222; }
    .field Static { width: 12; padding-left: 1; color: #bbbbbb; }
    Input, Input:focus { height: 1; width: 1fr; border: none; background: transparent; padding: 0 1; }
    Input > .input--placeholder { color: #999999; }
    Input > .input--cursor { background: #ffffff; color: #090909; }
    VerticalScroll { scrollbar-size: 1 1; }
    #commandbar { height: 3; background: #191919; padding: 1; }
    #commandbar:focus-within { background: #222222; }
    #commandbar Static { width: 2; color: #ffffff; text-style: bold; }
    #hint { height: 1; margin: 1 0; color: #aaaaaa; }
    Screen.compact #hint { margin: 0; }
    Screen.compact #commandbar { height: 1; padding: 0; }
    """

    def __init__(self, no_motion=False):
        super().__init__()
        self.still = no_motion
        self.frame = 0
        self.requests = {}
        self.palette = "Mono"
        self.transition_id = 0

    def get_default_screen(self):
        return WorkspaceScreen()

    def compose(self) -> ComposeResult:
        with Vertical(id="desk"):
            with Horizontal(id="rail"):
                yield Static("PULSE")
                yield Button("Shell", id="shell")
                yield Button("Python", id="python")
                yield Button("Theme / Mono", id="palette")
            with Horizontal(id="brand"):
                title = Text("◢  ", style="bold white")
                title.append("Dev Toolkit", style="bold #f7f7fa")
                title.append("\n" + (Path.cwd().name or "/"), style=MUTED)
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
                with TabPane("Library", id="library"):
                    with Horizontal(classes="field"):
                        yield Static("Search")
                        yield Input(
                            id="search",
                            placeholder="Find a tool, then open Python to use dt",
                        )
                    with VerticalScroll():
                        yield Static(catalog(""), id="catalog", markup=False)
            with Horizontal(id="commandbar"):
                yield Static(">")
                yield Input(
                    id="command",
                    placeholder="/home   /files   /jsonl   /health   /library",
                )
            yield Static(
                "Ctrl K  Commands    Ctrl T  Shell    Ctrl Y  Theme    Ctrl Q  Quit",
                id="hint",
            )

        yield Static(id="wipe", markup=False)

    def on_mount(self):
        self.tick_brand()
        if self.still:
            self.animation_level = "none"
        else:
            self.set_interval(0.14, self.tick_brand)
        self.action_refresh_data()
        self.action_command()

    def tick_brand(self):
        if not self.query("#orbit"):
            return
        mark = self.query_one("#orbit", Static)
        if mark.display:
            mark.update(orbit(self.frame, self.palette))
        self.frame += 1

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "palette":
            self.action_cycle()
        elif event.button.id in ("shell", "python"):
            self.action_terminal(event.button.id == "python")

    def action_terminal(self, python=False):
        error = None
        try:
            with self.suspend():
                try:
                    launch(python)
                except OSError as exc:
                    error = str(exc)
        except SuspendNotSupported:
            error = "This terminal cannot suspend Pulse."
        if error:
            self.notify(error, severity="error")
        else:
            self.action_refresh_data()

    def action_cycle(self):
        names = list(THEMES)
        self.set_palette(names[(names.index(self.palette) + 1) % len(names)])

    def set_palette(self, name):
        self.palette = name
        for theme in THEMES:
            self.screen.set_class(theme == name, theme.lower())
        self.query_one("#palette", Button).label = f"Theme / {name}"
        self.query_one("#orbit", Static).update(orbit(self.frame, name))

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated):
        if self.still:
            return
        self.transition_id += 1
        token = self.transition_id
        self.call_after_refresh(self.drop, token, 0)

    def drop(self, token, step):
        if (
            token != self.transition_id
            or not self.query("#wipe")
            or not self.query(TabbedContent)
        ):
            return
        wipe = self.query_one("#wipe", Static)
        region = self.query_one(TabbedContent).region
        if step >= 6 or region.height < 4:
            wipe.display = False
            return
        top = round((region.height - 2) * step / 6)
        wipe.styles.offset = (region.x, region.y + 1 + top)
        wipe.styles.width = region.width
        wipe.styles.height = region.height - 1 - top
        wipe.display = True
        line = Text(no_wrap=True, overflow="crop")
        for x in range(region.width):
            level = round(1.5 + 1.5 * cos(x * 0.22 - step))
            line.append(".:-="[level], style=THEMES[self.palette][level])
        wipe.update(line)
        self.set_timer(0.035, lambda: self.drop(token, step + 1))

    def on_input_changed(self, event: Input.Changed):
        if event.input.id == "search":
            self.query_one("#catalog", Static).update(catalog(event.value))
            self.query_one("#library VerticalScroll").scroll_home(animate=False)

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
                if panel in ("files", "dataset", "library")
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
        if event.input.id == "search":
            self.query_one("#library VerticalScroll").focus()
            return
        if event.input.id == "command":
            name = event.value.strip().lower().removeprefix("/")
            if name in ("shell", "python", "theme") or name.startswith("theme "):
                event.input.value = ""
                if name == "theme":
                    self.action_cycle()
                elif name.startswith("theme "):
                    theme = name[6:].strip().title()
                    if theme in THEMES:
                        self.set_palette(theme)
                    else:
                        self.notify("Choose mono, aurora or ember")
                else:
                    self.action_terminal(name == "python")
                return
            if name not in ROUTES:
                event.input.value = ""
                event.input.placeholder = "Try /home, /files, /jsonl or /health"
                return
            event.input.value = ""
            event.input.placeholder = "/home   /files   /jsonl   /health   /library"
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
