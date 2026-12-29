# Pulse and annual recap

Run these commands from a checkout containing the new commands, with Python 3.11 or later.

```sh
python -m pip install -e '.[tui,recap]'
dev-toolkit tui
dev-toolkit recap --year 2026 --html activity.html
```

## Keyboard tour

Press Ctrl+K to focus the command bar, type `/home`, `/files`, `/jsonl` or `/health`, then press Enter. Escape clears the command and returns focus to the active tool. Commands only navigate within Pulse. They never run shell commands.

The ASCII orbit freezes with `--no-motion` and hides in narrow or short terminals.

Use F1–F4 or click the tabs. Tab and Shift+Tab move focus. Ctrl+R refreshes the dashboard and diagnostics. Ctrl+Q quits. Use `--no-motion` after either command to skip terminal animation.

- **F1 Overview** reads the current directory's Git history for the current UTC year. Monthly totals run from January to December and wrap in narrow windows.
- **F2 Files** accepts a directory and an optional glob. Press Enter with a blank glob for a shallow tree, or enter `*.py` for up to 100 recursive matches. The [filesystem exclusions](filesystem-utilities.md) apply.
- **F3 JSONL** accepts a local file and comma-separated required keys. Try `examples/eval-invalid.jsonl` with `prompt, expected`. Enter shows the first 50 errors without displaying records. Use the CLI for all errors or keys containing commas.
- **F4 Diagnostics** shows Python, OS, free disk space and executable discovery. Finding gh does not establish authentication.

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
