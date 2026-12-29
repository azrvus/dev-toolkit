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
from textual.widgets import Button, Input, Static, TabbedContent, TabPane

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


class Handle(Static):
    origin = None

    def on_mouse_down(self, event):
        if event.button == 1:
            self.capture_mouse()
            self.origin = (
                event.screen_x,
                event.screen_y,
                self.app.query_one("#window").region,
            )
            event.stop()

    def on_mouse_move(self, event):
        if self.origin is None:
            return
        x, y, box = self.origin
        dx, dy = event.screen_x - x, event.screen_y - y
        if self.id == "grip":
            self.app.place(box.x, box.y, box.width + dx, box.height + dy)
        else:
            # Free horizontal space when lifting a full-width dock.
            width = box.width
            if self.app.mode == "dock" and width >= 64:
                width = max(x - box.x + 3, round(width * 0.82))
            elif self.app.mode == "float":
                width = self.app.query_one("#window").region.width
            self.app.place(box.x + dx, box.y + dy, width, box.height)
        event.stop()

    def on_mouse_up(self):
        self.origin = None
        self.release_mouse()


class WorkspaceScreen(Screen):
    def on_resize(self):
        if self.query("#window"):
            self.app.layout_desktop()


class Workspace(App):
    BINDINGS: ClassVar = [
        Binding("f5", "panel('library')", "Library", priority=True),
        Binding("ctrl+t", "terminal", "Shell", priority=True),
        Binding("ctrl+y", "cycle", "Theme", priority=True),
        Binding("f1", "panel('home')", "Home", priority=True),
        Binding("f2", "panel('files')", "Files", priority=True),
        Binding("f3", "panel('dataset')", "JSONL", priority=True),
        Binding("f4", "panel('system')", "Health", priority=True),
        ("ctrl+r", "refresh_data", "Refresh"),
        Binding("ctrl+q", "quit", "Quit", priority=True),
        Binding("ctrl+b", "sidebar", "Sidebar", priority=True),
        Binding("ctrl+g", "maximize", "Zoom", priority=True),
        Binding("ctrl+n", "minimize", "Hide", priority=True),
        Binding("ctrl+k", "command", "Command", priority=True),
        ("escape", "back", "Back"),
    ]
    CSS = """
    Screen { background: #090909; color: #f2f2f2;  }
    Screen { layers: desk transition window side; }
    #desk { layer: desk; }
    #sidebar { layer: side; position: absolute; width: 18; height: 100%; background: #151515; padding: 1; }
    #sidebar Button { width: 100%; text-align: left; background: transparent; color: #bbbbbb; margin-bottom: 1; }
    #sidebar Button:hover, #sidebar Button.selected { background: white; color: black; }
    #sidebar .group { height: 2; padding-left: 1; color: #888888; }
    #sidebar #word { height: 3; padding-left: 1; text-style:bold; }
    #window { layer: window; position: absolute; background: #111111; }
    #titlebar { height: 1; background: #303030; }
    #titlebar Button { min-width: 3; background: transparent; color: white; }
    #titlebar Button:hover { background: white; color: black; }
    #drag { width: 1fr; height: 1; text-style: bold; padding-left: 1; }
    #foot { height: 1; background: #191919; color: #aaa; }
    #foot Static { width: 1fr; }
    #foot #grip { width: 6; text-align: right; color: white; }
    Console { height: 1fr; width: 1fr; padding: 0 1; background: #101010; }
    #repl { display: none; }
    Screen.aurora #sidebar { background: #141524; }
    Screen.aurora #titlebar { background: #453977; }
    Screen.aurora #sidebar Button.selected { background: #87e7de; }
    Screen.aurora Console { background: #0d1020; }
    Screen.ember #sidebar { background: #221714; }
    Screen.ember #titlebar { background: #7d3929; }
    Screen.ember #sidebar Button.selected { background: #ffb57b; }
    Screen.ember Console { background: #170e0b; }
    Screen.expanded Tabs { display: none; }
    Screen.compact .field { margin-bottom: 0; }
    Screen.compact .heading { margin-bottom: 0; }
    Screen.compact #hint { display: none; }

    #rail #palette { width: 12; }
    #rail #menu { min-width: 4; }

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
    #desk { width: 100%; padding: 0 2; }
    #brand { height: 5; margin: 1 0; }
    #identity { width: 1fr; height: 5; padding-top: 1; }
    #orbit { width: 31; height: 5; }
    Screen.compact #brand { height: 2; margin: 0; }
    Screen.compact #identity { height: 2; padding: 0; }
    Screen.compact #orbit { display: none; }
    Screen.compact #identity { height: 1; }
    Screen.compact #rail #caption { width: 1fr; }
    Screen.compact #brand { height: 1; }
    Screen.middle #brand { height: 5; margin: 0; }
    Screen.middle #orbit { display: block; }
    Screen.middle #identity { padding-top: 1; height: 4; }
    Screen.narrow #sidebar Button { margin-bottom: 0; }
    Screen.narrow #sidebar .group { height: 1; }
    Screen.narrow #sidebar #word { height: 2; }
    Screen.aurora, Screen.aurora #wipe { background: #0d0f1b; }
    Screen.ember, Screen.ember #wipe { background: #180f0d; }
    Screen.aurora #rail, Screen.aurora #rail Button { background: #22233e; }
    Screen.ember #rail, Screen.ember #rail Button { background: #35221b; }
    Screen.aurora #foot { background: #21223a; }
    Screen.ember #foot { background: #30201b; }
    Screen.aurora .field { background: #1d2036; }
    Screen.ember .field { background: #302320; }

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
        self.sidebar_open = True
        self.mode = "dock"
        self.last_mode = "dock"
        self.session = "shell"
        self.floating = None

    def get_default_screen(self):
        return WorkspaceScreen()

    def compose(self) -> ComposeResult:
        with Vertical(id="desk"):
            with Horizontal(id="rail"):
                yield Button("|||", id="menu")
                yield Static(
                    "  " + (Path.cwd().name or "/"), id="caption", markup=False
                )
                yield Button("Shell", id="shell")
                yield Button("Python", id="python")
                yield Button("Mono  ▾", id="palette", tooltip="Change theme · Ctrl+Y")
            with Horizontal(id="brand"):
                title = Text("◢  ", style="bold white")
                title.append("Dev Toolkit", style="bold #f7f7fa")
                title.append("\n   Local workspace", style=MUTED)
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
        with Vertical(id="sidebar"):
            yield Static("  //  PULSE", id="word")
            yield Static("WORKSPACE", classes="group")
            yield Button(">_  Terminal", id="nav-terminal")
            yield Button("()  Python", id="nav-python")
            yield Static("TOOLS", classes="group")
            for key, label in zip(
                ROUTES, ["Overview", "Files", "JSONL", "Health", "Library"]
            ):
                yield Button(label, id="nav-" + key)
        with Vertical(id="window"):
            with Horizontal(id="titlebar"):
                yield Handle("Terminal", id="drag")
                yield Button("Dock", id="dock")
                yield Button("−", id="minimize")
                yield Button("□", id="maximize")
            yield Console(id="pty", markup=False)
            yield Console(id="repl", markup=False)
            with Horizontal(id="foot"):
                yield Static("  Ctrl B  Sidebar     Ctrl G  Zoom     Ctrl N  Hide")
                yield Handle("  ◢ ", id="grip")

    def on_mount(self):
        self.sidebar_open = self.size.width >= 78 and self.size.height >= 22
        self.layout_desktop()
        self.tick_brand()
        if self.still:
            self.animation_level = "none"
        else:
            self.set_interval(0.09, self.tick_brand)
        self.action_refresh_data()
        self.action_terminal()

    def tick_brand(self):
        if not self.query("#orbit"):
            return
        mark = self.query_one("#orbit", Static)
        if mark.display:
            mark.update(orbit(self.frame, self.palette))
        self.frame += 1

    def on_button_pressed(self, event: Button.Pressed):
        key = event.button.id
        if key == "palette":
            self.action_cycle()
        elif key in ("shell", "python", "nav-terminal", "nav-python"):
            self.action_terminal(key.endswith("python"))
        elif key.startswith("nav-"):
            self.action_panel(ROUTES[key[4:]])
        elif key == "menu":
            self.action_sidebar()
        elif key == "dock":
            self.mode = "dock"
            self.layout_desktop()
            self.active_console().focus()
        elif key in ("minimize", "maximize"):
            getattr(self, "action_" + key)()

    def active_console(self):
        return self.query_one("#pty" if self.session == "shell" else "#repl", Console)

    def layout_desktop(self):
        w, h = self.size
        side = 18 if self.sidebar_open and w >= 58 else 0
        self.query_one("#sidebar").display = bool(side)
        self.screen.set_class(bool(side), "expanded")
        win = self.query_one("#window")
        win.display = self.mode != "hidden"
        width = w - side
        height = max(5, round(h * 0.42))
        if self.mode == "max":
            height = max(3, h - 1)
        x, y = side, h - height
        if self.mode == "float" and self.floating:
            x, y, width, height = self.floating
            width = min(max(34, width), w - side)
            height = min(max(5, height), h - 1)
            x = min(max(side, x), w - width)
            y = min(max(1, y), h - height)
        win.styles.offset = (x, y)
        win.styles.width = max(1, width)
        win.styles.height = max(1, height)
        bottom = height if self.mode == "dock" else 0
        desk = self.query_one("#desk")
        desk.styles.margin = (0, 0, bottom, side)
        desk.styles.width = max(1, w - side)
        desk.styles.height = max(1, h - bottom)
        self.screen.set_class(w - side < 58 or h - bottom < 23, "compact")
        self.screen.set_class(w - side >= 58 and 16 <= h - bottom < 23, "middle")
        self.screen.set_class(h < 24, "narrow")
        self.query_one("#drag", Handle).update(
            ("›  Terminal" if self.session == "shell" else "›  Python  /  dt")
            + ("     ·     drag to move" if width >= 64 else "")
        )

    def place(self, x, y, width, height):
        self.mode = "float"
        self.floating = (x, y, width, height)
        self.layout_desktop()

    def action_sidebar(self):
        self.sidebar_open = not self.sidebar_open
        self.layout_desktop()
        if self.sidebar_open and not self.still:
            self.slide_sidebar(0)

    def slide_sidebar(self, step):
        if not self.sidebar_open or not self.query("#sidebar"):
            return
        self.query_one("#sidebar").styles.offset = (-round(18 * (1 - step / 9) ** 3), 0)
        if step < 9:
            self.set_timer(0.027, lambda: self.slide_sidebar(step + 1))

    def action_maximize(self):
        if self.mode == "max":
            self.mode = self.last_mode
        else:
            self.last_mode = self.mode if self.mode != "hidden" else "dock"
            self.mode = "max"
        self.layout_desktop()
        self.active_console().focus()

    def action_minimize(self):
        if self.mode == "hidden":
            self.action_terminal(self.session == "python")
        else:
            self.last_mode = self.mode if self.mode != "max" else "dock"
            self.mode = "hidden"
            self.layout_desktop()
            self.action_command()

    def action_terminal(self, python=False):
        self.session = "python" if python else "shell"
        if self.mode == "hidden":
            self.mode = self.last_mode
        self.layout_desktop()
        active = self.active_console()
        for console in self.query(Console):
            console.display = console is active
        active.focus()
        self.call_after_refresh(active.paint)

    def action_cycle(self):
        names = list(THEMES)
        self.set_palette(names[(names.index(self.palette) + 1) % len(names)])

    def set_palette(self, name):
        self.palette = name
        for theme in THEMES:
            self.screen.set_class(theme == name, theme.lower())
        self.query_one("#palette", Button).label = f"{name}  ▾"
        self.query_one("#orbit", Static).update(orbit(self.frame, name))

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated):
        for key, target in ROUTES.items():
            self.query_one("#nav-" + key).set_class(target == event.pane.id, "selected")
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
        if step >= 10 or region.height < 4:
            wipe.display = False
            return
        top = round((region.height - 2) * step / 10)
        wipe.styles.offset = (region.x, region.y + 1 + top)
        wipe.styles.width = region.width
        wipe.styles.height = region.height - 1 - top
        wipe.display = True
        line = Text(no_wrap=True, overflow="crop")
        for x in range(region.width):
            level = round(1.5 + 1.5 * cos(x * 0.22 - step))
            line.append(".:-="[level], style=THEMES[self.palette][level])
        for trail in (1, 2):
            line.append("\n")
            for x in range(region.width):
                wave = cos(x * 0.21 - step + trail * 0.45)
                line.append(
                    " .:+"[round((wave + 1) * 1.5)],
                    style=THEMES[self.palette][2 - trail],
                )
        wipe.update(line)
        self.set_timer(0.035, lambda: self.drop(token, step + 1))

    def on_input_changed(self, event: Input.Changed):
        if event.input.id == "search":
            self.query_one("#catalog", Static).update(catalog(event.value))
            self.query_one("#library VerticalScroll").scroll_home(animate=False)

    def action_command(self):
        if self.mode == "max":
            self.mode = "dock"
            self.layout_desktop()
        self.query_one("#command", Input).focus()

    def action_back(self):
        self.query_one("#command", Input).value = ""
        self.action_panel(self.query_one(TabbedContent).active)

    def action_panel(self, panel):
        if self.mode == "max":
            self.mode = "dock"
            self.layout_desktop()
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
