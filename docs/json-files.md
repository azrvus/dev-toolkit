# Reading and writing JSON files

The file helpers use the standard library and accept strings or `Path` objects.
`write_json` creates missing parent directories and returns the destination path.
`read_json` accepts every JSON top-level type, including arrays, scalars and null.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from dev_toolkit.io import read_json, write_json

with TemporaryDirectory() as folder:
    path = Path(folder) / "reports" / "values.json"
    assert write_json(path, [1, "café", None], overwrite=False) == path
    assert read_json(path) == [1, "café", None]
    try:
        write_json(path, {"replacement": True}, overwrite=False)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Existing file should not be overwritten")
    assert read_json(path) == [1, "café", None]
```

## Write flow

```text
Check overwrite policy
        │
Serialize complete JSON ── failure ──► Existing file stays unchanged
        │
Create missing parents
        │
Open destination
  ├── overwrite=True  ──► Open for replacement
  └── overwrite=False ──► Exclusive create; fail if another writer got there first
        │
Write UTF-8 text and close
```

Serialization completes before any destination is opened or parents created.
Unsupported values or circular references therefore do not truncate an existing
file or leave an empty new file. This requires holding the serialized JSON text
in memory.

With `overwrite=False`, an existing path raises `FileExistsError`; exclusive
creation also handles a destination created after the initial existence check.
This prevents replacing another writer's file, but is not a multi-writer merge
or locking protocol.

With `overwrite=True`, the write is **not atomic**: an I/O failure after opening
can leave partial output. It follows the normal `Path.open` symlink semantics.
Use a temporary sibling and a replacement strategy if atomic replacement is
required; `ConfigManager.save` implements that pattern for configuration objects
(see [configuration](configuration.md)). Neither helper promises power-loss
durability.

Missing inputs raise `FileNotFoundError`; malformed JSON raises
`json.JSONDecodeError`. Reading valid `null` returns Python `None`, rather than
indicating a missing file. Indentation defaults to two spaces and can be changed
with `write_json(path, value, indent=4)`.
