# Filesystem searches and tree previews

These helpers use only the Python standard library. Paths may be strings or
`pathlib.Path` objects.

## Find project files

```python
from dev_toolkit.path_utils import find_files

for path in find_files("project", patterns=("*.py", "*.toml")):
    print(path)
```

`find_files` yields matching file paths lazily. It prunes `.git`, `__pycache__`
and `.venv` directories before entering them. Exclusions match directory names
inside the selected root; an ancestor with an excluded name does not hide the
entire project. File ordering follows the filesystem and is not guaranteed.
Use `sorted(find_files(...))` when deterministic ordering matters.

Customize exclusions or explicitly disable them:

```python
find_files("project", exclude_dirs=("node_modules", ".git"))
find_files("project", exclude_dirs=())
```

Directory symlinks are not traversed. Matching symlinks to regular files can
still be returned; filter with `not path.is_symlink()` if you only want ordinary
files. Exclusions are traversal preferences, not an access-control boundary.

## Preview a directory

Given this project, including an ignored `.git` directory:

```text
project/
├── .git/
├── src/
│   └── app.py
└── pyproject.toml
```

```python
from dev_toolkit.path_utils import get_tree

print(get_tree("project", max_depth=2))
```

Output:

```text
project/
├── src/
│   └── app.py
└── pyproject.toml
```

The current directory (`get_tree(".")`) is labeled `./`; an absolute directory
uses its name, and a filesystem root retains its root label. Traversal still
uses the supplied path without resolving symlinks.

The root is depth zero. `max_depth=1` displays its direct children;
`max_depth=0` displays only the root. Entries are ordered with directories first,
then by case-insensitive name. Directory symlinks appear in the preview but are
not expanded, preventing loops and previews of linked directories outside the
selected root. The connectors are Unicode box-drawing characters.

Both helpers raise `ValueError` if the requested root is missing or is not a
directory. File discovery is lazy, so consume its iterator to run the search
and surface validation errors.
