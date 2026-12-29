"""Integration checks use a real child shell in a Textual test driver."""

import asyncio
import os

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="PTY needs POSIX")


def test_live_terminal(monkeypatch):
    pytest.importorskip("textual")
    from textual.widgets import TabbedContent

    from dev_toolkit.tui import Workspace

    monkeypatch.setenv("SHELL", "/bin/sh")

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(100, 36)) as pilot:
            await pilot.pause(0.2)
            shell = app.active_console()
            pid = shell.process.pid
            assert app.focused == shell
            await pilot.press("x", "=", "4", "1", "enter")
            shell.send("echo $((x+1))\r")
            await pilot.pause(0.2)
            assert "42" in shell.content.plain
            await pilot.click("#nav-files")
            assert app.query_one(TabbedContent).active == "files"
            await pilot.press("ctrl+t")
            assert app.focused == shell
            await pilot.press("ctrl+b")
            assert not app.query_one("#sidebar").display
            await pilot.press("ctrl+b")
            await pilot.pause(0.2)
            win = app.query_one("#window")
            box = win.region
            await pilot.mouse_down("#grip", offset=(2, 0))
            await pilot.hover(offset=(box.right - 19, box.bottom - 4))
            await pilot.mouse_up(offset=(box.right - 19, box.bottom - 4))
            await pilot.pause()
            assert win.region.width < box.width
            assert win.region.height < box.height
            await pilot.mouse_down("#drag", offset=(5, 0))
            await pilot.hover(offset=(box.x + 10, box.y - 4))
            await pilot.mouse_up(offset=(box.x + 10, box.y - 4))
            await pilot.pause()
            assert win.region.y < box.y and win.region.x > box.x
            shell.send("stty size\r")
            await pilot.pause(0.2)
            assert f"{shell.size.height} {shell.size.width}" in shell.content.plain
            await pilot.press("ctrl+g")
            assert app.mode == "max"
            await pilot.press("ctrl+g", "ctrl+n")
            assert not win.display
            await pilot.press("ctrl+t")
            await pilot.click("#python")
            await pilot.pause(0.4)
            repl = app.active_console()
            repl.send('print(dt.slugify("Hello There"))\r')
            await pilot.pause(0.4)
            assert "hello-there" in repl.content.plain
            await pilot.click("#shell")
            shell.send("echo $((x+7))\r")
            await pilot.pause(0.2)
            assert "48" in shell.content.plain
            assert shell.process.pid == pid
        assert shell.process.poll() is not None and repl.process.poll() is not None

    asyncio.run(run())
