"""Explicit, independent activity sources. Dates use the UTC calendar."""

import json
import re
import subprocess
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path


def _run(*command, cwd=None):
    try:
        return subprocess.run(
            command,
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=90,
        ).stdout
    except (subprocess.SubprocessError, OSError, UnicodeError) as exc:
        hint = (
            "check gh authentication and repository access"
            if command[0] == "gh"
            else "check Git and the repository path"
        )
        raise ValueError(f"{command[0]} failed; {hint}") from exc


def git_activity(repo, year):
    """Measure reachable commits, including merges, across all authors on HEAD."""

    def git(*args):
        return _run("git", *args, cwd=repo)

    if git("rev-parse", "--is-shallow-repository").strip() != "false":
        raise ValueError("Shallow history: fetch full history before reporting")
    if not git("rev-parse", "--revs-only", "HEAD").strip():
        raise ValueError("No HEAD history to measure")
    days, authors, months = set(), set(), Counter()
    merges = 0
    for line in git(
        "log", "--no-show-signature", "--format=%ct%x09%ae%x09%P", "HEAD"
    ).splitlines():
        stamp, email, parents = line.split("\t", 2)
        date = datetime.fromtimestamp(int(stamp), UTC).date()
        if date.year == year:
            months[date.month] += 1
            days.add(date)
            if email:
                authors.add(email)
            merges += len(parents.split()) > 1
    return {
        "Commits": sum(months.values()),
        "Merge commits": merges,
        "Active days": len(days),
        "Author emails": len(authors),
    }, [months[i] for i in range(1, 13)]


def _in_year(value, year):
    date = datetime.fromisoformat(value)
    if date.utcoffset() is None:
        raise ValueError("Timestamp requires a UTC offset")
    return date.astimezone(UTC).year == year


def _pages(repo, endpoint):
    page = 1
    while True:
        sep = "&" if "?" in endpoint else "?"
        url = f"repos/{repo}/{endpoint}{sep}per_page=100&page={page}"
        rows = json.loads(_run("gh", "api", "--hostname", "github.com", url))
        if not isinstance(rows, list):
            raise TypeError("Unexpected GitHub response")
        yield from rows
        if len(rows) < 100:
            return
        page += 1


def github_activity(repo, year):
    """Repository-wide GitHub events, counted by their own event timestamp."""
    if not re.fullmatch(r"[\w-]+/[\w.-]+", repo, re.ASCII) or repo.split("/")[1] in {
        ".",
        "..",
    }:
        raise ValueError("Expected OWNER/REPO")
    opened = merged = issues = closed = releases = 0
    contributors = set()
    try:
        for pr in _pages(repo, "pulls?state=all"):
            if _in_year(pr["created_at"], year):
                opened += 1
                if pr["user"]:
                    contributors.add(pr["user"]["id"])
            if pr["merged_at"] and _in_year(pr["merged_at"], year):
                merged += 1
        for issue in _pages(repo, "issues?state=all"):
            if "pull_request" in issue:
                continue
            if _in_year(issue["created_at"], year):
                issues += 1
                if issue["user"]:
                    contributors.add(issue["user"]["id"])
            if issue["closed_at"] and _in_year(issue["closed_at"], year):
                closed += 1
        for release in _pages(repo, "releases"):
            if (
                not release["draft"]
                and release["published_at"]
                and _in_year(release["published_at"], year)
            ):
                releases += 1
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise ValueError("Incomplete GitHub response") from exc
    return {
        "PRs opened": opened,
        "PRs merged": merged,
        "Issues opened": issues,
        "Issues closed": closed,
        "Published releases": releases,
        "PR / issue authors": len(contributors),
    }


def usage(path: Path, year):
    """User-exported per-event totals only. Refuse ambiguous duplicate events."""
    rows = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty usage array")
    seen = set()
    counts = Counter()
    for i, row in enumerate(rows, 1):
        try:
            provider, model, event, timestamp = (
                row[key] for key in ("provider", "model", "id", "timestamp")
            )
            total = row["total_tokens"]
            if not all(
                isinstance(x, str) and x.strip() and x.isprintable()
                for x in (provider, model, event, timestamp)
            ):
                raise ValueError
            key = (provider, event)
            if key in seen or type(total) is not int or total < 0:
                raise ValueError
            seen.add(key)
            if _in_year(timestamp, year):
                counts[provider, model] += total
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Invalid or duplicate usage event {i}") from exc
    if not counts:
        raise ValueError("No exported usage for selected year")
    return {
        "Total tokens": sum(counts.values()),
        **{f"{p} / {m} · tokens": v for (p, m), v in sorted(counts.items())},
    }


def contributions(login, year):
    """Request GitHub's account-wide contribution calendar, as visible to gh."""
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}", login):
        raise ValueError("Expected GitHub login")
    query = """query($login:String!, $start:DateTime!, $end:DateTime!) {
      user(login:$login) {
        contributionsCollection(from:$start, to:$end) {
          contributionCalendar { totalContributions }
          totalCommitContributions
          totalPullRequestReviewContributions
        }
      }
    }"""
    try:
        data = json.loads(
            _run(
                "gh",
                "api",
                "--hostname",
                "github.com",
                "graphql",
                "-f",
                f"query={query}",
                "-f",
                f"login={login}",
                "-f",
                f"start={year:04d}-01-01T00:00:00Z",
                "-f",
                f"end={year:04d}-12-31T23:59:59Z",
            )
        )
        if data.get("errors"):
            raise ValueError("GitHub returned contribution errors")
        collection = data["data"]["user"]["contributionsCollection"]
        totals = {
            "Calendar contributions": collection["contributionCalendar"][
                "totalContributions"
            ],
            "Commit contributions": collection["totalCommitContributions"],
            "PR review contributions": collection[
                "totalPullRequestReviewContributions"
            ],
        }
        if any(type(n) is not int or n < 0 for n in totals.values()):
            raise ValueError("Invalid contribution counts")
        return totals
    except (AttributeError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("Incomplete contribution response") from exc
