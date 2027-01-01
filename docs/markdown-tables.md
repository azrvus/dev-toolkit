# Markdown tables

Use `table-json` to turn a JSON array of objects into a table for a pull
request, issue, or release note. Read a file or pass `-` to read stdin.

```bash
printf '%s' '[{"task":"build","seconds":12},{"task":"test","seconds":8}]' \
  | dev-toolkit --no-art table-json - --column task --column seconds --right-align seconds
```

```markdown
| task | seconds |
| --- | ---: |
| build | 12 |
| test | 8 |
```

Without `--column`, the first object's keys determine column order. Repeat
`--column` to select and order columns. Missing values produce empty cells.
Pipes and backslashes are escaped, and line breaks are rendered as `<br>`.
Invalid input or an unknown alignment column exits with status 1.

The Python formatter also supports left, center and right alignment.

```python
from dev_toolkit.cli_formatters import format_markdown_table

table = format_markdown_table(
    [{"task": "build", "seconds": 12}],
    alignment={"seconds": "right"},
)
print(table)
```
