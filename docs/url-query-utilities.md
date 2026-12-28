# Editing URL queries without losing filters

Query strings can contain repeated keys and empty values. These helpers operate
locally and do not make network requests.

```python
from dev_toolkit.url_utils import (
    add_query_params,
    parse_query_params,
    remove_query_params,
)

url = "/search?tag=python&tag=cli&preview=#results"
updated = add_query_params(url, {"page": "2"})
assert updated == "/search?tag=python&tag=cli&preview=&page=2#results"
cleaned = remove_query_params(updated, ["page"])
assert cleaned == url
```

```text
Original query          Add page=2              Remove page
--------------------    --------------------    --------------------
tag=python              tag=python              tag=python
tag=cli                 tag=cli                 tag=cli
preview=                preview=                preview=
                        page=2
```

- `add_query_params` keeps unrelated pairs in their existing order. It removes
  all existing values for keys supplied in `params`, then appends their new
  values in dictionary order. Each supplied key gets one value.
- `remove_query_params` removes every occurrence of each selected key, keeping
  the order and multiplicity of other pairs.
- `parse_query_params` returns a dictionary. Blank values are retained, but for
  repeated keys only the **last value** is returned. Use
  `urllib.parse.parse_qsl(query, keep_blank_values=True)` directly when you need
  all parsed pairs rather than a dictionary.

```python
assert parse_query_params(url) == {"tag": "cli", "preview": ""}
assert add_query_params("/?page=1&page=2", {"page": "3"}) == "/?page=3"
assert remove_query_params("/?page=1&page=2#top", ["page"]) == "/#top"
```

Relative URLs and fragments are supported. Query editing decodes and re-encodes
values using standard URL form encoding: spaces may become `+`, and a key with
no equals sign becomes `key=`. It preserves query meaning, not exact original
bytes. Avoid modifying signed URLs whose signatures depend on exact query bytes.
