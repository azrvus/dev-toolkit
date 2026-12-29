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
