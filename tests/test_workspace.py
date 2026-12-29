import asyncio

import pytest


def test_workspace(monkeypatch, tmp_path):
    pytest.importorskip("textual")
    from textual.widgets import Input, Static, TabbedContent

    from dev_toolkit.tui import Workspace

    monkeypatch.chdir(tmp_path)
    (tmp_path / "input.jsonl").write_text('{"prompt":"secret"}\n')

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(90, 28)) as pilot:
            await app.workers.wait_for_complete()
            assert "Unavailable" in str(app.query_one("#summary", Static).content)
            await pilot.press("f2")
            assert app.focused.id == "root"
            app.query_one("#glob", Input).value = "*.jsonl"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert "input.jsonl" in str(app.query_one("#matches", Static).content)
            await pilot.press("f3")
            app.query_one("#path", Input).value = "input.jsonl"
            app.query_one("#keys", Input).value = "prompt,expected"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            message = str(app.query_one("#result", Static).content)
            assert "expected" in message and "secret" not in message
            await pilot.press("f4")
            assert app.query_one(TabbedContent).active == "system"
            assert "Python" in str(app.query_one("#health", Static).content)
            await pilot.press("f1", "ctrl+r")
            assert app.frame == 1

    asyncio.run(run())


def test_animated_start():
    pytest.importorskip("textual")
    from dev_toolkit.tui import Workspace

    async def run():
        app = Workspace()
        async with app.run_test() as pilot:
            await pilot.pause(0.3)
            assert app.frame > 1

    asyncio.run(run())


def test_ascii_orbit_and_compact_layout():
    pytest.importorskip("textual")
    from dev_toolkit.tui import Workspace, orbit

    assert orbit(0).plain.isascii()
    assert orbit(0).plain != orbit(10).plain
    assert all(len(line) == 31 for line in orbit(3).plain.splitlines())

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(90, 28)) as pilot:
            await pilot.resize_terminal(90, 18)
            await pilot.pause()
            assert not app.query_one("#orbit").display
            await pilot.resize_terminal(48, 30)
            await pilot.pause()
            assert not app.query_one("#orbit").display
            await pilot.resize_terminal(90, 28)
            await pilot.pause()
            assert app.query_one("#orbit").display
            assert app.frame == 1

    asyncio.run(run())


def test_command_switching():
    pytest.importorskip("textual")
    from textual.widgets import Input, TabbedContent

    from dev_toolkit.tui import Workspace

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(80, 24)) as pilot:
            cmd = app.query_one("#command", Input)
            assert app.focused == cmd
            for name, tab in [
                ("files", "files"),
                ("jsonl", "dataset"),
                ("health", "system"),
                ("home", "home"),
            ]:
                await pilot.press("ctrl+k")
                assert app.focused == cmd
                cmd.value = "/" + name
                await pilot.press("enter")
                assert app.query_one(TabbedContent).active == tab
            await pilot.press("ctrl+k")
            cmd.value = "/unknown"
            await pilot.press("enter")
            assert app.query_one(TabbedContent).active == "home"
            assert cmd.placeholder.startswith("Try")
            await pilot.press("escape")
            assert app.focused != cmd

    asyncio.run(run())


def test_desktop_library_and_theme():
    pytest.importorskip("textual")
    from textual.widgets import Input, Static, TabbedContent

    from dev_toolkit.tui import Workspace

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(88, 28)) as pilot:
            await pilot.click("#palette")
            assert app.palette == "Aurora"
            await pilot.press("ctrl+y")
            assert app.palette == "Ember"
            await pilot.press("ctrl+k")
            cmd = app.query_one("#command", Input)
            cmd.value = "/theme mono"
            await pilot.press("enter", "f5")
            assert app.palette == "Mono"
            assert app.query_one(TabbedContent).active == "library"
            assert app.focused.id == "search"
            app.focused.value = "dt.slugify"
            await pilot.pause()
            listing = app.query_one("#catalog", Static).content.plain
            assert "dt.slugify(" in listing and "dt.is_email" not in listing
            assert not app.query_one("#wipe").display

    asyncio.run(run())


def test_click_transition():
    pytest.importorskip("textual")
    from dev_toolkit.tui import Workspace

    async def run():
        app = Workspace()
        async with app.run_test(size=(88, 28)) as pilot:
            await pilot.pause(0.4)
            before = app.transition_id
            await pilot.click("#--content-tab-files")
            await pilot.pause(0.5)
            assert app.transition_id > before
            assert not app.query_one("#wipe").display

    asyncio.run(run())


def test_shell_and_python_commands(monkeypatch):
    pytest.importorskip("textual")
    import os
    import sys

    from dev_toolkit.desktop import terminal_command

    if os.name != "nt":
        monkeypatch.setenv("SHELL", "/bin/zsh")
        assert terminal_command() == ["/bin/zsh", "-i"]
        monkeypatch.setenv("SHELL", "shell; other")
        assert terminal_command() == ["/bin/sh", "-i"]
    assert terminal_command(True)[:3] == [sys.executable, "-i", "-c"]
    assert "import dev_toolkit as dt" in terminal_command(True)[-1]
