from PySide6.QtWidgets import QWidget
from pytestqt.qtbot import QtBot

from chemunited.shared.widgets.qt_widgets import AppIcon
from chemunited.shared.widgets.segment_widget import SegmentWindow


def test_segment_window_emits_widget_name_when_switching(qtbot: QtBot):
    window = SegmentWindow(None)
    first = QWidget()
    second = QWidget()
    qtbot.addWidget(window)

    window.addSubInterface(first, "first_page", "First", AppIcon.EDIT)
    window.addSubInterface(second, "second_page", "Second", AppIcon.VIEW)

    with qtbot.waitSignal(window.current_widget_changed, timeout=1000) as signal:
        window.switchTo(second)

    assert signal.args == ["second_page"]
    assert window.pivot.currentItem() is window.pivot.items["second_page"]
