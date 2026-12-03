"""Native Qt navigation controls for editor panels and application pages."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


class NavigationItemPosition(Enum):
    TOP = 0
    SCROLL = 1
    BOTTOM = 2


class NavigationTreeWidget(QToolButton):
    def __init__(self, icon=None, text="", isSelectable=True, parent=None):
        super().__init__(parent)
        from .qt_widgets import _to_icon

        self.setText(text)
        self.setIcon(_to_icon(icon))
        self.setCheckable(isSelectable)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setMinimumHeight(36)
        self._expanded = True

    @property
    def isSelected(self):
        return self.isChecked()

    def setSelected(self, selected):
        self.setChecked(selected and self.isCheckable())

    def setExpanded(self, expanded):
        self._expanded = expanded

    def isExpanded(self):
        return self._expanded

    def setCompact(self, compact):
        self.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonIconOnly
            if compact
            else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )


@dataclass
class _NavigationEntry:
    widget: QWidget


class NavigationInterface(QFrame):
    displayModeChanged = Signal()

    def __init__(self, parent=None, showMenuButton=True, **kwargs):
        super().__init__(parent)
        self.items = {}
        self.panel = self
        self._currentRouteKey = None
        self._expandWidth = 220
        self._expanded = False
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(2)
        self.menuButton = QToolButton(self)
        self.menuButton.setText("☰")
        self.menuButton.setAccessibleName("Toggle navigation")
        self.menuButton.setToolTip("Toggle navigation")
        self.menuButton.clicked.connect(lambda: self.setExpanded(not self._expanded))
        self.menuButton.setVisible(showMenuButton)
        self._layout.addWidget(self.menuButton)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(scroll)
        self._top = QVBoxLayout(content)
        self._top.setContentsMargins(0, 0, 0, 0)
        self._top.setSpacing(2)
        self._top.addStretch()
        scroll.setWidget(content)
        self._layout.addWidget(scroll, 1)
        self._bottom = QVBoxLayout()
        self._bottom.setSpacing(2)
        self._layout.addLayout(self._bottom)
        self.setFixedWidth(56)

    def setExpandWidth(self, width):
        self._expandWidth = width
        if self._expanded:
            self.setFixedWidth(width)

    def setMenuButtonVisible(self, visible):
        self.menuButton.setVisible(visible)

    def setExpanded(self, expanded):
        self._expanded = expanded
        self.setFixedWidth(self._expandWidth if expanded else 56)
        for entry in self.items.values():
            if isinstance(entry.widget, NavigationTreeWidget):
                entry.widget.setCompact(not expanded)
        self.displayModeChanged.emit()

    def expand(self, useAni=True):
        self.setExpanded(True)

    def collapse(self, useAni=True):
        self.setExpanded(False)

    def addItem(
        self,
        routeKey,
        icon,
        text,
        onClick=None,
        position=NavigationItemPosition.TOP,
        tooltip=None,
        selectable=True,
        **kwargs,
    ):
        widget = NavigationTreeWidget(icon, text, selectable)
        return self.addWidget(routeKey, widget, onClick, position, tooltip)

    def addWidget(
        self,
        routeKey,
        widget,
        onClick=None,
        position=NavigationItemPosition.TOP,
        tooltip=None,
        **kwargs,
    ):
        if routeKey in self.items:
            raise ValueError(f"Duplicate navigation route: {routeKey}")
        self.items[routeKey] = _NavigationEntry(widget)
        widget.setProperty("routeKey", routeKey)
        widget.setToolTip(tooltip or routeKey)
        layout = (
            self._bottom if position == NavigationItemPosition.BOTTOM else self._top
        )
        layout.insertWidget(
            layout.count() if layout is self._bottom else layout.count() - 1, widget
        )
        if isinstance(widget, NavigationTreeWidget):
            widget.setCompact(not self._expanded)

        def activate(*args):
            if isinstance(widget, NavigationTreeWidget) and widget.isCheckable():
                self.setCurrentItem(routeKey)
            if onClick is not None:
                onClick()

        widget.clicked.connect(activate)
        return widget

    def addSeparator(self, position=NavigationItemPosition.TOP):
        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.HLine)
        layout = (
            self._bottom if position == NavigationItemPosition.BOTTOM else self._top
        )
        layout.insertWidget(max(0, layout.count() - 1), line)

    def addItemHeader(self, text):
        from PySide6.QtWidgets import QLabel

        label = QLabel(text, self)
        self._top.insertWidget(max(0, self._top.count() - 1), label)
        return label

    def setCurrentItem(self, routeKey):
        self._currentRouteKey = routeKey
        for key, entry in self.items.items():
            if isinstance(entry.widget, NavigationTreeWidget):
                entry.widget.setSelected(key == routeKey)

    def widget(self, routeKey):
        entry = self.items.get(routeKey)
        return entry.widget if entry else None

    def removeWidget(self, routeKey):
        entry = self.items.pop(routeKey, None)
        if entry:
            self._top.removeWidget(entry.widget)
            self._bottom.removeWidget(entry.widget)
            entry.widget.hide()
            entry.widget.deleteLater()


class SegmentedWidget(QFrame):
    currentItemChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = {}
        self._currentRouteKey = None
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

    def addItem(self, routeKey, text, onClick=None, icon=None):
        from .qt_widgets import _to_icon

        button = QPushButton(text, self)
        button.setCheckable(True)
        button.setIcon(_to_icon(icon))
        self.items[routeKey] = button
        self._group.addButton(button)
        self._layout.addWidget(button)

        def activate():
            self.setCurrentItem(routeKey)
            if onClick is not None:
                onClick()

        button.clicked.connect(activate)
        if self._currentRouteKey is None:
            self.setCurrentItem(routeKey)
        return button

    def setCurrentItem(self, routeKey):
        self.items[routeKey].setChecked(True)
        if self._currentRouteKey != routeKey:
            self._currentRouteKey = routeKey
            self.currentItemChanged.emit(routeKey)

    def currentItem(self):
        return self.items.get(self._currentRouteKey)

    def removeItem(self, routeKey):
        button = self.items.pop(routeKey, None)
        if button:
            self._group.removeButton(button)
            self._layout.removeWidget(button)
            button.deleteLater()
        if self._currentRouteKey == routeKey:
            self._currentRouteKey = None
            if self.items:
                self.setCurrentItem(next(iter(self.items)))
