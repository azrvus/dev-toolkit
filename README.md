# Dev Toolkit

[![CI](https://github.com/azrvus/dev-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/azrvus/dev-toolkit/actions)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Distribution name: `azrvus-dev-toolkit`; Python import: `dev_toolkit`;
CLI command: `dev-toolkit`.

Python 3.11+ utilities with no runtime dependencies. Includes JSON file I/O,
text helpers, validation, retries, caching, environment checks, and process tools.

## Dev Toolkit 2.0 preview

Explore a project from your terminal, check a dataset without printing its records, or turn local Git history into a portable annual report. The base package still has zero runtime dependencies.

![Pulse in Zsh showing the active virtual environment, command history, tool library and bottom prompt](docs/assets/pulse.svg)

*An interactive Zsh session using the included examples, with Aurora selected.*

Pulse keeps the live shell prompt in a rounded composer below your command history. Pip, a tiny animated cat, shares the footer with the shortcut guide. **Ctrl+B** slides the tool library in and out. **F5** focuses its search field. **Ctrl+T** returns to your shell and **Ctrl+Y** changes the theme. The inline Python session loads the library as `dt`. [Shell integration and shortcuts](docs/recap.md)

From a checkout of this branch, run

```bash
python -m pip install -e '.[tui,recap]'
dev-toolkit tui
dev-toolkit recap --year 2026 --html recap.html
```

| Shortcut | Workspace |
| --- | --- |
| F1 | Local activity by month, merges and active days |
| F2 | Directory preview and recursive glob search |
| F3 | JSONL validation with required fields |
| F4 | Runtime, disk and tool diagnostics |
| F5 | Search the Python library and inspect signatures |
| F6 | Play a local track or direct radio stream with an installed player |
| F7 | Preview colors, start a focus timer, generate UUIDs or hide Pip |

[Read the keyboard and reporting guide](docs/recap.md) for optional GitHub repository statistics, account contributions, token exports and exact counting rules. The preview commands are not included in the published 0.1.0 package.

## Installation

Install the [verified public release](https://pypi.org/project/azrvus-dev-toolkit/0.1.0/):

```bash
python -m pip install azrvus-dev-toolkit==0.1.0
# Or add to a uv project:
uv add azrvus-dev-toolkit==0.1.0
# Or install the CLI in its own tool environment:
uv tool install azrvus-dev-toolkit==0.1.0
```

All three installation paths were verified outside the checkout, including
imports, CLI flags, and passing/failing JSONL validation. For a fresh uv trial,
create the project outside this repository so it does not join its workspace.
Use `uv run dev-toolkit --version` inside a uv project.

To install the development version from GitHub:

```bash
python -m pip install 'git+https://github.com/azrvus/dev-toolkit.git'
```

## Python examples

```python
from dev_toolkit import is_email, slugify, read_json, write_json

assert slugify("Hello World") == "hello-world"
assert is_email("user@example.com")
write_json("example.json", {"status": "ok"})
assert read_json("example.json") == {"status": "ok"}
```

`write_json` creates parent directories and refuses to overwrite existing files
unless `overwrite=True` is passed.

## Command line

```bash
dev-toolkit --help
dev-toolkit --version
dev-toolkit
dev-toolkit --verbose
```

With no subcommand, the CLI prints `Dev Toolkit CLI operational.`. With `--verbose`
(or `-v`), it also prints `Verbose mode enabled.`. Library utilities are used
through Python imports. The dataset validation subcommand is documented below.

## Filesystem utilities

See the [filesystem guide](docs/filesystem-utilities.md) for file searches,
custom exclusions and directory-tree previews with example output.

## URL query utilities

See the [URL query guide](docs/url-query-utilities.md) for repeated filters,
blank values, updates and removals with a visual round-trip example.

## Configuration

See the [configuration guide](docs/configuration.md) for precedence, nested
snapshots and safe JSON saves, with visual loading and save flows.

## Development

```bash
uv venv
uv pip install -e . pytest ruff
uv run pytest
uv run ruff check .
```

CI runs tests and Ruff on Python 3.11 and 3.12. Test results are checked in CI;
no coverage percentage is claimed.

## License

[MIT](LICENSE).

## Validate LLM evaluation datasets

![Dev Toolkit in use: finding a missing evaluation field, fixing the dataset, and validating again](docs/assets/linkedin-demo.png)

*Actual terminal output from an installed development wheel, using synthetic support-evaluation data.*

Check local UTF-8 JSONL without sending data anywhere. Each line must be a JSON
object. Blank lines, empty files, malformed JSON, nonfinite numbers, missing keys,
and unreadable input are errors. Required keys are top-level; null values count
as present. Errors include line numbers and never print complete records.

```bash
dev-toolkit validate-jsonl examples/eval-valid.jsonl --required-key prompt --required-key expected
# Valid JSONL. (exit 0)
dev-toolkit validate-jsonl examples/eval-invalid.jsonl --required-key prompt --required-key expected
# line 1: missing required keys: ['expected']
# line 2: expected a JSON object
# exit 1; diagnostics go to stderr
```

The command checks JSON structure and key presence, not semantic correctness or
model quality. File-level errors use `file:` instead of a line number.

```python
from dev_toolkit import validate_jsonl

for issue in validate_jsonl("examples/eval-valid.jsonl", required_keys=["prompt"]):
    print(issue.line, issue.message)
```

The API yields issues lazily and reads one line at a time; consume the iterator
to perform validation. It retains no records and has no runtime dependencies.


## A little terminal personality

The default command has a tiny terminal signature; `validate-jsonl` has its own
JSON-check signature. Art appears only when stdout is a terminal. Pipes,
redirected output, `--help`, and `--version` stay plain. Hide it explicitly with:

```bash
dev-toolkit --no-art
dev-toolkit --no-art validate-jsonl examples/eval-valid.jsonl
```

The ASCII signatures shown above are available on GitHub main; the public PyPI
0.1.0 release retains plain output. Install the development version to try them.
