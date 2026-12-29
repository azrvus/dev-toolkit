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


def test_ribbon_cells_and_resize():
    pytest.importorskip("textual")
    from dev_toolkit.tui import Workspace, ribbon

    start = ribbon(40, 0)
    assert start.plain.splitlines() == ["▀" * 40] * 5
    assert len({span.style for span in start.spans}) > 100
    assert start.spans != ribbon(40, 10).spans

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(90, 28)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.resize_terminal(90, 18)
            await pilot.pause()
            assert not app.query_one("#ribbon").display
            await pilot.resize_terminal(92, 25)
            await pilot.pause()
            assert app.query_one("#ribbon").display
            assert app.frame == 1

    asyncio.run(run())


def test_lagoon_uses_free_space():
    pytest.importorskip("textual")
    from dev_toolkit.lagoon import Lagoon, shoal
    from dev_toolkit.tui import Workspace

    assert not shoal(90, 2, 0)
    assert shoal(50, 3, 0)
    assert shoal(90, 8, 0) != shoal(90, 8, 10)

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(90, 30)) as pilot:
            await pilot.press("f3")
            result = app.query_one("#result", Lagoon)
            result.update("1 · missing key 日本語\n2 · invalid object")
            await pilot.pause()
            first = result.render_line(0)
            assert first.text.startswith("1 · missing key 日本語")
            assert first.cell_length == result.size.width
            assert "▀" in result.render_line(4).text
            result.update("complete line " * 100)
            await pilot.pause()
            assert "▀" not in result.render_line(0).text

    asyncio.run(run())
