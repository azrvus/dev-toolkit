"""POSIX terminal sessions owned by Pulse's event loop."""

import asyncio
import os
import subprocess
import sys
from functools import lru_cache
from tempfile import TemporaryDirectory

import pyte
from rich.style import Style
from rich.text import Text
from textual import events
from textual.widgets import Static

from .prompt import command

# Run after setsid in a fresh interpreter. Avoid preexec_fn in the threaded UI.
_CHILD = """import os,sys,fcntl,termios
fcntl.ioctl(0,termios.TIOCSCTTY,0)
os.execvp(sys.argv[1],sys.argv[1:])
"""
KEYS = {
    "enter": "\r",
    "tab": "\t",
    "backspace": "\x7f",
    "escape": "\x1b",
    "up": "\x1b[A",
    "down": "\x1b[B",
    "right": "\x1b[C",
    "left": "\x1b[D",
    "delete": "\x1b[3~",
    "home": "\x1b[H",
    "end": "\x1b[F",
    "insert": "\x1b[2~",
    "pageup": "\x1b[5~",
    "pagedown": "\x1b[6~",
    "shift+tab": "\x1b[Z",
}


def key_sequence(event, application):
    key = event.key
    if key in KEYS:
        seq = KEYS[key]
        return (
            seq.replace("[", "O")
            if application and key in ("up", "down", "left", "right", "home", "end")
            else seq
        )
    if key.startswith("ctrl+") and len(key) == 6:
        return chr(ord(key[-1].upper()) & 31)
    if key.startswith("alt+") and len(key) == 5:
        return "\x1b" + key[-1]
    return event.character or ""


def color(value):
    if value == "default":
        return None
    if len(value) == 6 and all(c in "0123456789abcdefABCDEF" for c in value):
        return "#" + value
    name = value.replace("bright", "bright_").replace("brown", "yellow")
    return name if name in ANSI else None


ANSI = {
    prefix + c
    for prefix in ("", "bright_")
    for c in ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
}


@lru_cache(maxsize=2048)
def cell_style(fg, bg, bold, italics, underscore, strike, reverse):
    return Style(
        color=color(fg),
        bgcolor=color(bg),
        bold=bold,
        italic=italics,
        underline=underscore,
        strike=strike,
        reverse=reverse,
    )


class Console(Static, can_focus=True):
    sweep = 0
    fd = None
    process = None

    def start(self):
        if self.fd is not None or not self.size.area:
            return
        if os.name != "posix":
            self.update("Embedded terminals require macOS or Linux.")
            return
        import termios

        try:
            master, slave = os.openpty()
        except OSError as exc:
            self.update(f"Cannot allocate terminal: {exc}")
            return
        try:
            rows, cols = self.dimensions()
            termios.tcsetwinsize(slave, (rows, cols))
            os.set_blocking(master, False)
            self.startup = TemporaryDirectory(prefix="pulse-")
            args, env = command(self.startup.name, self.id == "repl")
            self.process = subprocess.Popen(
                [
                    sys.executable,
                    "-IS",
                    "-c",
                    _CHILD,
                    *args,
                ],
                stdin=slave,
                stdout=slave,
                stderr=slave,
                start_new_session=True,
                env=env,
            )
        except OSError as exc:
            os.close(master)
            if hasattr(self, "startup"):
                self.startup.cleanup()
            self.update(f"Cannot open terminal: {exc}")
            return
        finally:
            os.close(slave)
        self.context_supported = False
        self.fd = master
        self.pending = bytearray()
        self.emulator = pyte.HistoryScreen(cols, rows, history=1500)
        self.emulator.write_process_input = self.send
        self.emulator.set_title = self.title_changed
        self.stream = pyte.ByteStream(self.emulator)
        self.loop = asyncio.get_running_loop()
        self.loop.add_reader(master, self.receive)
        self.paint()

    def title_changed(self, title):
        fields = title.split("\x1f")
        if len(fields) == 4 and fields[0] == "PULSE" and fields[1].isdigit():
            self.context_supported = True
            self.app.context_changed(*fields[1:])

    def dimensions(self):
        if self.size.height >= 6 and self.size.width >= 16:
            return self.size.height - 2, self.size.width - 4
        return max(1, self.size.height), max(2, self.size.width)

    def on_resize(self):
        if not self.size.area or not self.display:
            return
        if self.fd is None:
            if self.process is None:
                self.start()
            return
        import termios

        rows, cols = self.dimensions()
        self.emulator.resize(lines=rows, columns=cols)
        try:
            termios.tcsetwinsize(self.fd, (rows, cols))
        except OSError:
            self.close_session()
        self.paint()

    def receive(self):
        try:
            data = os.read(self.fd, 16384)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self.close_session()
            self.update("Session ended. Press Enter to start again.")
            return
        self.stream.feed(data)
        if not getattr(self, "scheduled", False):
            self.scheduled = True
            self.set_timer(0.033, self.paint)

    def paint(self):
        self.scheduled = False
        if self.fd is None or not self.display:
            return
        screen = self.emulator
        body = Text(no_wrap=True, overflow="crop")
        rows = []
        for y in range(screen.lines):
            row = Text(no_wrap=True, overflow="crop")
            line = screen.buffer[y]
            run = []
            previous = None
            for x in range(screen.columns):
                ch = line[x]
                if not ch.data:
                    continue
                cursor = (
                    self.has_focus
                    and not screen.cursor.hidden
                    and (x, y)
                    == (min(screen.columns - 1, screen.cursor.x), screen.cursor.y)
                )
                style = cell_style(
                    ch.fg,
                    ch.bg,
                    ch.bold,
                    ch.italics,
                    ch.underscore,
                    ch.strikethrough,
                    ch.reverse != cursor,
                )
                if previous != style and run:
                    row.append("".join(run), previous)
                    run.clear()
                run.append(ch.data)
                previous = style
            if run:
                row.append("".join(run), previous)
            rows.append(row)
        # Keep native line editing and terminal modes. Only rearrange display rows.
        cy = min(screen.cursor.y, screen.lines - 1)
        visible = max([cy] + [i for i, line in enumerate(rows) if line.plain.strip()])
        prefix = (">>> ", "... ") if self.id == "repl" else ("❯ ",)
        start = cy
        while (
            start
            and not rows[start].plain.startswith(prefix)
            and rows[start - 1].plain[-1:].strip()
        ):
            start -= 1
        pinned = (
            visible == cy
            and rows[start].plain.startswith(prefix)
            and screen.history.position == screen.history.size
        )
        if pinned:
            active = rows[start : cy + 1]
            rows = (
                rows[:start] + [Text("") for _ in range(screen.lines - cy - 1)] + active
            )
            if start == 0 and self.id == "pty" and screen.lines >= 13:
                art = self.app.welcome(screen.columns)
                top = (screen.lines - len(active) - len(art)) // 2
                if top > 0:
                    rows[top : top + len(art)] = art
            if start and screen.lines > cy + 1:
                space = screen.lines - cy - 1
                transcript = []
                for line in rows[:start]:
                    if transcript and space and line.plain.startswith(prefix):
                        transcript.append(Text(""))
                        space -= 1
                    transcript.append(line)
                rows = transcript + [Text("")] * space + active
            for line in active:
                line.stylize("on " + self.app.input_color)
        last = next(
            (
                line
                for line in reversed(rows[:start] if pinned else rows)
                if line.plain.startswith(prefix)
            ),
            None,
        )
        for i, line in enumerate(rows):
            if i:
                body.append("\n")
            if line.plain.startswith(prefix):
                line.stylize("bold " + self.app.accent, 0, 2)
                if not pinned or i < screen.lines - len(active):
                    line.stylize("bold " + self.app.accent, 2, len(line.plain.rstrip()))
                    line.stylize(
                        "on " + self.app.input_color, 0, len(line.plain.rstrip())
                    )
            if self.sweep and line is last:
                end = round(len(line.plain.rstrip()) * (9 - self.sweep) / 8)
                line.stylize("bold #10131c on " + self.app.accent, max(0, end - 4), end)
            framed = pinned and screen.lines + 2 == self.size.height
            if framed and i >= screen.lines - len(active):
                edge = self.app.accent if self.has_focus else "#778195"
                rule = "─" * (screen.columns + 2)
                if i == screen.lines - len(active):
                    body.append("╭" + rule + "╮\n", edge)
                body.append("│ ", edge)
                body.append(line)
                body.append(" │", edge)
                if i == screen.lines - 1:
                    body.append("\n╰" + rule + "╯", edge)
            else:
                body.append(line)
        self.update(body)

    def advance(self):
        self.sweep -= 1
        self.paint()
        if self.sweep:
            self.set_timer(0.025, self.advance)

    def on_focus(self):
        self.paint()

    def on_blur(self):
        self.paint()

    def send(self, text):
        if self.fd is not None and text:
            self.pending.extend(text.encode())
            self.flush_input()

    def flush_input(self):
        try:
            del self.pending[: os.write(self.fd, self.pending)]
        except BlockingIOError:
            pass
        except OSError:
            self.close_session()
            return
        if self.pending:
            self.loop.add_writer(self.fd, self.flush_input)
        else:
            self.loop.remove_writer(self.fd)

    def on_key(self, event: events.Key):
        event.stop()
        event.prevent_default()
        if self.fd is None:
            if event.key == "enter":
                self.start()
            return
        if event.key in ("shift+pageup", "shift+pagedown"):
            self.scroll_history(event.key.endswith("up"))
            return
        if event.key == "enter" and not self.app.still and not self.sweep:
            self.sweep = 8
            self.set_timer(0.04, self.advance)
        if event.key == "enter" and self.context_supported:
            self.app.busy = True
            self.app.query_one("#state", Static).update("  Running")
        self.send(key_sequence(event, 32 in self.emulator.mode))

    def on_paste(self, event: events.Paste):
        event.stop()
        if self.fd is not None:
            text = event.text
            if 2004 << 5 in self.emulator.mode:
                text = "\x1b[200~" + text + "\x1b[201~"
            self.send(text)

    def scroll_history(self, up):
        if self.fd is not None:
            (self.emulator.prev_page if up else self.emulator.next_page)()
            self.paint()

    def on_mouse_scroll_up(self):
        self.scroll_history(True)

    def on_mouse_scroll_down(self):
        self.scroll_history(False)

    def close_session(self):
        if self.fd is None:
            return
        self.loop.remove_reader(self.fd)
        self.loop.remove_writer(self.fd)
        os.close(self.fd)
        self.fd = None
        if self.id == "pty" and self.app.query("#state"):
            self.app.busy = False
            self.app.query_one("#state", Static).update("  Session ended")
        self.startup.cleanup()
        try:
            self.process.wait(timeout=0.15)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def on_unmount(self):
        self.close_session()
