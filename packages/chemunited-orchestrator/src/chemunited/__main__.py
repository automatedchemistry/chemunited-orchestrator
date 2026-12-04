import os
import sys
from pathlib import Path

import rich_click as click
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

# Import WebEngine BEFORE any Qt widgets - required for Monaco Editor
try:
    import PyQt5.QtWebEngineWidgets  # noqa: F401
except ImportError:
    pass  # Will fail later with better error if Monaco is used

from chemunited.bundle import error_log, leave_install_folder

# Import theme system and initialize before creating QApplication
from chemunited.setup import SetupWindow

# Import Qt resources - must be done before using :/ paths
from chemunited.shared.resources import resources_rc  # noqa: F401
from chemunited.shared.widgets.app_theme import init_theme
from chemunited.shared.widgets.logo_window import show_waiting

# Initialize theme system (dark/light mode)
init_theme()

_APP_ID = "org.chemunited.orchestrator"
_ICON_PATH = ":/icons/icons/chemunited.ico"


def _redirect_windowless_output() -> None:
    """Give pythonw's missing stdout and stderr somewhere to go.

    Under pythonw.exe (the Start menu shortcut, the Desktop launcher) both are
    None: tracebacks vanish, and libraries that use them fail, such as uvicorn,
    which serves the MCP endpoint and calls ``sys.stdout.isatty()``. As
    ``chemunited-workflow serve`` does, stdout goes nowhere and stderr to a log.
    """
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        try:
            log = error_log()
            log.parent.mkdir(parents=True, exist_ok=True)
            # Line-buffered, so a traceback is on disk before Qt aborts.
            sys.stderr = open(log, "a", encoding="utf-8", buffering=1)
        except OSError:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")


@click.command()
@click.argument("project_file", type=click.Path(exists=True), required=False)
@click.option(
    "--overwrite",
    is_flag=True,
    default=False,
    help="Overwrite an existing project directory when importing a .chemunited file.",
)
def main(project_file: str | None = None, overwrite: bool = False) -> None:
    """Entry point for launching the ChemUnited GUI."""
    # Resolved before leave_install_folder() changes the working folder.
    project_path = Path(project_file).resolve() if project_file else None
    leave_install_folder()
    _redirect_windowless_output()

    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(_APP_ID)

    # Set high DPI settings for better display scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough  # type: ignore[attr-defined]
    )
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)  # type: ignore[attr-defined]
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)  # type: ignore[attr-defined]

    app = QApplication(sys.argv)

    app.setWindowIcon(QIcon(_ICON_PATH))

    show_waiting(3)

    window = SetupWindow()
    window.show()
    if project_path is not None:
        _path = project_path
        _overwrite = overwrite
        QTimer.singleShot(
            0, lambda: window.orchestrator.open_project(_path, overwrite=_overwrite)
        )
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
