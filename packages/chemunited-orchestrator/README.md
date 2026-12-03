# ChemUnited

Desktop app for building chemical process workflows as visual flowsheets, simulating them, and running them on real automated hardware via device APIs — unifying `chemunited-core`, `chemunited-sim`, and `chemunited-workflow` in one project-based UI.

## Install

**Windows only.** Download `windows_installer.bat` from the [latest release](https://github.com/automatedchemistry/chemunited-orchestrator/releases/latest) and double-click it. It installs Python and ChemUnited into your own user folder (no admin rights needed) and adds a "ChemUnited" shortcut to your Desktop. Re-running it later upgrades to the latest release.

## Testing the PySide6 migration

From the workspace root on branch `test/pyside6-no-fluent`:

```powershell
uv sync --all-extras
uv run --package chemunited chemunited
```

The desktop app uses PySide6 and native Qt controls. PyQt5, Fluent Widgets,
the frameless-window package, and QScintilla are no longer required. The Monaco
editor uses the QtWebEngine included with PySide6. Windows and dialogs use the
operating system's title bars; navigation and controls follow Qt's native style.

Run the app tests and build distributable Python packages from the workspace root:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
uv run --package chemunited pytest packages/chemunited-orchestrator/tests
uv build --package chemunited --out-dir dist/pyside6
```

Resource changes require recompilation with
[`pyside6-rcc`](https://doc.qt.io/qtforpython-6/tools/pyside-rcc.html):

```powershell
uv run pyside6-rcc packages/chemunited-orchestrator/src/chemunited/shared/resources/resources_rc.qrc -o packages/chemunited-orchestrator/src/chemunited/shared/resources/resources_rc.py
```

## Documentation

Full documentation is available at:
**https://chemunited-docs.readthedocs.io/en/latest/**

## License

MIT — see [LICENSE](LICENSE).
