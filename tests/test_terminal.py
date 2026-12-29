"""Integration checks use a real child shell in a Textual test driver."""

import asyncio
import os

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="PTY needs POSIX")


def test_live_terminal(monkeypatch):
    pytest.importorskip("textual")

    from dev_toolkit.tui import Workspace

    monkeypatch.setenv("SHELL", "/bin/sh")

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(100, 36)) as pilot:
            await pilot.pause(0.2)
            shell = app.query_one("#pty")
            pid = shell.process.pid
            assert app.focused == shell
            await pilot.press("x", "=", "4", "1", "enter")
            shell.send("echo $((x+1))\r")
            await pilot.pause(0.2)
            assert "42" in shell.content.plain
            assert not app.stack
            original = shell.region
            await pilot.click("#nav-files")
            await pilot.click("#nav-dataset")
            assert app.stack == ["files", "dataset"]
            assert shell.region == original
            win = app.query_one("#dataset")
            other = app.query_one("#files")
            untouched = other.region
            box = win.region
            await pilot.mouse_down("#grip-dataset", offset=(2, 0))
            await pilot.hover(offset=(box.right - 13, box.bottom - 4))
            await pilot.mouse_up(offset=(box.right - 13, box.bottom - 4))
            await pilot.pause()
            assert win.region.width < box.width and win.region.height < box.height
            await pilot.mouse_down("#drag-dataset", offset=(4, 0))
            await pilot.hover(offset=(box.x + 7, box.y + 3))
            await pilot.mouse_up(offset=(box.x + 7, box.y + 3))
            await pilot.pause()
            assert win.region.x > box.x and win.region.y > box.y
            assert other.region == untouched
            await pilot.click("#drag-files", offset=(2, 0))
            assert app.stack == ["dataset", "files"]
            await pilot.press("ctrl+g")
            assert other.zoomed
            await pilot.press("ctrl+g", "ctrl+n")
            assert not other.display and win.display
            await pilot.press("ctrl+t")
            assert app.focused == shell and not win.display
            await pilot.press("ctrl+t")
            assert win.display
            await pilot.press("ctrl+b")
            assert not app.query_one("#sidebar").display
            assert shell.region.width > original.width
            shell.send("stty size\r")
            await pilot.pause(0.3)
            assert f"{shell.size.height} {shell.size.width}" in shell.content.plain
            await pilot.press("ctrl+b")
            await pilot.click("#nav-python")
            await pilot.pause(0.4)
            repl = app.query_one("#repl")
            repl.send('print(dt.slugify("Hello There"))\r')
            await pilot.pause(0.4)
            assert "hello-there" in repl.content.plain
            await pilot.click("#nav-terminal")
            shell.send("echo $((x+7))\r")
            await pilot.pause(0.2)
            assert "48" in shell.content.plain
            assert shell.process.pid == pid
        assert shell.process.poll() is not None and repl.process.poll() is not None

    asyncio.run(run())
