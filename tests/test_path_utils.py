"""Tests for path and filesystem pattern utilities."""

from pathlib import Path

import pytest

from dev_toolkit.path_utils import (
    find_files,
    get_dir_size,
    get_tree,
    replace_extension,
)


def test_replace_extension():
    assert replace_extension("script.py", "txt") == Path("script.txt")
    assert replace_extension("archive.tar.gz", ".zip") == Path("archive.tar.zip")
    assert replace_extension("file_no_ext", "json") == Path("file_no_ext.json")


def test_get_dir_size(tmp_path):
    sub_dir = tmp_path / "sub"
    sub_dir.mkdir()
    f1 = tmp_path / "file1.txt"
    f2 = sub_dir / "file2.txt"

    f1.write_bytes(b"12345")  # 5 bytes
    f2.write_bytes(b"1234567890")  # 10 bytes

    assert get_dir_size(tmp_path) == 15

    with pytest.raises(ValueError):
        get_dir_size(tmp_path / "non_existent")


def test_find_files(tmp_path):
    (tmp_path / "app.py").touch()
    (tmp_path / "data.json").touch()

    ignored = tmp_path / ".git"
    ignored.mkdir()
    (ignored / "config.py").touch()

    py_files = list(find_files(tmp_path, patterns=["*.py"]))
    py_paths = [p.name for p in py_files]

    assert "app.py" in py_paths
    assert "config.py" not in py_paths


def test_get_tree(tmp_path):
    (tmp_path / "folder_a").mkdir()
    (tmp_path / "folder_a" / "file1.py").touch()
    (tmp_path / "file2.txt").touch()

    tree_str = get_tree(tmp_path, max_depth=2)
    assert tmp_path.name in tree_str
    assert "folder_a/" in tree_str
    assert "file1.py" in tree_str
    assert "file2.txt" in tree_str


def test_find_files_exclusions_are_relative_to_search_root(tmp_path):
    root = tmp_path / ".venv" / "project"
    root.mkdir(parents=True)
    expected = root / "app.py"
    expected.touch()
    assert list(find_files(root, patterns=["*.py"])) == [expected]


def test_find_files_prunes_excluded_directories(tmp_path, monkeypatch):
    import os

    hidden = tmp_path / ".git" / "objects"
    hidden.mkdir(parents=True)
    (hidden / "hidden.py").touch()
    expected = tmp_path / "visible.py"
    expected.touch()
    visited = []
    real_walk = os.walk

    def tracked_walk(*args, **kwargs):
        for current, directories, filenames in real_walk(*args, **kwargs):
            visited.append(Path(current))
            yield current, directories, filenames

    monkeypatch.setattr("dev_toolkit.path_utils.os.walk", tracked_walk)
    assert list(find_files(tmp_path, patterns=["*.py"])) == [expected]
    assert visited == [tmp_path]


def test_find_files_can_include_normally_excluded_directories(tmp_path):
    root = tmp_path / ".git"
    root.mkdir()
    expected = root / "config"
    expected.touch()
    assert list(find_files(tmp_path, exclude_dirs=())) == [expected]


def test_get_tree_does_not_follow_directory_symlinks(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    (external / "outside.txt").touch()
    try:
        (root / "linked").symlink_to(external, target_is_directory=True)
        (root / "loop").symlink_to(root, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlinks are unavailable")

    preview = get_tree(root, max_depth=10)
    assert "linked/" in preview
    assert "loop/" in preview
    assert "outside.txt" not in preview
    assert preview.count("loop/") == 1


def test_get_tree_respects_depth_and_exclusions(tmp_path):
    (tmp_path / "src" / "nested").mkdir(parents=True)
    (tmp_path / "src" / "nested" / "deep.py").touch()
    (tmp_path / ".git").mkdir()
    assert get_tree(tmp_path, max_depth=0) == f"{tmp_path.name}/"
    preview = get_tree(tmp_path, max_depth=1)
    assert "src/" in preview
    assert "nested" not in preview
    assert ".git" not in preview


@pytest.mark.parametrize("root", [".", Path("."), ""])
def test_get_tree_current_directory_label(tmp_path, monkeypatch, root):
    monkeypatch.chdir(tmp_path)
    assert get_tree(root, max_depth=0) == "./"


def test_get_tree_current_directory_preserves_child_preview(tmp_path, monkeypatch):
    (tmp_path / "example.txt").touch()
    monkeypatch.chdir(tmp_path)
    assert get_tree(".", max_depth=1) == "./\n└── example.txt"
    assert get_tree(Path.cwd(), max_depth=0) == f"{tmp_path.name}/"


def test_get_tree_filesystem_root_label(tmp_path):
    root = Path(tmp_path.anchor)
    assert get_tree(root, max_depth=0) == root.anchor
