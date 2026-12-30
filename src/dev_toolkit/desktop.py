"""Optional desktop helpers. No user-entered strings are evaluated here."""

import inspect
import os
import sys
from pathlib import Path

from rich.text import Text

import dev_toolkit as toolkit

THEMES = {
    "Mono": ("#757575", "#aaaaaa", "#dddddd", "#ffffff"),
    "Aurora": ("#51e2ce", "#6eaaff", "#b194ff", "#ff96c9"),
    "Ember": ("#ab6962", "#ef876d", "#ffb867", "#ffe1b7"),
}


def catalog(query):
    """Find public functions or classes and show their real signatures."""
    query = query.strip().casefold().removeprefix("dt.")
    result = Text()
    for name in sorted(toolkit.__all__, key=str.casefold):
        if query not in name.casefold():
            continue
        value = getattr(toolkit, name)
        if not callable(value):
            continue
        try:
            signature = str(inspect.signature(value))
        except (TypeError, ValueError):
            signature = ""
        result.append(f"dt.{name}", style="bold")
        result.append(signature + "\n", style="#b8b8b8")
        doc = inspect.getdoc(value)
        if doc:
            result.append(doc.splitlines()[0] + "\n")
        result.append("\n")
    return result if result.plain else Text("No matching tools. Try slugify or json.")


def terminal_command(python=False):
    if python:
        return [
            sys.executable,
            "-i",
            "-c",
            (
                f"import sys; sys.path.insert(0, {str(Path(toolkit.__file__).resolve().parents[1])!r}); "
                "import dev_toolkit as dt; print('Dev Toolkit loaded as dt. Try dt.slugify(\"Hello World\").')"
            ),
        ]
    if os.name == "nt":
        return [os.environ.get("COMSPEC", "cmd.exe")]
    shell = os.environ.get("SHELL", "")
    return [shell if Path(shell).is_absolute() else "/bin/sh", "-i"]


def kitten(frame, playing, busy):
    """Pip blinks, follows commands and bobs to music."""
    eyes = "-.-" if frame % 66 >= 62 else ">.<" if busy else "o.o"
    note = ("♫", "♪")[frame // 5 % 2] if playing else " "
    shift = " " if playing and frame // 5 % 2 else ""
    tail = ("~", "∿", "⌁", "∿")[frame // 8 % 4]
    return f"{shift}{note} /\\_/\\\n{shift} ({eyes}) {tail}"


def swatches(value):
    from colorsys import rgb_to_hls

    value = value.strip().removeprefix("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if len(value) != 6 or any(c not in "abcdefABCDEF0123456789" for c in value):
        raise ValueError("Enter #RGB or #RRGGBB")
    rgb = tuple(bytes.fromhex(value))
    h, l, s = rgb_to_hls(*(c / 255 for c in rgb))
    result = Text()
    for tint in (-0.5, -0.25, 0, 0.25, 0.5):
        color = "#" + "".join(
            f"{round(c * (1 - abs(tint)) + 255 * max(tint, 0)):02x}" for c in rgb
        )
        result.append("      ", style="on " + color)
    result.append(
        f"\n\n#{value.upper()}\nrgb{rgb}\nhsl({round(h * 360) % 360} {round(s * 100)}% {round(l * 100)}%)"
    )
    return result
