"""Pulse — an optional keyboard-first workspace."""

import os
import platform
import shutil
import time
import uuid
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
from textual.widgets import Button, ContentSwitcher, Input, OptionList, Static
from textual.widgets.option_list import Option

import dev_toolkit as toolkit

from ._version import __version__
from .analytics import git_activity
from .audio import Player
from .desktop import THEMES, catalog, kitten, swatches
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
    "music": "music",
    "utils": "utils",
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


GROUPS = (
    ("Files & paths", "~/", "path_utils io async_io watcher"),
    ("Data & JSON", "{}", "jsonl dict_utils config encoding pagination"),
    ("Text & URLs", "Aa", "text transforms templating url_utils formatters"),
    ("Validation", "OK", "validators env_validator masking"),
    ("Runtime", ">_", "process system env logger http cli"),
    (
        "Timing & jobs",
        "//",
        "cache concurrency events timer rate_limiter retry retry_utils decorators",
    ),
    ("IDs & hashes", "##", "crypto_utils hash random_utils"),
    ("Display", "++", "color cli_spinner cli_formatters banner"),
)
APPS = {
    "home": ("//", "Activity"),
    "files": ("~/", "Files"),
    "dataset": ("{}", "JSONL"),
    "system": ("++", "Health"),
    "library": ("[]", "Library"),
    "music": ("♫", "Music & radio"),
    "utils": ("✦", "Quick tools"),
}


def options(query, palette):
    """Build a searchable index from the actual public exports."""
    query = query.strip().lower().removeprefix("dt.")
    groups = {m: i for i, (_, _, mods) in enumerate(GROUPS) for m in mods.split()}
    buckets = {}
    for name in toolkit.__all__:
        value = getattr(toolkit, name)
        if callable(value):
            index = groups.get(value.__module__.split(".")[-1], len(GROUPS))
            buckets.setdefault(index, []).append(name)
    for i, (group, mark, _) in enumerate((*GROUPS, ("Other", "..", ""))):
        names = [
            n
            for n in sorted(buckets.get(i, []), key=str.lower)
            if query in (group + " " + n).lower()
        ]
        if not names:
            continue
        color = THEMES[palette][i % 4]
        yield Option(
            Text(mark + "  " + group.upper(), style="bold " + color), disabled=True
        )
        for name in names:
            initials = "".join(word[0] for word in name.split("_") if word)
            icon = (initials[:2] if len(initials) > 1 else name[:2]).upper()
            label = Text().append(f" {icon} ", style="bold #10121a on " + color)
            label.append(" " + name)
            yield Option(label, id="fn-" + name)


class Workspace(App):
    BINDINGS: ClassVar = [
        *[
            Binding(f"f{i}", f"panel('{name}')", name, priority=True)
            for i, name in enumerate(ROUTES.values(), 1)
        ],
        *[
            Binding("ctrl+" + k, a, a, priority=True)
            for k, a in {
                "b": "sidebar",
                "k": "command",
                "t": "terminal",
                "y": "cycle",
                "q": "quit",
            }.items()
        ],
        ("escape", "terminal", "Terminal"),
        ("ctrl+r", "refresh_data", "Refresh"),
    ]
    CSS = """
    Screen { background: #0b0e15; color: #e8ebf7; }
    #top { height: 3; background: #141925; padding: 1 1; }
    Button, Button:focus, Button.-active { height: 1; min-width: 3; width: auto; padding: 0 1; border: none; background: transparent; color: #ced3e4; }
    Button:hover { background: #343e54; color: white; }
    #menu { width: 12; background: #91ffcd; color: #0a1721; text-style: bold; }
    #context { width: 1fr; padding: 0 1; height: 1; }

    #sidebar { width: 34; background: #121723; padding: 0 1; }
    #sidehead { height: 3; padding: 1 0; }
    #sidehead Static { width: 1fr; text-style: bold; }
    #apps { height: 3; }
    #apps Button { width: 1fr; min-width: 1; padding: 0; margin-right: 1; color: #090e18; text-style: bold; }
    #apps Button:hover { background: white; }
    ContentSwitcher { height: 1fr; }
    #search, .entry, #command { margin-bottom: 1; }
    Input, Input:focus { height: 1; border:none; padding: 0 1; background:#252d40; }
    Input > .input--placeholder { color:#aab6ce; }
    OptionList, OptionList:focus { background: transparent; border: none; padding: 0; scrollbar-size: 1 1; }
    OptionList > .option-list--option { padding: 0; }
    OptionList > .option-list--option-highlighted { background: #303a52; color: white; }
    OptionList > .option-list--option-disabled { color: #919cb6; text-style: bold; }
    #info { height: 7; max-height: 7; background: #1e2637; padding: 1; }
    #main { width: 1fr; padding: 0 2; }
    #strip { height: 3; padding: 1 0; }
    #strip Static { width: 1fr; }
    #strip Button { margin-right: 1; }
    Button.active { background:#293448; color: #91ffcd; }
    Console { height: 1fr; width: 1fr; }
    #repl, #command { display: none; }
    #footer { height: 3; padding: 0 2; background: #111520; color: #acb6cd; }
    #orbit { width: 12; }
    #pet { width: 12; height: 2; }

    #hint, #orbit { margin-top: 1; }
    Screen.small #pet { display:none; }
    Screen.small #hint { margin-top:0; }
    #music Button, #utils Button { background:#30384a; margin:1 1 1 0; }
    #music Button:hover, #utils Button:hover { background:#475571; }
    #transport { height:3; }
    #playing, #colors { margin-bottom:1; }
    #sound { max-width: 20; }
    #main.narrow #sound, #main.narrow #state { display:none; }
    Screen.small #sound, Screen.small #state {display:none;}

    #palette { width: 16; }
    #hint { width: 1fr; height:1; }
    VerticalScroll { scrollbar-size: 1 1; }
    Screen.small #top, Screen.small #footer, Screen.small #strip { height:1; padding:0; }
    Screen.small #main { padding:0 1; }
    Screen.small #orbit {display:none;}
    Screen.mono { background:#090909; }
    Screen.mono #top, Screen.mono #sidebar, Screen.mono #footer { background:#191919; }
    Screen.mono Input, Screen.mono Button.active, Screen.mono #info { background:#323232; color:white; }
    Screen.ember {background:#180f0e;}
    Screen.ember #top, Screen.ember #sidebar, Screen.ember #footer {background:#281c1c;}
    Screen.ember Input, Screen.ember Button.active, Screen.ember #info {background:#402927; color:#ffe1b7;}
    """

    def __init__(self, no_motion=False):
        super().__init__()
        self.still = no_motion
        self.frame = 0
        self.busy = False
        self.palette = "Aurora"
        self.requests = {}
        self.folder = str(Path.cwd())
        self.env = os.environ.get("VIRTUAL_ENV") or os.environ.get("CONDA_PREFIX", "")
        self.status = "0"
        self.sidebar_open = False
        self.session = "pty"
        self.generation = 0
        self.player = Player()
        self.pet_visible = True
        self.deadline = None

    @property
    def accent(self):
        return THEMES[self.palette][0 if self.palette == "Aurora" else 3]

    @property
    def input_color(self):
        return {"Aurora": "#1b2b36", "Mono": "#282828", "Ember": "#44281c"}[
            self.palette
        ]

    def compose(self):
        with Horizontal(id="top"):
            yield Button("≡  PULSE", id="menu", tooltip="Toggle library  Ctrl+B")
            yield Static(id="context", markup=False)
            yield Button("Aurora", id="palette")
        with Horizontal():
            with Vertical(id="sidebar"):
                with Horizontal(id="sidehead"):
                    yield Static("Tool library", id="side-title")
                    yield Button("×", id="close")
                with Horizontal(id="apps"):
                    for key, (mark, label) in APPS.items():
                        yield Button(mark, id="nav-" + key, tooltip=label)
                with ContentSwitcher(initial="library", id="panes"):
                    with Vertical(id="library"):
                        yield Input(id="search", placeholder="Search tools…")
                        yield OptionList(id="items")
                        with VerticalScroll(id="info"):
                            yield Static(id="catalog", markup=False)
                    with VerticalScroll(id="music"):
                        yield Static("Local track or radio stream\n")
                        yield Input(placeholder="~/Music/… or https://…", id="source")
                        with Horizontal(id="transport"):
                            yield Button("Play", id="play")
                            yield Button("Pause", id="pause")
                            yield Button("Stop", id="stop")
                        yield Static("No audio playing", id="playing", markup=False)
                        yield Static(
                            "Use a direct stream URL. Radio requires mpv or ffplay. Local files also work with afplay on macOS."
                        )
                    with VerticalScroll(id="utils"):
                        yield Static("Palette  /  HEX\n")
                        yield Input("#51e2ce", id="hex")
                        yield Static(swatches("#51e2ce"), id="colors")
                        yield Static("Focus session")
                        yield Button("Start 25 min", id="focus-clock")
                        yield Static("UUID v4")
                        yield Button("Generate", id="generate")
                        yield Input(id="uuid-value", placeholder="Generated ID")
                        yield Button("Hide Pip", id="toggle-pet")
                    with VerticalScroll(id="home"):
                        yield Static(id="summary", markup=False)
                    with VerticalScroll(id="system"):
                        yield Static(id="health", markup=False)
                    for is_file in (True, False):
                        with Vertical(id="files" if is_file else "dataset"):
                            yield Input(
                                "." if is_file else "",
                                id="root" if is_file else "path",
                                classes="entry",
                                placeholder="Directory" if is_file else "JSONL file",
                            )
                            yield Input(
                                id="glob" if is_file else "keys",
                                classes="entry",
                                placeholder="*.py or blank for a tree"
                                if is_file
                                else "Required keys, comma separated",
                            )
                            with VerticalScroll():
                                yield Static(
                                    "Enter to run",
                                    id="matches" if is_file else "result",
                                    markup=False,
                                )
            with Vertical(id="main"):
                with Horizontal(id="strip"):
                    yield Button("›  Shell", id="shell", classes="active")
                    yield Button("◇  Python", id="python")
                    yield Static(id="state")
                    yield Button("♫  Music", id="sound")
                    yield Button("Tools  ^B", id="tools")
                yield Console(id="pty", markup=False)
                yield Console(id="repl", markup=False)
                yield Input(
                    id="command",
                    placeholder="/files  /jsonl  /library  /health  /music  /utils  /pet",
                )
        with Horizontal(id="footer"):
            yield Static(
                " ^K Commands    F5 Library    F7 Quick tools    ^Y Theme    ^Q Quit",
                id="hint",
            )
            yield Static(id="orbit")
            yield Static(id="pet")

    def on_mount(self):
        self.query_one("#sidebar").display = False
        self.set_palette(self.palette)
        self.tick_brand()
        self.set_interval(0.5, self.tick_status)
        if self.still:
            self.animation_level = "none"
        else:
            self.set_interval(0.06, self.tick_brand)
        self.action_refresh_data()
        self.action_terminal()

    def on_resize(self, event):
        self.fit_tabs()
        self.screen.set_class(event.size.width < 76 or event.size.height < 23, "small")
        if self.query("#context"):
            self.header()
        if self.query("#sidebar") and self.sidebar_open:
            self.query_one("#sidebar").styles.width = self.side_width()

    def tick_brand(self):
        if not self.query("#orbit"):
            return
        line = Text()
        for i in range(10):
            level = round(
                3.5
                + 3.5
                * sin(i * 0.33 - self.frame * 0.17)
                * cos(i * 0.14 + self.frame * 0.045)
            )
            line.append("▁▂▃▄▅▆▇█"[level], style=THEMES[self.palette][i % 4])
        self.query_one("#orbit", Static).update(line)
        if self.frame % 4 == 0:
            self.draw_pet()
        self.frame += 1
        if self.busy:
            self.query_one("#state", Static).update(
                Text("  " + "|/-\\"[self.frame % 4] + "  Running", style=self.accent)
            )
        if self.frame <= 26 and self.frame % 2 == 0 and not self.still:
            self.query_one("#pty", Console).paint()

    def draw_pet(self):
        playing = self.player.process is not None and not self.player.paused
        pose = kitten(0 if self.still else self.frame, playing, self.busy)
        self.query_one("#pet", Static).update(Text(pose, style=self.accent))

    def toggle_pet(self):
        self.pet_visible = not self.pet_visible
        self.query_one("#pet").styles.visibility = (
            "visible" if self.pet_visible else "hidden"
        )
        self.query_one("#toggle-pet", Button).label = (
            "Hide Pip" if self.pet_visible else "Show Pip"
        )

    def on_unmount(self):
        self.player.stop()

    def tick_status(self):
        if message := self.player.finished():
            self.audio_status(message)
        if self.deadline is not None:
            seconds = max(0, int(self.deadline - time.monotonic() + 0.999))
            if not seconds:
                self.notify("Focus session complete")
                self.deadline = None
            self.query_one("#focus-clock", Button).label = (
                f"Cancel   {seconds // 60:02}:{seconds % 60:02}"
                if seconds
                else "Start 25 min"
            )

    def audio_status(self, message):
        active = self.player.process is not None
        title = ("Ⅱ  " if self.player.paused else "♫  ") + self.player.label
        self.query_one("#sound", Button).label = Text(
            title if active else "♫  Music", no_wrap=True, overflow="ellipsis"
        )
        self.query_one("#pause", Button).label = (
            "Resume" if self.player.paused else "Pause"
        )
        self.query_one("#playing", Static).update(
            message or (title if active else "Stopped")
        )
        self.draw_pet()

    def audio_action(self, key):
        try:
            if key == "play":
                self.player.play(self.query_one("#source", Input).value, self.folder)
            elif key == "pause":
                self.player.toggle()
            else:
                self.player.stop()
        except (ValueError, OSError, RuntimeError) as exc:
            self.audio_status(
                str(exc)
                if isinstance(exc, ValueError)
                else "Unable to open audio source or player."
            )
        else:
            self.audio_status("")

    def welcome(self, width):
        if width < 38:
            return []
        lines = orbit(self.frame, self.palette).split("\n")
        for line in lines:
            line.plain = line.plain.translate(str.maketrans(" .:-=+*#", "  ░░▒▒▓█"))
        title = Text("Pulse", style="bold white")
        title.append("  /  Dev Toolkit", style=self.accent)
        lines.extend(
            [Text(""), title, Text("Ctrl+B  Library     Ctrl+K  Commands", style=MUTED)]
        )
        for row in lines:
            row.pad_left((width - row.cell_len) // 2)
        return lines

    def context_changed(self, status, folder, env):
        self.busy = False
        self.status, self.folder, self.env = status, folder, env
        self.header()

    def header(self):
        home = str(Path.home())
        path = self.folder
        if path.startswith(home + "/") or path == home:
            path = "~" + path[len(home) :]
        label = Text()
        if self.env:
            label.append(
                " " + Path(self.env).name + " ",
                style="bold #0c111b on " + THEMES[self.palette][2],
            )
        available = max(6, self.size.width - 34 - label.cell_len)
        if len(path) > available:
            path = "…" + path[-(available - 1) :]
        label.append("  " + path, style="bold #f2f5ff")
        self.query_one("#context", Static).update(label)
        self.query_one("#state", Static).update(
            Text(
                "  ●  " + ("Ready" if self.status == "0" else "Exit " + self.status),
                style=self.accent if self.status == "0" else "#ff9988",
            )
        )

    def side_width(self):
        return min(36, max(17, self.size.width - 34))

    def slide(self, token, step):
        if self.generation != token or not self.query("#sidebar"):
            return
        side = self.query_one("#sidebar")
        ratio = 1 - (1 - step / 8) ** 3
        if not self.sidebar_open:
            ratio = 1 - ratio
        side.styles.offset = (-round(self.side_width() * (1 - ratio)), 0)
        if step < 8:
            self.set_timer(0.02, lambda: self.slide(token, step + 1))
        elif not self.sidebar_open:
            side.display = False

    def fit_tabs(self):
        if self.query("#main"):
            width = self.size.width - (self.side_width() if self.sidebar_open else 0)
            self.query_one("#main").set_class(width < 65, "narrow")

    def action_sidebar(self):
        self.sidebar_open = not self.sidebar_open
        self.fit_tabs()
        self.generation += 1
        side = self.query_one("#sidebar")
        side.styles.width = self.side_width()
        side.display = True
        self.slide(self.generation, 8 if self.still else 0)
        if not self.sidebar_open:
            self.query_one("#" + self.session).focus()

    def action_panel(self, panel):
        self.hide_command()
        if not self.sidebar_open:
            self.action_sidebar()
        self.query_one("#panes", ContentSwitcher).current = panel
        self.query_one("#side-title", Static).update(APPS[panel][1])
        target = {
            "music": "source",
            "utils": "hex",
            "files": "root",
            "dataset": "path",
            "library": "search",
        }.get(panel, panel)
        self.call_after_refresh(self.query_one("#" + target).focus)

    def action_terminal(self, python=False):
        self.hide_command()
        self.session = "repl" if python else "pty"
        for key, button in (("repl", "python"), ("pty", "shell")):
            self.query_one("#" + key).display = key == self.session
            self.query_one("#" + button).set_class(key == self.session, "active")
        console = self.query_one("#" + self.session, Console)
        console.focus()
        self.call_after_refresh(console.paint)

    def action_command(self):
        cmd = self.query_one("#command", Input)
        cmd.display = True
        cmd.value = ""
        cmd.focus()

    def hide_command(self):
        self.query_one("#command").display = False

    def action_cycle(self):
        names = list(THEMES)
        self.set_palette(names[(names.index(self.palette) + 1) % len(names)])

    def set_palette(self, name):
        self.palette = name
        for key in THEMES:
            self.screen.set_class(key == name, key.lower())
        self.query_one("#palette", Button).label = name + "  ▾"
        self.query_one("#menu").styles.background = self.accent
        for i, key in enumerate(APPS):
            self.query_one("#nav-" + key).styles.background = THEMES[name][i % 4]
        self.header()
        self.draw_pet()
        self.filter_tools(self.query_one("#search", Input).value)
        self.query_one("#" + self.session, Console).paint()

    def filter_tools(self, query):
        items = self.query_one("#items", OptionList)
        items.set_options(list(options(query, self.palette)))
        self.query_one("#info").display = not items.option_count
        items.highlighted = next(
            (i for i, option in enumerate(items.options) if option.id), None
        )
        if not items.option_count:
            self.query_one("#catalog", Static).update("No matching tools")

    def on_option_list_option_selected(self, event):
        key = event.option.id
        if not key:
            return
        name = key[3:]
        self.query_one("#catalog", Static).update(catalog(name))
        self.query_one("#info").display = True
        self.query_one("#info").scroll_home(animate=False)

    def on_input_changed(self, event: Input.Changed):
        if event.input.id == "search":
            self.filter_tools(event.value)
        elif event.input.id == "hex":
            try:
                content = swatches(event.value)
            except ValueError as exc:
                content = Text(str(exc))
            self.query_one("#colors", Static).update(content)

    def on_button_pressed(self, event):
        key = event.button.id
        if key == "sound":
            self.action_panel("music")
        elif key in ("play", "pause", "stop"):
            self.audio_action(key)
        elif key == "toggle-pet":
            self.toggle_pet()
        elif key == "generate":
            field = self.query_one("#uuid-value", Input)
            field.value = str(uuid.uuid4())
            field.focus()
            field.action_select_all()
        elif key == "focus-clock":
            self.deadline = time.monotonic() + 1500 if self.deadline is None else None
            event.button.label = "Cancel   25:00" if self.deadline else "Start 25 min"
        elif key in ("tools", "menu", "close"):
            self.action_sidebar()
            self.query_one("#" + self.session).focus()
        elif key == "palette":
            self.action_cycle()
            self.query_one("#" + self.session).focus()
        elif key.startswith("nav-"):
            self.action_panel(key[4:])
        else:
            self.action_terminal(key == "python")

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
            self.query_one("#items").focus()
            return
        if event.input.id == "source":
            self.audio_action("play")
            return
        if event.input.id in ("uuid-value", "hex"):
            return
        if event.input.id == "command":
            name = event.value.strip().lower().removeprefix("/")
            if name == "pet":
                self.toggle_pet()
                self.action_terminal(self.session == "repl")
                return
            if name in ("shell", "python", "theme") or name.startswith("theme "):
                self.hide_command()
                self.query_one("#" + self.session).focus()
                if name == "theme":
                    self.action_cycle()
                elif name.startswith("theme "):
                    theme = name[6:].strip().title()
                    if theme in THEMES:
                        self.set_palette(theme)
                    else:
                        self.notify("Choose mono, aurora or ember")
                else:
                    if name == "shell" and self.session == "pty":
                        self.query_one("#pty").focus()
                    else:
                        self.action_terminal(name == "python")
                return
            if name not in ROUTES:
                event.input.value = ""
                event.input.placeholder = "Try /home, /files, /jsonl or /health"
                return
            event.input.value = ""
            event.input.placeholder = (
                "/home  /files  /jsonl  /health  /library  /music  /utils  /pet"
            )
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
