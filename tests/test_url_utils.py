from dev_toolkit.url_utils import (
    add_query_params,
    parse_query_params,
    remove_query_params,
)


def test_parse_query_params():
    url = "https://example.com/path?foo=bar&baz=123"
    params = parse_query_params(url)
    assert params == {"foo": "bar", "baz": "123"}


def test_add_query_params():
    url = "https://example.com/path?foo=bar"
    updated = add_query_params(url, {"baz": "456", "foo": "updated"})
    assert "foo=updated" in updated
    assert "baz=456" in updated


def test_remove_query_params():
    url = "https://example.com/path?foo=bar&baz=123"
    cleaned = remove_query_params(url, ["baz"])
    assert cleaned == "https://example.com/path?foo=bar"


def test_blank_values_survive_query_operations():
    url = "https://example.com/?flag=&empty#section"
    assert parse_query_params(url) == {"flag": "", "empty": ""}
    assert add_query_params(url, {"page": "2"}) == (
        "https://example.com/?flag=&empty=&page=2#section"
    )
    assert remove_query_params(url, ["missing"]) == (
        "https://example.com/?flag=&empty=#section"
    )


def test_removal_preserves_unrelated_repeated_parameters():
    url = "/search?tag=python&drop=1&tag=cli&drop=2&flag=#results"
    assert remove_query_params(url, ["drop"]) == (
        "/search?tag=python&tag=cli&flag=#results"
    )
    assert remove_query_params(url, []) == url
    assert remove_query_params("/search?tag=a&tag=b#end", ["tag"]) == "/search#end"


def test_update_preserves_unrelated_repeated_values_and_replaces_all_targets():
    url = "/search?tag=python&page=1&tag=cli&page=2&flag=#results"
    assert add_query_params(url, {"page": "3"}) == (
        "/search?tag=python&tag=cli&flag=&page=3#results"
    )
    assert add_query_params(url, {}) == url


def test_query_edits_roundtrip_unicode_and_reserved_characters():
    updated = add_query_params("/search?tag=a&tag=b#part", {"q": "café + a/b?"})
    assert parse_query_params(updated) == {"tag": "b", "q": "café + a/b?"}
    assert remove_query_params(updated, ["q"]) == "/search?tag=a&tag=b#part"
