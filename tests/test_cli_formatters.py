from dev_toolkit.cli_formatters import colorize, format_table, progress_bar


def test_colorize_valid():
    output = colorize("Hello", "red")
    assert "\033[31mHello\033[0m" in output


def test_colorize_invalid_color():
    output = colorize("Hello", "unknown")
    assert output == "Hello"


def test_progress_bar_midway():
    bar = progress_bar(50, 100, length=10)
    assert bar == "[█████-----] 50.0%"


def test_progress_bar_zero_total():
    bar = progress_bar(0, 0, length=10)
    assert bar == "[----------] 0.0%"


def test_format_table():
    data = [
        {"name": "Alice", "role": "Dev"},
        {"name": "Bob", "role": "Ops"},
    ]
    table = format_table(data)
    assert "Alice" in table
    assert "role" in table
    assert "+-" in table


def test_markdown_table_escapes_cells_and_uses_header_order():
    from dev_toolkit.cli_formatters import format_markdown_table

    rows = [{"name": "a|b", "note": "one\r\ntwo\\three"}, {"name": "c"}]
    assert format_markdown_table(rows, ["note", "name"]) == (
        "| note | name |\n"
        "| --- | --- |\n"
        "| one<br>two\\\\three | a\\|b |\n"
        "|  | c |"
    )


def test_markdown_table_empty_and_explicit_headers():
    from dev_toolkit.cli_formatters import format_markdown_table

    assert format_markdown_table([]) == ""
    assert format_markdown_table([{"a": 1}], []) == ""
    assert format_markdown_table([], ["a|b"]) == "| a\\|b |\n| --- |"


def test_markdown_table_alignment():
    import pytest

    from dev_toolkit.cli_formatters import format_markdown_table

    rows = [{"name": "A", "count": 2, "status": "ok"}]
    assert format_markdown_table(
        rows, alignment={"name": "left", "count": "right", "status": "center"}
    ).splitlines()[1] == "| :--- | ---: | :---: |"
    with pytest.raises(ValueError):
        format_markdown_table(rows, alignment={"missing": "right"})
    with pytest.raises(ValueError):
        format_markdown_table(rows, alignment={"name": "diagonal"})
