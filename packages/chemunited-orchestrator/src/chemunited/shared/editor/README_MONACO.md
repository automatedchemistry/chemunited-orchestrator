# Monaco Editor integration

The desktop app uses Monaco through PySide6 `QWebEngineView` and `QWebChannel`.
PySide6 supplies QtWebEngine; installing the app installs everything required.
QScintilla and the former editor selection setting have been removed.

## Entry points

```python
from chemunited.shared.editor import (
    get_editor_class,
    get_script_editor_class,
    get_process_editor_window_class,
)
```

These return `MonacoEditorBase`, `MonacoScriptEditor`, and
`MonacoProcessScriptEditorWindow`, respectively. The process editor provides
multiple file tabs, autosave, method locking, and command/parameter insertion.

## JavaScript bridge

- Decorate bridge methods with `PySide6.QtCore.Slot` so QWebChannel exposes them.
- Declare a slot result type when JavaScript expects a return value.
- `QWebEnginePage` and `QWebEngineSettings` live in `PySide6.QtWebEngineCore`;
  `QWebEngineView` lives in `PySide6.QtWebEngineWidgets`.
- Use the PySide6 `runJavaScript(script, worldId, callback)` overload for callbacks.
  Serialize structured return values with `JSON.stringify` when a stable Python
  result type is required.
- The bridge maintains synchronous content caches because JavaScript calls are
  asynchronous. Preserve save/dirty-state and method-lock behavior when changing it.

## Assets and themes

Monaco 0.22.3 remains vendored in `shared/resources/monaco/vs/`. This migration
keeps the existing bundle; upgrading Monaco is a separate change. HTML and
JavaScript files are packaged alongside the editor, so it works without a CDN.

Use `register_theme_observer` from `chemunited.shared.widgets.app_theme` for
editor content that must refresh after an application theme change. The Setup
window offers Follow System, Light, and Dark settings.

## Verification

From the workspace root:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
uv run --package chemunited pytest packages/chemunited-orchestrator/tests/qt/shared -k monaco
```

The Qt test fixtures disable GPU compositing for headless Chromium. The tests
cover bridge initialization, file content, autosave, tab behavior, drag/drop, and
method locking.

See the [Qt for Python WebEngine documentation](https://doc.qt.io/qtforpython-6/PySide6/QtWebEngineWidgets/index.html).
