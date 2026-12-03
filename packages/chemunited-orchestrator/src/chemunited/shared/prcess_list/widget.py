from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QSizePolicy, QSpacerItem, QVBoxLayout

from chemunited.shared.widgets.qt_widgets import PushButton

from .list import ProcessList


class ProcessWidget(QFrame):
    """Concrete visual shell: wraps any ProcessList with a separator and button bar."""

    selection_changed = Signal(str)
    process_renamed = Signal(str, str)

    def __init__(self, process_list: ProcessList, parent=None) -> None:
        super().__init__(parent)
        self._list = process_list
        self._list.selection_changed.connect(self.selection_changed)  # type: ignore[attr-defined]
        self._list.process_renamed.connect(self.process_renamed)  # type: ignore[attr-defined]

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 10)
        self.main_layout.setSpacing(0)

        self.main_layout.addWidget(self._list, stretch=1)

        separator = QFrame(self)
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        separator.setFixedHeight(1)
        self.main_layout.addWidget(separator)

        self._btn_layout = QVBoxLayout()
        self._btn_layout.setContentsMargins(8, 6, 8, 6)
        self._btn_layout.setSpacing(4)
        self._btn_layout.addItem(
            QSpacerItem(0, 0, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        )
        self.main_layout.addLayout(self._btn_layout)

    def add_bottom_button(self, name: str, icon, tip: str, callable) -> PushButton:
        btn = PushButton(icon, name, self)
        btn.setToolTip(tip)
        btn.clicked.connect(callable)  # type: ignore[attr-defined]
        count = self._btn_layout.count()
        self._btn_layout.insertWidget(count - 1, btn, alignment=Qt.AlignCenter)  # type: ignore[attr-defined]
        return btn

    def add_separator(self) -> None:
        sep = QFrame(self)
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        sep.setFixedWidth(1)
        count = self._btn_layout.count()
        self._btn_layout.insertWidget(count - 1, sep, alignment=Qt.AlignCenter)  # type: ignore[attr-defined]

    def sync_list(self):
        self._list.sync()


if __name__ == "__main__":
    import sys

    from PySide6.QtWidgets import QApplication

    from chemunited.shared.widgets.qt_widgets import AppIcon

    class DemoList(ProcessList):
        def __init__(self, data, parent=None):
            super().__init__(data, parent)
            self.set_items_renameable(True)
            self.add_items_option("Remove", AppIcon.DELETE, "Remove this process")
            self._dispatch["Remove"] = self._on_remove

        def _on_remove(self, name: str):
            self.remove_process(name)  # type: ignore[attr-defined]

    app = QApplication(sys.argv)

    data = {"Calibration": None, "Clean": None, "React": None}
    lst = DemoList(data)
    widget = ProcessWidget(lst)

    widget.add_bottom_button(
        "Add",
        AppIcon.ADD,
        "Add a new process",
        lambda: lst.add_process(f"process_{len(data)}"),  # type: ignore[attr-defined]
    )
    widget.add_separator()
    widget.add_bottom_button(
        "Remove",
        AppIcon.DELETE,
        "Remove selected process",
        lambda: (
            lst.remove_process(lst.selected_name())  # type: ignore[attr-defined]
            if lst.selected_name()
            else None
        ),
    )

    widget.selection_changed.connect(lambda name: print(f"Selected: {name!r}"))  # type: ignore[attr-defined]
    widget.process_renamed.connect(  # type: ignore[attr-defined]
        lambda old, new: print(f"Renamed: {old!r} -> {new!r}")
    )

    widget.resize(320, 480)
    widget.show()
    sys.exit(app.exec())
