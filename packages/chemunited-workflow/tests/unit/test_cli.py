from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from chemunited_workflow import cli


def test_display_host_uses_loopback_for_unspecified_address():
    assert cli._display_host("0.0.0.0") == "127.0.0.1"


def test_display_host_wraps_ipv6_address():
    assert cli._display_host("::1") == "[::1]"


def test_display_host_preserves_hostname():
    assert cli._display_host("lab-machine.local") == "lab-machine.local"


def test_embedded_png_icon_can_be_loaded_from_svg(monkeypatch):
    pytest.importorskip("PIL")
    from PIL import Image

    monkeypatch.setattr(
        Path,
        "read_text",
        lambda self, encoding=None: (
            '<svg><image href="data:image/png;base64,'
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAFgwJ/"
            'lU4NfwAAAABJRU5ErkJggg=="/></svg>'
        ),
    )

    class OpenedImage:
        def __enter__(self):
            return Image.new("RGBA", (1, 1))

        def __exit__(self, exc_type, exc_value, traceback):
            return False

    monkeypatch.setattr(Image, "open", lambda image_bytes: OpenedImage())

    image = cli._load_embedded_png_icon(Path("embedded_icon.svg"))

    assert image.size == (64, 64)
    assert image.mode == "RGBA"


def test_tray_icon_uses_fallback_when_svg_cannot_be_loaded(monkeypatch):
    pytest.importorskip("PIL")
    monkeypatch.setattr(
        cli,
        "_load_embedded_png_icon",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("invalid icon")),
    )

    image = cli._load_tray_icon(size=32)

    assert image.size == (32, 32)
    assert image.mode == "RGBA"


def test_tray_badge_icon_is_rgba():
    pytest.importorskip("PIL")

    image = cli._create_tray_badge_icon(size=16)

    assert image.size == (16, 16)
    assert image.mode == "RGBA"


def test_pythonw_executable_returns_adjacent_binary(monkeypatch, tmp_path):
    python = tmp_path / "python.exe"
    pythonw = tmp_path / "pythonw.exe"
    pythonw.touch()
    monkeypatch.setattr(sys, "executable", str(python))

    assert cli._pythonw_executable() == pythonw


def test_pythonw_executable_returns_none_when_already_windowless(monkeypatch):
    monkeypatch.setattr(sys, "executable", "C:/Python/pythonw.exe")

    assert cli._pythonw_executable() is None


def test_silent_requires_tray_mode():
    result = CliRunner().invoke(cli.main, ["serve", "--silent"])

    assert result.exit_code == 2
    assert "--silent requires --tray" in result.output


def _flags_with(isolated: int) -> SimpleNamespace:
    values = {
        name: getattr(sys.flags, name)
        for name in dir(sys.flags)
        if not name.startswith("_") and not callable(getattr(sys.flags, name))
    }
    return SimpleNamespace(**{**values, "isolated": isolated})


@pytest.mark.parametrize(("isolated", "flags"), [(1, ["-I"]), (0, [])])
def test_silent_relaunch_keeps_isolation(monkeypatch, tmp_path, isolated, flags):
    pythonw = tmp_path / "pythonw.exe"
    launched: list[list[str]] = []
    monkeypatch.setattr(cli, "_pythonw_executable", lambda: pythonw)
    monkeypatch.setattr(
        cli.subprocess, "Popen", lambda args, **kwargs: launched.append(args)
    )
    monkeypatch.setattr(
        sys, "argv", ["chemunited-workflow", "serve", "--tray", "--silent"]
    )
    monkeypatch.setattr(sys, "flags", _flags_with(isolated))

    result = CliRunner().invoke(cli.main, ["serve", "--tray", "--silent"])

    assert result.exit_code == 0, result.output
    assert launched == [
        [str(pythonw), *flags, "-m", "chemunited_workflow.cli", "serve", "--tray"]
    ]


def test_reload_is_incompatible_with_tray_mode():
    result = CliRunner().invoke(cli.main, ["serve", "--tray", "--reload"])

    assert result.exit_code == 2
    assert "--reload is incompatible with --tray" in result.output


def test_exposure_warning_when_non_loopback_host_has_no_token():
    assert cli._exposure_warning("0.0.0.0", None) is not None


def test_exposure_warning_none_when_non_loopback_host_has_token():
    assert cli._exposure_warning("0.0.0.0", "x") is None


def test_exposure_warning_none_for_loopback_v4_host():
    assert cli._exposure_warning("127.0.0.1", None) is None


def test_exposure_warning_none_for_loopback_v6_host():
    assert cli._exposure_warning("::1", None) is None


def test_exposure_warning_none_for_blank_token():
    assert cli._exposure_warning("0.0.0.0", "   ") is not None
