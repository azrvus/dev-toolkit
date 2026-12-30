"""Tests for file I/O utilities."""

from pathlib import Path

import pytest

from dev_toolkit.io import ensure_dir, read_json, write_json


def test_ensure_dir(tmp_path):
    nested_dir = tmp_path / "a" / "b" / "c"
    created = ensure_dir(nested_dir)
    assert created.exists()
    assert created.is_dir()


def test_write_and_read_json(tmp_path):
    target_file = tmp_path / "data" / "payload.json"
    data = {"status": "success", "code": 200, "items": ["a", "b"]}

    write_json(target_file, data)
    assert target_file.exists()

    loaded = read_json(target_file)
    assert loaded == data


def test_write_json_no_overwrite(tmp_path):
    target_file = tmp_path / "existing.json"
    write_json(target_file, {"initial": "value"})

    with pytest.raises(FileExistsError):
        write_json(target_file, {"new": "value"}, overwrite=False)


def test_invalid_json_data_preserves_existing_file(tmp_path):
    path = tmp_path / "data.json"
    path.write_text('{"original": true}', encoding="utf-8")
    with pytest.raises(TypeError):
        write_json(path, {"invalid": object()})
    assert path.read_text(encoding="utf-8") == '{"original": true}'


def test_serialization_failure_does_not_create_directories(tmp_path):
    path = tmp_path / "missing" / "data.json"
    cyclic = []
    cyclic.append(cyclic)
    with pytest.raises(ValueError, match="Circular reference"):
        write_json(path, cyclic)
    assert not path.parent.exists()


def test_no_overwrite_handles_destination_created_during_open(tmp_path, monkeypatch):
    path = tmp_path / "raced.json"
    original_open = Path.open

    def competing_open(self, mode="r", *args, **kwargs):
        if self == path and mode in ("w", "x"):
            with original_open(self, "w", encoding="utf-8") as stream:
                stream.write("other writer")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", competing_open)
    with pytest.raises(FileExistsError):
        write_json(path, {"new": True}, overwrite=False)
    assert path.read_text(encoding="utf-8") == "other writer"


def test_no_overwrite_creates_new_file(tmp_path):
    path = tmp_path / "new.json"
    assert write_json(path, [1, 2], overwrite=False) == path
    assert read_json(path) == [1, 2]


@pytest.mark.parametrize("value", [{"label": "café"}, [1, None], "text", 42, 1.5, True, None])
def test_all_json_top_level_values_roundtrip(tmp_path, value):
    path = tmp_path / "value.json"
    write_json(path, value)
    assert read_json(path) == value


def test_read_json_reports_malformed_input(tmp_path):
    import json

    path = tmp_path / "broken.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        read_json(path)
