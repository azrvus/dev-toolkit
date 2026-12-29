"""POSIX terminal sessions owned by Pulse's event loop."""

import asyncio
import os
import subprocess
import sys
from functools import lru_cache

import pyte
from rich.style import Style
from rich.text import Text
from textual import events
from textual.widgets import Static

from .desktop import terminal_command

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
            self.process = subprocess.Popen(
                [
                    sys.executable,
                    "-IS",
                    "-c",
                    _CHILD,
                    *terminal_command(self.id == "repl"),
                ],
                stdin=slave,
                stdout=slave,
                stderr=slave,
                start_new_session=True,
                env={**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"},
            )
        except OSError as exc:
            os.close(master)
            self.update(f"Cannot open terminal: {exc}")
            return
        finally:
            os.close(slave)
        self.fd = master
        self.pending = bytearray()
        self.emulator = pyte.HistoryScreen(cols, rows, history=1500)
        self.emulator.write_process_input = self.send
        self.stream = pyte.ByteStream(self.emulator)
        self.loop = asyncio.get_running_loop()
        self.loop.add_reader(master, self.receive)
        self.paint()

    def dimensions(self):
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
        for y in range(screen.lines):
            if y:
                body.append("\n")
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
                    body.append("".join(run), previous)
                    run.clear()
                run.append(ch.data)
                previous = style
            if run:
                body.append("".join(run), previous)
        self.update(body)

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
        try:
            self.process.wait(timeout=0.15)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def on_unmount(self):
        self.close_session()
