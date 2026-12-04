import json
import sys
from pathlib import Path

from chemunited import bundle


def make_python_folder(folder: Path, marker: str | None) -> Path:
    """A Python folder, with the installer's marker holding *marker* if given."""
    folder.mkdir()
    if marker is not None:
        (folder / bundle.MARKER).write_text(marker, encoding="utf-8")
    return folder


def installed_marker(app_version: str = "2026.12.04") -> str:
    return json.dumps({"app_version": app_version, "packages": {"chemunited": "0.0.9"}})


def test_other_installs_are_not_bundled(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", marker=None)
    monkeypatch.setattr(sys, "prefix", str(python_folder))

    assert bundle.bundled_python() is None
    assert bundle.bundle_info() is None
    assert bundle.app_version() is None
    assert bundle.python_command() == [sys.executable]


def test_installed_app_is_found_by_its_marker(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", installed_marker())
    monkeypatch.setattr(sys, "prefix", str(python_folder))

    assert bundle.bundled_python() == python_folder / "python.exe"
    assert bundle.bundle_info() == json.loads(installed_marker())
    assert bundle.app_version() == "2026.12.04"


def test_installed_app_runs_its_children_isolated(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", installed_marker())
    monkeypatch.setattr(sys, "prefix", str(python_folder))

    assert bundle.python_command() == [sys.executable, *bundle.PYTHON_FLAGS]
    assert bundle.PYTHON_FLAGS == ("-I",)


def test_unreadable_marker_still_marks_the_installed_app(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", "not json")
    monkeypatch.setattr(sys, "prefix", str(python_folder))

    assert bundle.bundled_python() == python_folder / "python.exe"
    assert bundle.bundle_info() is None
    assert bundle.app_version() is None


def test_installed_app_leaves_the_install_folder_for_home(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", installed_marker())
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(sys, "prefix", str(python_folder))
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.chdir(python_folder)

    bundle.leave_install_folder()

    assert Path.cwd().resolve() == home.resolve()


def test_other_installs_keep_their_working_folder(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", marker=None)
    monkeypatch.setattr(sys, "prefix", str(python_folder))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.chdir(python_folder)

    bundle.leave_install_folder()

    assert Path.cwd().resolve() == python_folder.resolve()


def test_error_log_is_in_the_home_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    assert bundle.error_log() == tmp_path / ".chemunited" / "error.log"
