from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

__all__ = ["add_query_params", "parse_query_params", "remove_query_params"]


def parse_query_params(url: str) -> dict[str, str]:
    """Extract query values, retaining blanks and the last value for repeated keys."""
    parsed = urlparse(url)
    return dict(parse_qsl(parsed.query, keep_blank_values=True))


def add_query_params(url: str, params: dict[str, str]) -> str:
    """Replace supplied query keys; preserve all unrelated pairs and blank values."""
    parsed = urlparse(url)
    query_params = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key not in params
    ]
    query_params.extend(params.items())

    new_query = urlencode(query_params)
    new_parts = parsed._replace(query=new_query)
    return urlunparse(new_parts)


def remove_query_params(url: str, keys_to_remove: list[str]) -> str:
    """Remove all occurrences of selected keys, retaining other query pairs."""
    parsed = urlparse(url)
    excluded = set(keys_to_remove)
    query_params = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key not in excluded
    ]
    new_query = urlencode(query_params)
    new_parts = parsed._replace(query=new_query)
    return urlunparse(new_parts)
