import asyncio
import signal
from unittest.mock import Mock
from uuid import UUID

import pytest

from dev_toolkit import audio


def test_sources(monkeypatch, tmp_path):
    monkeypatch.setattr(audio.shutil, "which", lambda name: None)
    track = tmp_path / "jazz ; live.wav"
    track.touch()
    with pytest.raises(ValueError, match="mpv"):
        audio.playback(track.name, tmp_path)
    monkeypatch.setattr(audio.shutil, "which", lambda name: name)
    assert audio.playback(track.name, tmp_path) == (track.name, ["afplay", str(track)])
    url = "https://example.com/station?t=private"
    label, argv = audio.playback(url, tmp_path)
    assert label == "example.com" and argv[0] == "mpv" and argv[-2:] == ["--", url]
    monkeypatch.setattr(
        audio.shutil, "which", lambda name: name if name == "ffplay" else None
    )
    assert audio.playback(url, tmp_path)[1][-2:] == ["-i", url]
    for bad in (
        "",
        "https://",
        "https://me:pass@example.com/a",
        "file:///etc/passwd",
        "ftp://host",
        "missing.wav",
    ):
        with pytest.raises(ValueError):
            audio.playback(bad, tmp_path)


def fake_audio(monkeypatch):
    proc = Mock()
    proc.poll.return_value = None
    monkeypatch.setattr(
        audio, "playback", lambda source, folder: ("radio", ["mpv", source])
    )
    monkeypatch.setattr(audio.subprocess, "Popen", lambda *a, **kw: proc)
    return proc


def test_playback_lifecycle(monkeypatch):
    proc = fake_audio(monkeypatch)
    player = audio.Player()
    player.play("song", ".")
    player.toggle()
    proc.send_signal.assert_called_once_with(signal.SIGSTOP)
    player.stop()
    proc.send_signal.assert_called_with(signal.SIGCONT)
    proc.terminate.assert_called_once()
    proc.wait.assert_called_once()
    assert player.process is None and not player.paused
    player.play("song", ".")
    proc.poll.return_value = 1
    assert "failed" in player.finished()
    assert player.finished() is None


def test_palette_and_pet():
    pytest.importorskip("textual")
    from dev_toolkit.desktop import kitten, swatches

    assert "rgb(255, 0, 0)" in swatches("#f00").plain
    assert "hsl(120 100% 50%)" in swatches("00ff00").plain
    with pytest.raises(ValueError):
        swatches("oops")
    assert (
        len(
            {
                kitten(0, False, False),
                kitten(63, False, False),
                kitten(0, True, False),
                kitten(0, False, True),
            }
        )
        == 4
    )


def test_quick_tools():
    pytest.importorskip("textual")
    from dev_toolkit.tui import Workspace

    async def run():
        app = Workspace(no_motion=True)
        async with app.run_test(size=(110, 36)) as pilot:
            await pilot.press("f7")
            assert app.focused.id == "hex"
            app.focused.value = "#abc"
            await pilot.pause()
            assert "#AABBCC" in app.query_one("#colors").content.plain
            await pilot.click("#generate")
            assert UUID(app.query_one("#uuid-value").value).version == 4
            await pilot.click("#focus-clock")
            assert app.deadline
            app.deadline = 0
            app.tick_status()
            assert app.deadline is None
            await pilot.press("ctrl+k")
            app.focused.value = "/pet"
            await pilot.press("enter")
            assert not app.pet_visible and app.focused.id == "pty"
            await pilot.press("f6")
            assert app.focused.id == "source"
            app.focused.value = "missing.wav"
            await pilot.press("enter")
            assert "audio file" in str(app.query_one("#playing").content)
            assert app.player.process is None

    asyncio.run(run())
