# Configuration loading and safe saves

`ConfigManager` combines defaults, a JSON object and optional environment
variables. No provider or network access is involved.

```text
Defaults ──► JSON file ──► Prefixed environment ──► Active configuration
              overrides        overrides
```

```python
from dev_toolkit.config import ConfigManager

original = {"database": {"hosts": ["localhost"]}, "port": 8080}
config = ConfigManager(defaults=original)
original["database"]["hosts"].append("outside-change")
assert config.get("database") == {"hosts": ["localhost"]}

snapshot = config.to_dict()
snapshot["database"]["hosts"].clear()
assert config.get("database") == {"hosts": ["localhost"]}
```

Defaults and `to_dict()` snapshots are deep copies. `get()` still returns the
stored value directly, and `set()` stores the supplied value directly; use a
snapshot when you need isolation from nested mutations.

## Loading

```python
config = ConfigManager(
    defaults={"port": 8080, "debug": False},
    config_path="settings.json",
    env_prefix="APP",
)
```

File values override defaults at the top level; nested dictionaries are replaced,
not recursively merged. A missing file is optional and leaves defaults intact.
An existing file must contain a JSON object. Arrays, scalar values and `null`
raise `TypeError`; malformed JSON raises `json.JSONDecodeError`. Invalid content
does not partially update existing configuration.

`APP_PORT=9000` overrides `port` with the integer `9000`. Environment values are
parsed as JSON when possible (including lists, objects, booleans and `null`),
otherwise retained as strings. Environment loading is a snapshot at construction
or an explicit `load_env()` call, not a live subscription.

## Saving

`config.save("settings.json")` serializes before changing the destination,
writes a temporary sibling file, closes it, then replaces the destination.

```text
Serialize ──► Temporary sibling ──► Close ──► Replace destination
  failure: original unchanged        failure: temporary file cleaned up
```

Parent directories are created as needed. Serialization errors or failed
replacement leave an existing destination intact; temporary files are cleaned
up. This avoids truncating a valid config on serialization failure. It does not
promise power-loss durability, interprocess locking or concurrent-edit merging.

Replacement installs the temporary file's permissions rather than preserving
an existing file's metadata. A destination symlink is replaced, rather than
writing through to its referent. Review these semantics before saving over
shared configuration paths. Only save JSON-serializable values.

For standalone arrays, scalars or objects, see the [JSON file helpers](json-files.md)
and their explicit overwrite and failure semantics.
