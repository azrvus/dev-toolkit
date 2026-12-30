"""Session-scoped prompt integration. Never write to user startup files."""

import os
from pathlib import Path

from .desktop import terminal_command

# OSC 2 is consumed by the emulator. All fields are data, never shell source.
_REPORT = r"""
__pulse_report() {
    printf '\033]2;PULSE\037%s\037%s\037%s\007' "$?" "$PWD" "${VIRTUAL_ENV:-${CONDA_PREFIX:-}}"
}
export VIRTUAL_ENV_DISABLE_PROMPT=1
PS1='❯ '
"""
_ZSH = (
    """
if [[ -n $PULSE_DOTDIR ]]; then export ZDOTDIR=$PULSE_DOTDIR; else unset ZDOTDIR; fi
unset PULSE_DOTDIR
[[ ! -r ${ZDOTDIR:-$HOME}/.zshrc ]] || source "${ZDOTDIR:-$HOME}/.zshrc"
"""
    + _REPORT
    + """
unset RPROMPT
PROMPT_EOL_MARK=''
precmd_functions+=(__pulse_report)
"""
)
_BASH = (
    """
if [ -r "$HOME/.bashrc" ]; then . "$HOME/.bashrc"; fi
"""
    + _REPORT
    + """
PROMPT_COMMAND="__pulse_report${PROMPT_COMMAND:+; $PROMPT_COMMAND}"
"""
)


def command(directory, python):
    args = terminal_command(python)
    env = {**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"}
    if python:
        return args, env
    name = Path(args[0]).name
    root = Path(directory)
    if name == "zsh":
        env["PULSE_DOTDIR"] = env.get("ZDOTDIR", "")
        env["ZDOTDIR"] = str(root)
        (root / ".zshenv").write_text(
            'if [[ -r ${PULSE_DOTDIR:-$HOME}/.zshenv ]]; then source "${PULSE_DOTDIR:-$HOME}/.zshenv"; fi\n',
            encoding="utf8",
        )
        (root / ".zshrc").write_text(_ZSH, encoding="utf8")
    elif name == "bash":
        path = root / "bashrc"
        path.write_text(_BASH, encoding="utf8")
        args = [args[0], "--rcfile", str(path), "-i"]
    elif name in {"sh", "dash"}:
        env["PS1"] = "❯ "
    return args, env
