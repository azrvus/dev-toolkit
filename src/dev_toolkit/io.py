"""Utilities for safe file operations, JSON processing, and directory management."""

import json
from pathlib import Path
from typing import Any


def ensure_dir(dir_path: str | Path) -> Path:
    """Ensure a directory exists, creating missing parent folders if needed."""
    path = Path(dir_path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_json(file_path: str | Path) -> Any:
    """Load any JSON value, including arrays, scalars and null."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Target JSON file does not exist: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(
    file_path: str | Path,
    data: Any,
    indent: int = 2,
    overwrite: bool = True,
) -> Path:
    """Write data to a JSON file, creating parent directories as necessary."""
    path = Path(file_path)
    if path.exists() and not overwrite:
        raise FileExistsError(
            f"File already exists and overwrite is set to False: {path}"
        )

    serialized = json.dumps(data, indent=indent)
    ensure_dir(path.parent)
    with path.open("w" if overwrite else "x", encoding="utf-8") as f:
        f.write(serialized)
    return path
