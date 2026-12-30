"""Real PTY integration tests for the split transcript and prompt."""

import asyncio
import os
import shutil
import venv

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="PTY needs POSIX")


async def wait_for(predicate):
    for _ in range(100):
        if predicate():
            return
        await asyncio.sleep(0.04)
    assert predicate()


@pytest.mark.parametrize("shell_name", ["bash", "zsh"])
def test_prompt_tracks_context(shell_name, tmp_path, monkeypatch):
    pytest.importorskip("textual")
    from dev_toolkit.tui import Workspace

    binary = shutil.which(shell_name)
    if not binary:
        pytest.skip("shell unavailable")
    monkeypatch.setenv("SHELL", binary)
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("VIRTUAL_ENV", "CONDA_PREFIX", "ZDOTDIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "project space").mkdir()
    venv.EnvBuilder(with_pip=False).create(tmp_path / "project space" / ".venv")

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(98, 31)) as pilot:
            shell = app.query_one("#pty")

            def lines():
                return shell.content.plain.splitlines()

            await wait_for(
                lambda: (
                    shell.fd is not None
                    and shell.context_supported
                    and lines()
                    and lines()[-2].startswith("│ ❯ ")
                )
            )
            assert len(lines()) == shell.size.height
            assert lines()[-1].endswith("╯") and lines()[-3].startswith("╭")
            shell.send("cd 'project space'\r")
            await wait_for(lambda: app.folder.endswith("project space"))
            shell.send("source .venv/bin/activate\r")
            await wait_for(lambda: app.env.endswith(".venv"))
            assert ".venv" in app.query_one("#context").content.plain
            shell.send("echo $((70+5))\r")
            await wait_for(lambda: any(x.strip() == "75" for x in lines()))
            assert lines()[0].startswith("❯ cd")
            shell.send("false\r")
            await wait_for(lambda: app.status == "1")
            shell.send("deactivate\r")
            await wait_for(lambda: not app.env)
            shell.send("echo draft")
            await wait_for(lambda: "echo draft" in lines()[-2])
            await pilot.press("ctrl+b")
            assert app.focused == shell
            await pilot.press("enter")
            await wait_for(lambda: any(x.strip() == "draft" for x in lines()))
            shell.send("sleep 10\r")
            await pilot.pause(0.2)
            await pilot.press("ctrl+c")
            shell.send("echo $((7*8))\r")
            await wait_for(lambda: any(x.strip() == "56" for x in lines()))
            await pilot.click("#python")
            repl = app.query_one("#repl")
            await wait_for(lambda: repl.fd is not None and ">>>" in repl.content.plain)
            repl.send('print(dt.slugify("Hello There"))\r')
            await wait_for(lambda: "hello-there" in repl.content.plain)
            await pilot.press("ctrl+t")
            assert app.focused == shell
            assert "56" in shell.content.plain
        assert shell.process.poll() is not None and repl.process.poll() is not None

    asyncio.run(run())
