"""Tests for CLI utilities."""

import pytest

from dev_toolkit import __version__
from dev_toolkit.cli import main, parse_args


def test_parse_args_default():
    args = parse_args([])
    assert args.verbose is False


def test_parse_args_verbose():
    args = parse_args(["--verbose"])
    assert args.verbose is True

    args_short = parse_args(["-v"])
    assert args_short.verbose is True


def test_main_default_output(capsys):
    exit_code = main([])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Dev Toolkit CLI operational." in captured.out
    assert "Verbose mode enabled." not in captured.out


def test_main_verbose_output(capsys):
    exit_code = main(["--verbose"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Verbose mode enabled." in captured.out


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--version"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert f"dev-toolkit {__version__}" in captured.out


@pytest.mark.parametrize("args", [[], ["validate-jsonl", "missing.jsonl"]])
def test_terminal_signatures_are_ascii_and_can_be_disabled(args, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    main(args)
    shown = capsys.readouterr()
    assert "azrvus" in shown.out
    assert shown.out.isascii()
    assert ("|{ }|" if args else "| >_   |") in shown.out
    main(["--no-art", *args])
    hidden = capsys.readouterr()
    assert "azrvus" not in hidden.out
    assert shown.err == hidden.err


def test_version_stays_plain_in_terminal(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    with pytest.raises(SystemExit):
        main(["--version"])
    assert capsys.readouterr().out == f"dev-toolkit {__version__}\n"


def test_table_json_file_and_options(tmp_path, capsys):
    path = tmp_path / "rows.json"
    path.write_text('[{"name":"build","count":2}]', encoding="utf-8")
    assert main([
        "table-json", str(path), "--column", "count", "--column", "name",
        "--right-align", "count",
    ]) == 0
    assert capsys.readouterr().out == "| count | name |\n| ---: | --- |\n| 2 | build |\n"


def test_table_json_stdin_and_invalid_input(monkeypatch, capsys):
    from io import StringIO

    monkeypatch.setattr("sys.stdin", StringIO('[{"x":"a|b"}]'))
    assert main(["table-json", "-"]) == 0
    assert "a\\|b" in capsys.readouterr().out
    for content in ['{"x":1}', '[1]', 'bad']:
        monkeypatch.setattr("sys.stdin", StringIO(content))
        assert main(["table-json", "-"]) == 1
        assert "Cannot render table" in capsys.readouterr().err


def test_table_json_missing_file_and_unknown_alignment(tmp_path, capsys):
    assert main(["table-json", str(tmp_path / "missing")]) == 1
    capsys.readouterr()
    path = tmp_path / "rows.json"
    path.write_text('[{"x":1}]', encoding="utf-8")
    assert main(["table-json", str(path), "--right-align", "missing"]) == 1
    assert "Cannot render table" in capsys.readouterr().err
