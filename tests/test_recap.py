import json
import os
import subprocess
import sys

import pytest

from dev_toolkit import analytics
from dev_toolkit.cli import main
from dev_toolkit.recap import render

STAMP = "2026-01-01T00:00:00Z"
BEFORE = "2026-01-01T00:15:00+01:00"
EVENT = {
    "id": "abc",
    "timestamp": STAMP,
    "provider": "<script>",
    "model": "test",
    "total_tokens": 17,
}


@pytest.fixture
def history(tmp_path):
    def git(*args, date=STAMP):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=test@example.org",
                *args,
            ],
            cwd=tmp_path,
            check=True,
            env={**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date},
        )

    git("init", "-b", "main")
    git("commit", "--allow-empty", "-m", "old", date=BEFORE)
    git("switch", "-c", "side")
    git("commit", "--allow-empty", "-m", "new")
    git("switch", "main")
    git("merge", "--no-ff", "side", "-m", "merge", date="2026-12-31T23:59:59Z")
    return tmp_path


def test_git_year(history):
    metrics, months = analytics.git_activity(history, 2026)
    assert metrics == {
        "Commits": 2,
        "Merge commits": 1,
        "Active days": 2,
        "Author emails": 1,
    }
    assert months == [1] + [0] * 10 + [1]
    assert analytics.git_activity(history, 2027)[0]["Commits"] == 0


def test_missing_history(tmp_path, capsys):
    assert main(["recap", "--repo", str(tmp_path)]) == 1
    out, err = capsys.readouterr()
    assert "Git unavailable" in err
    assert "Commits:" not in out


def test_shallow(monkeypatch):
    monkeypatch.setattr(analytics, "_run", lambda *a, **k: "true")
    with pytest.raises(ValueError, match="Shallow"):
        analytics.git_activity(".", 2026)


def test_github(monkeypatch):
    def gh(*args):
        endpoint = args[-1]
        assert args[:4] == ("gh", "api", "--hostname", "github.com")
        user = {"id": 4}
        if "/pulls?" in endpoint:
            if endpoint.endswith("&page=1"):
                return json.dumps(
                    [{"created_at": BEFORE, "merged_at": STAMP, "user": user}] * 100
                )
            return json.dumps([{"created_at": STAMP, "merged_at": None, "user": user}])
        if "/issues?" in endpoint:
            return json.dumps(
                [
                    {"pull_request": {}},
                    {"created_at": STAMP, "user": user, "closed_at": STAMP},
                ]
            )
        assert "/releases?" in endpoint
        return json.dumps([{"published_at": STAMP, "draft": False}, {"draft": True}])

    monkeypatch.setattr(analytics, "_run", gh)
    assert analytics.github_activity("test/repo", 2026) == {
        "PRs opened": 1,
        "PRs merged": 100,
        "Issues opened": 1,
        "Issues closed": 1,
        "PR / issue authors": 1,
        "Published releases": 1,
    }


@pytest.mark.parametrize("repo", ["../..", "a/b?x", "a/b/c", "--help"])
def test_bad_repo(repo):
    with pytest.raises(ValueError):
        analytics.github_activity(repo, 2026)


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [EVENT, EVENT],
        [{}],
        [dict(EVENT, timestamp=BEFORE)],
        [dict(EVENT, timestamp="2026-12-01")],
        *[[dict(EVENT, total_tokens=x)] for x in (True, -1, 1.2, "10", None)],
    ],
)
def test_invalid_usage(rows, tmp_path):
    path = tmp_path / "usage.json"
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError):
        analytics.usage(path, 2026)


def test_export(history, capsys):
    path = history / "usage.json"
    path.write_text(
        json.dumps([EVENT, dict(EVENT, id="b", timestamp=BEFORE), dict(EVENT, id="c")])
    )
    report = history / "report.html"
    args = [
        "recap",
        "--year",
        "2026",
        "--repo",
        str(history),
        "--usage",
        str(path),
        "--html",
        str(report),
    ]
    assert main(args) == 0
    output = capsys.readouterr().out
    assert (
        "Total tokens: 34" in output and "\x1b" not in output and "GitHub" not in output
    )
    html = report.read_text()
    assert (
        "&lt;script&gt;" in html
        and "<script>" not in html
        and "test@example.org" not in html
    )
    assert main(args) == 1
    assert report.read_text() == html


def test_partial(history, capsys):
    assert (
        main(["recap", "--repo", str(history), "--github", "bad", "--usage", "missing"])
        == 1
    )
    out, err = capsys.readouterr()
    assert "GitHub unavailable" in err and "Usage unavailable" in err
    assert "Commits:" in out and "tokens" not in out


def test_missing_extra(monkeypatch, capsys):
    monkeypatch.delitem(sys.modules, "dev_toolkit.tui", raising=False)
    monkeypatch.setitem(sys.modules, "textual", None)
    monkeypatch.setitem(sys.modules, "textual.app", None)
    monkeypatch.setitem(sys.modules, "rich", None)
    monkeypatch.setitem(sys.modules, "rich.text", None)
    assert main(["tui"]) == 1
    assert "[tui]" in capsys.readouterr().err


def test_animation(monkeypatch, capsys):
    pytest.importorskip("rich")
    monkeypatch.setattr("time.sleep", lambda _: None)
    render("Test", {"Git": {"Commits": 1234}}, [1] * 12, True)
    assert "1,234" in capsys.readouterr().out


def test_account(monkeypatch):
    def query(*args):
        assert "login=alice" in args
        assert "start=2024-01-01T00:00:00Z" in args
        assert "end=2024-12-31T23:59:59Z" in args
        return json.dumps(
            {
                "data": {
                    "user": {
                        "contributionsCollection": {
                            "contributionCalendar": {"totalContributions": 42},
                            "totalCommitContributions": 31,
                            "totalPullRequestReviewContributions": 2,
                        }
                    }
                }
            }
        )

    monkeypatch.setattr(analytics, "_run", query)
    assert analytics.contributions("alice", 2024)["Calendar contributions"] == 42
    monkeypatch.setattr(analytics, "_run", lambda *args: '{"data":{"user":null}}')
    with pytest.raises(ValueError):
        analytics.contributions("alice", 2024)
