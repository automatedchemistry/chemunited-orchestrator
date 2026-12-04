"""Running from the Windows installer's private Python.

The installer (built by ``scripts/build_installer.py`` at the repository root)
ships a python.org embeddable Python in ``<install folder>\\python``, with
ChemUnited's five packages and their dependencies in its site-packages. That
one Python runs the GUI (``pythonw.exe -I -m chemunited``), the dashboard and
the simulation server.

The installed app has no pip and its folder may be read-only, so it never
upgrades single packages: it updates by running a newer installer, whose
version is its release date (see ``app_version``).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

# Written next to the bundled python.exe by scripts/build_installer.py. It
# names the app version and what the installer contains.
MARKER = "chemunited-bundle.json"

# Flags for every run of the bundled Python. Its ._pth file isolates it from
# the environment but not from the user's site-packages (%APPDATA%\Python),
# which would otherwise shadow the bundled packages; -I turns that off too.
PYTHON_FLAGS = ("-I",)

# Where the GUI writes what would go to stderr when it runs without a console
# (pythonw.exe), relative to the home folder.
ERROR_LOG = (".chemunited", "error.log")


def bundled_python() -> Path | None:
    """The installed app's python.exe, or None when not running from the installer."""
    prefix = Path(sys.prefix)
    if not (prefix / MARKER).is_file():
        return None
    return prefix / "python.exe"


def bundle_info() -> dict[str, Any] | None:
    """What the installer recorded about itself, or None outside the installed app."""
    python = bundled_python()
    if python is None:
        return None
    try:
        info = json.loads((python.parent / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) else None


def app_version() -> str | None:
    """The installed app's version, its release date such as ``2026.12.18``."""
    info = bundle_info()
    version = info.get("app_version") if info else None
    return version if isinstance(version, str) and version else None


def python_command() -> list[str]:
    """How to start this Python for a child process, flags included."""
    if bundled_python() is None:
        return [sys.executable]
    return [sys.executable, *PYTHON_FLAGS]


def error_log() -> Path:
    """The file that takes the GUI's stderr when it runs without a console."""
    return Path.home().joinpath(*ERROR_LOG)


def leave_install_folder() -> None:
    """Work from the home folder in the installed app.

    Started from the Start menu, the app's working folder is not writable
    (System32, or the install folder under Program Files), and file dialogs
    without a folder of their own open there.
    """
    if bundled_python() is not None:
        os.chdir(Path.home())
