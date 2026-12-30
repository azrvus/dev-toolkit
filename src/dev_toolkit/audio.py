"""One explicitly started local track or direct radio stream per workspace."""

import shutil
import signal
import subprocess
from pathlib import Path
from urllib.parse import urlsplit


def playback(source: str, folder: str):
    source = source.strip()
    remote = source.lower().startswith(("https://", "http://"))
    if remote:
        url = urlsplit(source)
        if (
            not url.hostname
            or url.username is not None
            or any(c.isspace() for c in source)
        ):
            raise ValueError("Use a direct HTTP(S) audio URL without credentials.")
        label = url.hostname
    else:
        path = Path(folder) / Path(source).expanduser()
        if not path.is_file():
            raise ValueError("Choose an audio file or a direct HTTP(S) stream.")
        source, label = str(path.absolute()), path.name
        if player := shutil.which("afplay"):
            return label, [player, source]
    if player := shutil.which("mpv"):
        return label, [
            player,
            "--no-config",
            "--no-terminal",
            "--no-video",
            "--no-ytdl",
            "--",
            source,
        ]
    if player := shutil.which("ffplay"):
        protocols = "http,https,tcp,tls,crypto,httpproxy" if remote else "file"
        return label, [
            player,
            "-nodisp",
            "-autoexit",
            "-protocol_whitelist",
            protocols,
            "-i",
            source,
        ]
    raise ValueError("Install mpv or ffplay for playback.")


class Player:
    def __init__(self):
        self.process = None
        self.paused = False
        self.label = ""

    def play(self, source, folder):
        label, args = playback(source, folder)
        self.stop()
        self.process = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.label = label

    def toggle(self):
        if self.process and self.process.poll() is None:
            self.process.send_signal(signal.SIGCONT if self.paused else signal.SIGSTOP)
            self.paused = not self.paused

    def finished(self):
        if self.process and (code := self.process.poll()) is not None:
            self.process = None
            self.paused = False
            return (
                "Playback failed. Check source and audio output."
                if code
                else "Track ended."
            )
        return None

    def stop(self):
        if self.process:
            if self.paused:
                self.toggle()
            self.process.terminate()
            try:
                self.process.wait(timeout=0.4)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None
        self.paused = False
