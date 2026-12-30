# Pulse and annual recap

Run these commands from a checkout containing the new commands, with Python 3.11 or later.

```sh
python -m pip install -e '.[tui,recap]'
dev-toolkit tui
dev-toolkit recap --year 2026 --html activity.html
```

## Terminal workspace

Start typing in the bottom prompt. Enter sends the line to your interactive shell. Completed commands and output appear together above the prompt. The shell handles history, completion, line editing and interrupts. Use the mouse wheel or Shift+PageUp and Shift+PageDown to review scrollback. Type `exit` to end a session and press Enter to restart it.

On macOS and Linux, Pulse uses a local pseudo-terminal and pyte. Bash and Zsh use temporary startup files that source your existing interactive settings and install a Pulse prompt for this session. Your startup files stay unchanged. The header displays the shell directory, active virtual environment or Conda prefix, and last exit status. The Python tab has a separate process and working directory. File and Git tools resolve relative paths from the directory where you launched Pulse.

Other shells, custom prompt frameworks, multiline editing and full-screen terminal apps can behave differently. The pinned layout relies on the Pulse prompt being visible. When another program controls the screen, Pulse displays the terminal grid directly. Resizing can clip previously printed long lines. Use WSL on Windows.

## Tool sidebar

Press Ctrl+B or click the Pulse menu. Click the colored shortcuts for Activity, Files, JSONL, Health and Library, or use F1–F5. The last two shortcuts open Music and Quick tools. F5 focuses the search field. Search by category or public API name. Press Enter to focus matches, then select a tool to inspect its signature and description. Click Python to use the library interactively, for example `dt.slugify("Hello World")`. The shell keeps running.

## Keyboard tour

| Key | Action |
| --- | --- |
| F6 | Music and radio |
| F7 | Quick tools |
| Ctrl+B | Slide the sidebar in or out |
| Ctrl+T | Return focus to the shell |
| Ctrl+K | Open the Pulse command field for `/files`, `/jsonl`, `/library`, `/health`, `/home`, `/shell`, `/python`, `/pet`, `/music` or `/utils` |
| Ctrl+Y | Rotate Aurora, Ember and Mono. Use `/theme mono` to select a theme directly. |
| Ctrl+Q | Close Pulse and its sessions. Save your work first. |

These shortcuts and F1–F7 are reserved inside the console. Outside the console, Ctrl+R refreshes diagnostics and Git activity. Use `dev-toolkit tui --no-motion` to disable the ASCII animation, command highlight sweep and sidebar slide.

- **F1 Overview** reads the current directory's Git history for the current UTC year. Monthly totals run from January to December and wrap in narrow windows.
- **F2 Files** accepts a directory and an optional glob. Press Enter with a blank glob for a shallow tree, or enter `*.py` for up to 100 recursive matches. The [filesystem exclusions](filesystem-utilities.md) apply.
- **F3 JSONL** accepts a local file and comma-separated required keys. Try `examples/eval-invalid.jsonl` with `prompt, expected`. Enter shows the first 50 errors without displaying records. Use the CLI for all errors or keys containing commas.
- **F4 Diagnostics** shows Python, OS, free disk space and executable discovery. Finding gh does not establish authentication.
- **F5 Library** filters public functions and classes by name. Search for `slugify` to see its signature and description. Select a result for details or open Python to call the function.

### Music and radio

Click Music or press F6. Enter a path such as `~/Music/Deep Focus.m4a` without shell quotes, or paste a direct HTTP(S) audio stream URL. Relative paths use the shell directory shown in the header. Press Enter or click Play. Pause, resume and stop from the same panel. Ctrl+T returns to the shell while audio continues. Quitting Pulse stops playback.

On macOS, local files use the built-in `afplay` when available. Radio needs `mpv` or `ffplay` on PATH, which also handle local files on Linux. For example, use `brew install mpv` on a Mac with Homebrew. Supported formats depend on the player. Use trusted sources and avoid private URLs. The player receives the source as a process argument. Radio connects to the stream when you start playback, and a paused live stream may need a restart to catch up. Pulse does not save a listening history.

### Quick tools and Pip

Press F7 to preview tints and shades from a three- or six-digit hex color and read RGB and HSL values. Start a 25-minute focus session and keep working in the shell until a notification appears. Generate a UUID v4 in a selectable field. These tools run locally.

Pip blinks, reacts to running commands and moves during playback. Use Hide Pip in Quick tools or enter `/pet` in Ctrl+K to toggle the cat for this session. Compact layouts hide the pet automatically. The animated bars are decorative and do not sample your audio.

## Choose the sources

```sh
dev-toolkit recap --repo . --year 2026 \
  --github azrvus/dev-toolkit --account azrvus \
  --usage usage.json --html year.html
```

Everything is local unless you add `--github` or `--account`. Both use the installed GitHub CLI with its existing github.com authentication. Omit either switch independently. Review the report before sharing it. It may identify a private repository, account or model. The HTML file embeds all styles, honors reduced motion and refuses to overwrite an existing path.

| Source | Scope and counting rule |
| --- | --- |
| Git | All commits reachable from local HEAD, including merged branches, by UTC committer date. Multiple parents indicate a merge. Active days are distinct UTC dates. Distinct author email addresses can belong to the same person. Shallow history is rejected. |
| GitHub repository | Paginated REST results for all authors. PRs opened and merged use separate dates. Issues exclude PRs and count creation and current closure dates. Reopened issues lose their earlier closure. Authors are distinct available account IDs on items opened that year, including bots. Published releases include prereleases and exclude drafts. |
| GitHub account | GitHub GraphQL contribution calendar, commit and review counts across repositories visible to the authenticated account. GitHub attribution and visibility rules apply. These counts overlap and should never be added to repository totals. |
| AI export | Sum of supplied event totals in the UTC year, grouped by provider and model. Export coverage and authenticity are the user's responsibility. No estimates, background log scans or token API requests. |

The default year is the current UTC year. A partial year includes only available events. No hours worked are inferred. Repository history and GitHub can differ after rebases or squash merges. The GitHub repository and local path are independent inputs. Results reflect visible data at query time and can change during pagination.

A failed source is labeled unavailable and the command returns 1. Remaining sources still render. If no source succeeds, no HTML is written. Redirected output is plain. Rich animation is optional via `.[recap]`; plain text and HTML work with the base install.

## Token export format

Supply a nonempty UTF-8 JSON array with one row per distinct usage event. Convert your own provider export to this shape using its recorded totals. The following is a **synthetic schema example**.

```json
[
  {
    "provider": "example",
    "model": "demo",
    "id": "event-1",
    "timestamp": "2026-06-01T12:00:00Z",
    "total_tokens": 42
  }
]
```

Use stable event IDs, ISO timestamps with offsets and nonnegative integer totals. Never combine cumulative snapshots with per-request events. Duplicate IDs within a provider, invalid events or no events for the selected year make this source unavailable. Keep exports outside version control.
