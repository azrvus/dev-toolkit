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
from textual.app import App
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Input, Static

from ._version import __version__
from .analytics import git_activity
from .desktop import THEMES, catalog
from .jsonl import validate_jsonl
from .path_utils import find_files, get_tree
from .recap import MONTHS
from .terminal import Console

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
    """Render three flowing contours with independent light and motion."""
    art = Text(no_wrap=True)
    for y in range(5):
        if y:
            art.append("\n")
        for x in range(31):
            phase = frame * 0.085
            wave = 2 + 1.25 * sin(x * 0.26 - phase) + 0.65 * cos(x * 0.39 + phase)
            distance = abs(y - wave)
            intensity = max(0, 1 - distance / 2.6) * min(1, (x + 1) / 6, (31 - x) / 6)
            char = " .:-=+*#"[round(7 * intensity)]
            hue = (x / 10 + phase) % 6
            level = (
                round(3 * intensity) if theme == "Mono" else round(min(hue, 6 - hue))
            )
            art.append(char, style=THEMES[theme][level])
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


TOOLS = {
    "terminal": ("Terminal", ">_", "#6be5c4"),
    "home": ("Overview", "//", "#bdabff"),
    "files": ("Files", "~/", "#ffd486"),
    "dataset": ("JSONL", "{}", "#74c8ff"),
    "system": ("Health", "++", "#ff92b3"),
    "library": ("Library", "[]", "#91e19d"),
    "python": ("Python", "py", "#ffa677"),
}


class Handle(Static):
    origin = None

    def on_mouse_down(self, event):
        if event.button == 1:
            self.capture_mouse()
            win = self.parent.parent
            self.app.raise_window(win.id)
            self.origin = (event.screen_x, event.screen_y, win.region)
            event.stop()

    def on_mouse_move(self, event):
        if self.origin is None:
            return
        x, y, box = self.origin
        dx, dy = event.screen_x - x, event.screen_y - y
        win = self.parent.parent
        if win.zoomed:
            return
        if self.has_class("grip"):
            win.box = (box.x, box.y, box.width + dx, box.height + dy)
        else:
            win.box = (box.x + dx, box.y + dy, box.width, box.height)
        self.app.position(win)
        event.stop()

    def on_mouse_up(self):
        self.origin = None
        self.release_mouse()


class ToolWindow(Vertical):
    box = None
    zoomed = False
    step = 10

    def on_mouse_down(self, event):
        self.app.raise_window(self.id)

    def on_descendant_focus(self, event):
        if self.display:
            self.app.raise_window(self.id)

    def compose(self):
        name, mark, _ = TOOLS[self.id]
        with Horizontal(classes="bar"):
            yield Handle(f" {mark}   {name}", id="drag-" + self.id, classes="drag")
            yield Button("−", id="hide-" + self.id, tooltip="Minimize")
            yield Button("□", id="zoom-" + self.id, tooltip="Maximize or restore")
        with Vertical(classes="body"):
            if self.id == "home":
                with VerticalScroll():
                    yield Static(id="summary", markup=False)
            elif self.id in ("files", "dataset"):
                files = self.id == "files"
                with Horizontal(classes="field"):
                    yield Static("Directory" if files else "File")
                    yield Input(
                        "." if files else "",
                        id="root" if files else "path",
                        placeholder="Path to a .jsonl file",
                    )
                with Horizontal(classes="field"):
                    yield Static("Pattern" if files else "Required")
                    yield Input(
                        id="glob" if files else "keys",
                        placeholder="*.py   or blank for a tree"
                        if files
                        else "prompt, expected",
                    )
                with VerticalScroll():
                    yield Static(
                        "Press Enter to preview files."
                        if files
                        else "Press Enter to validate locally.",
                        id="matches" if files else "result",
                        markup=False,
                    )
            elif self.id == "system":
                with VerticalScroll():
                    yield Static(id="health", markup=False)
            elif self.id == "library":
                with Horizontal(classes="field"):
                    yield Static("Search")
                    yield Input(id="search", placeholder="Find a function or class")
                with VerticalScroll():
                    yield Static(catalog(""), id="catalog", markup=False)
            elif self.id == "python":
                yield Console(id="repl", markup=False)
        with Horizontal(classes="bottom"):
            yield Static("  Ctrl G  Zoom    Ctrl N  Hide", classes="keys")
            yield Handle("◢ ", classes="grip", id="grip-" + self.id)


class WorkspaceScreen(Screen):
    def on_resize(self):
        if self.query("#status"):
            self.app.layout_desktop()


class Workspace(App):
    BINDINGS: ClassVar = [
        *[
            Binding(f"f{i}", f"panel('{name}')", name, priority=True)
            for i, name in enumerate(ROUTES.values(), 1)
        ],
        *[
            Binding("ctrl+" + key, action, action, priority=True)
            for key, action in {
                "b": "sidebar",
                "k": "command",
                "y": "cycle",
                "t": "terminal",
                "g": "maximize",
                "n": "minimize",
                "q": "quit",
            }.items()
        ],
        ("escape", "back", "Back"),
        ("ctrl+r", "refresh_data", "Refresh"),
    ]
    CSS = """
    Screen { background: #0c0e14; color: #ecedf6; }
    #desktop { layer: base; width: 100%; height: 100%; }
    #rail { height: 1; background: #1b1e2a; }
    #caption { width: 1fr; padding-left: 1; }
    Button, Button:focus, Button.-active { height: 1; min-width: 4; width: auto; border: none; padding: 0 1; background: transparent; color: #edeff7; }
    Button:hover { color: black; background: #efeff4; }
    #palette { width: 13; }
    #sidebar { width: 21; height: 100%; background: #151822; padding: 1; }
    #word { height: 3; padding-left: 1; text-style: bold; }
    #sidebar Button { width: 100%; text-align: left; content-align: left middle; margin-bottom: 1; padding: 0 1; }
    #sidebar Button:hover, #sidebar Button:focus { background: #343948; color: white; }
    #sidebar Button.selected { background: #282d3b; text-style: bold; }
    .section { height: 2; padding-left: 1; color: #969daf; }
    #space { height: 1fr; }
    #orbit { height: 5; }
    Screen.compact #orbit { display: none; }
    Screen.compact #sidebar Button { margin-bottom: 0; }
    Screen.compact .section { height: 1; }
    Screen.compact #word { height: 2; }
    #pty { background: #0c0e14; padding: 0 1; }
    Console { width: 1fr; height: 1fr; }
    #status { height: 1; background: #1b1e2a; color: #c2c6d6; }
    #command { display: none; }
    ToolWindow { position: absolute; display: none; background: #1b1e29; }
    .bar, .bottom { height: 1; }
    .bar Button { min-width: 5; width: 5; padding: 0; color: #111318; text-style: bold; }
    .bar Button:hover { background: white 45%; }
    .drag { width: 1fr; color: #101116; text-style: bold; }
    .body { padding: 1 2 0 2; height: 1fr; }
    #python .body { padding: 0 1; }
    .bottom { background: #252937; }
    .keys { width: 1fr; color: #bcc1cf; }
    .grip { width: 6; text-align: right; }
    .field { height: 1; margin-bottom: 1; background: #10121a; }
    .field:focus-within { background: #2e3446; }
    .field Static { width: 11; padding-left: 1; color: #c6c9d8; }
    Input, Input:focus { border: none; width: 1fr; padding: 0 1; height: 1; background: transparent; }
    Input > .input--placeholder { color: #a6abbb; }
    VerticalScroll { scrollbar-size: 1 1; }
    Screen.mono, Screen.mono #pty { background: #090909; }
    Screen.mono #sidebar, Screen.mono .field { background: #161616; }
    Screen.mono ToolWindow, Screen.mono #rail, Screen.mono #status, Screen.mono .bottom { background: #242424; }
    Screen.ember #pty { background: #180f0d; }
    Screen.ember #sidebar, Screen.ember .field { background: #241817; }
    Screen.ember ToolWindow, Screen.ember #rail, Screen.ember #status, Screen.ember .bottom { background: #382522; }
    """

    def __init__(self, no_motion=False):
        super().__init__()
        self.still = no_motion
        self.frame = 0
        self.palette = "Aurora"
        self.requests = {}
        self.stack = []
        self.sidebar_open = True
        self.transition_id = 0
        self.saved = []

    def get_default_screen(self):
        return WorkspaceScreen()

    def compose(self):
        with Vertical(id="desktop"):
            with Horizontal(id="rail"):
                yield Button("|||", id="menu", tooltip="Toggle sidebar")
                yield Static(
                    "  Terminal    /    " + (Path.cwd().name or "/"),
                    id="caption",
                    markup=False,
                )
                yield Button("Commands", id="commands")
                yield Button("Aurora  ▾", id="palette")
            with Horizontal(id="space"):
                with Vertical(id="sidebar"):
                    yield Static("◢   P U L S E", id="word")
                    for key, (name, _, _) in TOOLS.items():
                        if key == "home":
                            yield Static("TOOLS", classes="section")
                        yield Button(name, id="nav-" + key)
                    yield Static(id="orbit")
                yield Console(id="pty", markup=False)
            yield Input(
                id="command",
                placeholder="/home   /files   /jsonl   /health   /library   /python",
            )
            yield Static(id="status")
        for key in list(TOOLS)[1:]:
            yield ToolWindow(id=key)

    def on_mount(self):
        self.sidebar_open = self.size.width >= 66
        self.layout_desktop()
        self.set_palette(self.palette)
        self.tick_brand()
        if self.still:
            self.animation_level = "none"
        else:
            self.set_interval(0.09, self.tick_brand)
        self.action_refresh_data()
        self.query_one("#pty").focus()

    def tick_brand(self):
        if not self.query("#orbit"):
            return
        mark = self.query_one("#orbit", Static)
        if mark.display and self.sidebar_open:
            art = orbit(self.frame, self.palette)
            mark.update(Text("\n").join([line[6:25] for line in art.split("\n")]))
        self.frame += 1

    def accent(self, key):
        i = list(TOOLS).index(key)
        return (
            TOOLS[key][2]
            if self.palette == "Aurora"
            else THEMES[self.palette][3 - i % 3]
        )

    def decorate(self):
        self.screen.styles.layers = (
            "base",
            *self.stack,
            *[key for key in list(TOOLS)[1:] if key not in self.stack],
        )
        top = self.stack[-1] if self.stack else "terminal"
        for key, (name, mark, _) in TOOLS.items():
            color = self.accent(key)
            button = self.query_one("#nav-" + key, Button)
            label = Text().append(f" {mark} ", style=f"bold #101116 on {color}")
            label.append("  " + name.ljust(8), style="#f4f4fa")
            if key in self.stack:
                label.append("•", style=color)
            else:
                label.append(" ")
            button.label = label
            button.set_class(key == top, "selected")
            if key != "terminal":
                win = self.query_one("#" + key)
                win.styles.layer = key
                win.query_one(".bar").styles.background = color
                win.query_one(".grip").styles.color = color
        status = Text().append(
            "  SHELL  ", style="bold #101116 on " + self.accent("terminal")
        )
        status.append(
            "   ^B Sidebar    ^T Desktop    ^K Commands    ^Y Theme    ^Q Quit"
        )
        self.query_one("#status", Static).update(status)

    def layout_desktop(self):
        self.side = 21 if self.sidebar_open and self.size.width >= 58 else 0
        self.query_one("#sidebar").display = bool(self.side)
        self.screen.set_class(self.size.height < 27 or not self.side, "compact")
        for key in self.stack:
            self.position(self.query_one("#" + key))

    def position(self, win):
        width, height = self.size.width - self.side, max(1, self.size.height - 2)
        x, y, w, h = win.box
        if win.zoomed:
            x, y, w, h = self.side, 1, width, height
        w = min(width, max(34, w))
        h = min(height, max(10, h))
        x = max(self.side, min(x, self.size.width - w))
        y = max(1, min(y, height + 1 - h))
        win.styles.offset = (x, y)
        win.styles.width = w
        win.styles.height = max(2, round(h * (1 - (1 - win.step / 10) ** 3)))
        name, mark, _ = TOOLS[win.id]
        trail = "  " + ".:-=+*+=-:."[win.step :] if win.step < 10 else ""
        win.query_one(".drag", Handle).update(f" {mark}   {name}{trail}")

    def reveal(self, win):
        if not win.display or win.step >= 10:
            return
        win.step += 1
        self.position(win)
        if win.step < 10:
            self.set_timer(0.028, lambda: self.reveal(win))

    def raise_window(self, key):
        if key in self.stack and self.stack[-1] != key:
            self.stack.remove(key)
            self.stack.append(key)
            self.decorate()

    def action_panel(self, panel):
        self.hide_command()
        win = self.query_one("#" + panel, ToolWindow)
        if panel not in self.stack:
            self.saved = []
            self.transition_id += 1
            if win.box is None:
                width = self.size.width - self.side
                w = min(width, max(48, round(width * 0.69)))
                h = min(18, max(11, self.size.height // 2))
                i = len(self.stack) % 5
                win.box = (
                    max(self.side, self.size.width - w - 3 - i * 5),
                    3 + i * 2,
                    w,
                    h,
                )
            self.stack.append(panel)
            win.display = True
            win.step = 10 if self.still or panel == "python" else 0
            self.position(win)
            self.reveal(win)
            self.decorate()
        self.raise_window(panel)
        win.query_one(
            "Console"
            if panel == "python"
            else "Input"
            if panel in ("files", "dataset", "library")
            else "VerticalScroll"
        ).focus()

    def hide_command(self):
        self.query_one("#command").display = False
        self.query_one("#status").display = True

    def action_terminal(self, python=False):
        if python:
            self.action_panel("python")
            return
        self.hide_command()
        if self.stack:
            self.saved = self.stack.copy()
            for key in self.stack:
                self.query_one("#" + key).display = False
            self.stack.clear()
            self.decorate()
        elif self.saved:
            saved, self.saved = self.saved, []
            for key in saved:
                self.action_panel(key)
            return
        self.query_one("#pty").focus()

    def action_sidebar(self):
        self.sidebar_open = not self.sidebar_open
        self.layout_desktop()
        if self.sidebar_open and not self.still:
            self.slide_sidebar(0)

    def slide_sidebar(self, step):
        if not self.sidebar_open or not self.query("#sidebar"):
            return
        self.query_one("#sidebar").styles.offset = (-round(21 * (1 - step / 9) ** 3), 0)
        if step < 9:
            self.set_timer(0.027, lambda: self.slide_sidebar(step + 1))

    def action_maximize(self):
        if self.stack:
            win = self.query_one("#" + self.stack[-1])
            win.zoomed = not win.zoomed
            self.position(win)

    def action_minimize(self):
        if self.stack:
            self.query_one("#" + self.stack.pop()).display = False
            self.decorate()
            self.action_back()

    def action_back(self):
        self.hide_command()
        if self.stack:
            self.action_panel(self.stack[-1])
        else:
            self.query_one("#pty").focus()

    def action_command(self):
        self.query_one("#status").display = False
        cmd = self.query_one("#command", Input)
        cmd.display = True
        cmd.value = ""
        cmd.focus()

    def action_cycle(self):
        names = list(THEMES)
        self.set_palette(names[(names.index(self.palette) + 1) % len(names)])

    def set_palette(self, name):
        self.palette = name
        for theme in THEMES:
            self.screen.set_class(theme == name, theme.lower())
        self.query_one("#palette", Button).label = f"{name}  ▾"
        self.decorate()

    def on_button_pressed(self, event: Button.Pressed):
        key = event.button.id
        if key == "menu":
            self.action_sidebar()
            self.action_back()
        elif key == "palette":
            self.action_cycle()
            self.action_back()
        elif key == "commands":
            self.action_command()
        elif key == "nav-terminal":
            if self.stack:
                self.action_terminal()
            else:
                self.hide_command()
                self.query_one("#pty").focus()
        elif key.startswith("nav-"):
            self.action_panel(key[4:])
        elif key.startswith(("hide-", "zoom-")):
            self.raise_window(key.split("-", 1)[1])
            if key.startswith("hide-"):
                self.action_minimize()
            else:
                self.action_maximize()

    def on_input_changed(self, event: Input.Changed):
        if event.input.id == "search":
            self.query_one("#catalog", Static).update(catalog(event.value))
            self.query_one("#library VerticalScroll").scroll_home(animate=False)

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
                self.hide_command()
                if name == "theme":
                    self.action_cycle()
                elif name.startswith("theme "):
                    theme = name[6:].strip().title()
                    if theme in THEMES:
                        self.set_palette(theme)
                    else:
                        self.notify("Choose mono, aurora or ember")
                else:
                    if name == "shell" and not self.stack:
                        self.query_one("#pty").focus()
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
