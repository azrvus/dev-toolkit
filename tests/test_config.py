from pathlib import Path

import pytest

from dev_toolkit.config import ConfigManager


def test_config_defaults_and_get():
    cfg = ConfigManager(defaults={"host": "localhost", "port": 8080})
    assert cfg.get("host") == "localhost"
    assert cfg.get("port") == 8080
    assert cfg.get("missing", "default") == "default"


def test_config_file_loading(tmp_path: Path):
    config_file = tmp_path / "config.json"
    config_file.write_text('{"host": "127.0.0.1", "debug": true}', encoding="utf-8")

    cfg = ConfigManager(
        defaults={"host": "localhost", "debug": False}, config_path=config_file
    )
    assert cfg.get("host") == "127.0.0.1"
    assert cfg.get("debug") is True


def test_config_env_overrides(monkeypatch):
    monkeypatch.setenv("APP_PORT", "9000")
    monkeypatch.setenv("APP_HOST", "production-server")

    cfg = ConfigManager(defaults={"port": 8080, "host": "localhost"}, env_prefix="APP")
    assert cfg.get("port") == 9000
    assert cfg.get("host") == "production-server"


def test_nested_defaults_and_exports_are_independent():
    defaults = {"database": {"hosts": ["localhost"]}}
    cfg = ConfigManager(defaults=defaults)
    defaults["database"]["hosts"].append("other")
    assert cfg.get("database") == {"hosts": ["localhost"]}
    exported = cfg.to_dict()
    exported["database"]["hosts"].append("export-only")
    assert cfg.get("database") == {"hosts": ["localhost"]}


@pytest.mark.parametrize("content", ["[]", "null", "42", '"text"'])
def test_non_object_files_raise_without_changing_configuration(tmp_path, content):
    path = tmp_path / "config.json"
    path.write_text(content, encoding="utf-8")
    cfg = ConfigManager(defaults={"port": 8080})
    with pytest.raises(ValueError, match="must contain an object"):
        cfg.load_file(path)
    assert cfg.to_dict() == {"port": 8080}


def test_save_serialization_failure_preserves_existing_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"original": true}', encoding="utf-8")
    cfg = ConfigManager(defaults={"invalid": object()})
    with pytest.raises(TypeError):
        cfg.save(path)
    assert path.read_text(encoding="utf-8") == '{"original": true}'
    assert list(tmp_path.iterdir()) == [path]


def test_save_replace_failure_cleans_temporary_file(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text('{"original": true}', encoding="utf-8")

    def fail_replace(*args):
        raise OSError("simulated replacement failure")

    monkeypatch.setattr("dev_toolkit.config.os.replace", fail_replace)
    with pytest.raises(OSError, match="replacement failure"):
        ConfigManager(defaults={"new": True}).save(path)
    assert path.read_text(encoding="utf-8") == '{"original": true}'
    assert list(tmp_path.iterdir()) == [path]


def test_save_roundtrip_creates_parents(tmp_path):
    path = tmp_path / "nested" / "config.json"
    cfg = ConfigManager(defaults={"label": "café", "ports": [80, 443]})
    cfg.save(path)
    assert ConfigManager(config_path=path).to_dict() == cfg.to_dict()
    assert list(path.parent.iterdir()) == [path]
