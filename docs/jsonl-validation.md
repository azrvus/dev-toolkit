# JSONL validation

Each line represents one JSON object. The validator streams the file and yields
issues with line numbers. A line number of zero indicates a file-level issue.

## Detecting duplicate keys

A record such as the following has two `expected` keys.

```json
{"prompt":"Hello","expected":"Hi","expected":"Goodbye"}
```

Enable duplicate detection to flag this record.

```bash
dev-toolkit validate-jsonl dataset.jsonl --required-key prompt --reject-duplicates
```

The command exits with status 1 and reports the affected line on stderr.
Duplicate detection also applies to nested objects and to keys spelled using
equivalent JSON escapes. The default accepts duplicates for compatibility.

The Python API supports the same option.

```python
from dev_toolkit import validate_jsonl

for issue in validate_jsonl("dataset.jsonl", reject_duplicates=True):
    print(issue.line, issue.message)
```

Nonfinite values and floating-point overflow are rejected in either mode.
Diagnostics omit record contents.
