"""ChemUnited controls implemented with native Qt Widgets.

Small adapters keep the application's icon-aware constructors and convenience
signals while all rendering, input, menus, and accessibility belong to Qt.
"""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QGuiApplication,
    QIcon,
    QIconEngine,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QListWidget,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStyle,
    QTableWidget,
    QTextBrowser,
    QToolButton,
    QTreeWidget,
    QVBoxLayout,
)


class Theme(Enum):
    AUTO = "Auto"
    LIGHT = "Light"
    DARK = "Dark"


class _ThemeConfig(QObject):
    themeChangedFinished = Signal()
    themeMode = "themeMode"

    def __init__(self):
        super().__init__()
        self.mode = Theme.AUTO
        self.path: Path | None = None

    def get(self, item):
        return self.mode

    def set(self, item, value, save=False):
        setTheme(value, save=save)

    def load(self, path):
        self.path = Path(path)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.mode = Theme(data.get("QFluentWidgets", {}).get("ThemeMode", "Auto"))
        except (OSError, ValueError, TypeError, AttributeError):
            self.mode = Theme.AUTO

    def save(self):
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(
                    {"QFluentWidgets": {"ThemeMode": self.mode.value}}, indent=2
                ),
                encoding="utf-8",
            )


qconfig = _ThemeConfig()


def setTheme(theme, save=False):
    qconfig.mode = theme if isinstance(theme, Theme) else Theme(theme)
    if save:
        qconfig.save()
    qconfig.themeChangedFinished.emit()


def isDarkTheme():
    if qconfig.mode != Theme.AUTO:
        return qconfig.mode == Theme.DARK
    return bool(
        QGuiApplication.instance()
        and QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    )


def themeColor():
    return QColor("#0078d4")


class _ResourceIconEngine(QIconEngine):
    """Resolve themed resource paths when painting an existing icon."""

    def __init__(self, source, theme):
        super().__init__()
        self._source = source
        self._theme = theme

    def clone(self):
        return _ResourceIconEngine(self._source, self._theme)

    def paint(self, painter, rect, mode, state):
        QIcon(self._source.path(self._theme)).paint(
            painter, rect, Qt.AlignmentFlag.AlignCenter, mode, state
        )

    def pixmap(self, size, mode, state):
        pixmap = QPixmap(size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            self.paint(painter, pixmap.rect(), mode, state)
        finally:
            painter.end()
        return pixmap


class IconBase:
    def icon(self, theme=Theme.AUTO, color=None):
        return QIcon(_ResourceIconEngine(self, theme))

    def render(self, painter, rect, theme=Theme.AUTO, color=None):
        self.icon(theme, color).paint(
            painter, rect.toRect() if hasattr(rect, "toRect") else rect
        )


class AppIcon(IconBase, Enum):
    ACCEPT = "SP_DialogApplyButton"
    ACCEPT_MEDIUM = "SP_DialogApplyButton"
    ADD = "SP_FileDialogNewFolder"
    APPLICATION = "SP_ComputerIcon"
    BROOM = "SP_DialogResetButton"
    BRUSH = "SP_DialogResetButton"
    CANCEL = "SP_DialogCancelButton"
    CANCEL_MEDIUM = "SP_DialogCancelButton"
    CHAT = "SP_MessageBoxInformation"
    CHEVRON_DOWN_MED = "SP_ArrowDown"
    CHEVRON_RIGHT_MED = "SP_ArrowRight"
    CLOSE = "SP_DialogCloseButton"
    CONNECT = "SP_DriveNetIcon"
    COPY = "SP_FileLinkIcon"
    DELETE = "SP_TrashIcon"
    DOCUMENT = "SP_FileIcon"
    DOWNLOAD = "SP_ArrowDown"
    EDIT = "SP_FileDialogDetailedView"
    FOLDER = "SP_DirIcon"
    INFO = "SP_MessageBoxInformation"
    LIBRARY = "SP_DirHomeIcon"
    LINK = "SP_FileLinkIcon"
    MESSAGE = "SP_MessageBoxInformation"
    MORE = "SP_TitleBarMenuButton"
    MOVIE = "SP_MediaPlay"
    PALETTE = "SP_DesktopIcon"
    PAUSE = "SP_MediaPause"
    PLAY = "SP_MediaPlay"
    REMOVE = "SP_DialogDiscardButton"
    ROBOT = "SP_ComputerIcon"
    SAVE = "SP_DialogSaveButton"
    SAVE_AS = "SP_DialogSaveButton"
    SEARCH = "SP_FileDialogContentsView"
    SETTING = "SP_FileDialogDetailedView"
    SKIP_BACK = "SP_MediaSkipBackward"
    STOP = "SP_MediaStop"
    SYNC = "SP_BrowserReload"
    VIEW = "SP_FileDialogContentsView"

    def icon(self, theme=Theme.AUTO, color=None):
        app = QApplication.instance()
        return (
            app.style().standardIcon(getattr(QStyle.StandardPixmap, self.value))
            if app
            else QIcon()
        )


def _to_icon(value):
    if isinstance(value, QIcon):
        return value
    if isinstance(value, IconBase):
        return value.icon()
    return QIcon(value) if value else QIcon()


class _IconMixin:
    def setIcon(self, icon):
        super().setIcon(_to_icon(icon))


class PushButton(_IconMixin, QPushButton):
    def __init__(self, *args, icon=None, text=None, parent=None):
        args = list(args)
        if args and isinstance(args[0], (IconBase, QIcon)):
            icon = args.pop(0)
        if args and isinstance(args[0], str):
            text = args.pop(0)
        if args:
            parent = args.pop(0)
        super().__init__(text or "", parent)
        if icon is not None:
            self.setIcon(icon)


PrimaryPushButton = PushButton
TransparentPushButton = PushButton


class ToolButton(_IconMixin, QToolButton):
    def __init__(self, *args, icon=None, parent=None):
        args = list(args)
        if args and isinstance(args[0], (IconBase, QIcon)):
            icon = args.pop(0)
        if args:
            parent = args.pop(0)
        super().__init__(parent)
        if icon is not None:
            self.setIcon(icon)


TransparentToolButton = ToolButton


class Action(_IconMixin, QAction):
    def __init__(self, *args, icon=None, text=None, parent=None, **kwargs):
        args = list(args)
        if args and isinstance(args[0], (IconBase, QIcon)):
            icon = args.pop(0)
        if args and isinstance(args[0], str):
            text = args.pop(0)
        if args:
            parent = args.pop(0)
        super().__init__(text or "", parent, **kwargs)
        if icon is not None:
            self.setIcon(icon)


class RoundMenu(QMenu):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._action_refs = []

    def addAction(self, *args):
        if args and isinstance(args[0], IconBase):
            args = (_to_icon(args[0]), *args[1:])
        if args and isinstance(args[0], QAction):
            self._action_refs.append(args[0])
        return super().addAction(*args)

    def clear(self):
        super().clear()
        self._action_refs.clear()

    def removeAction(self, action):
        super().removeAction(action)
        self._action_refs = [item for item in self._action_refs if item is not action]


class LineEdit(QLineEdit):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setClearButtonEnabled(True)


class SearchLineEdit(LineEdit):
    searchSignal = Signal(str)
    clearSignal = Signal()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.returnPressed.connect(lambda: self.searchSignal.emit(self.text()))
        self.textChanged.connect(
            lambda text: self.clearSignal.emit() if not text else None
        )


class PasswordLineEdit(LineEdit):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setEchoMode(QLineEdit.EchoMode.Password)


class ComboBox(QComboBox):
    def addItem(self, text, icon=None, userData=None):
        if icon is None:
            return super().addItem(text, userData)
        return super().addItem(_to_icon(icon), text, userData)


class EditableComboBox(ComboBox):
    textEdited = Signal(str)
    returnPressed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.lineEdit().textEdited.connect(self.textEdited)
        self.lineEdit().returnPressed.connect(self.returnPressed)

    def setPlaceholderText(self, text):
        if self.lineEdit() is not None:
            self.lineEdit().setPlaceholderText(text)

    def text(self):
        return self.currentText()

    def setText(self, text):
        self.setCurrentText(text)


class SwitchButton(QCheckBox):
    checkedChanged = Signal(bool)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.toggled.connect(self.checkedChanged)
        self.toggled.connect(self._update_text)

    def setOnText(self, text):
        self._onText = text
        self._update_text()

    def setOffText(self, text):
        self._offText = text
        self._update_text()

    def getOnText(self):
        return getattr(self, "_onText", "On")

    def getOffText(self):
        return getattr(self, "_offText", "Off")

    def _update_text(self, *args):
        self.setText(self.getOnText() if self.isChecked() else self.getOffText())


class StrongBodyLabel(QLabel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        font = self.font()
        font.setBold(True)
        self.setFont(font)

    def setTextColor(self, light, dark):
        if not hasattr(self, "_textColors"):
            qconfig.themeChangedFinished.connect(self._applyTextColor)
        self._textColors = (light, dark)
        self._applyTextColor()

    def _applyTextColor(self):
        light, dark = self._textColors
        self.setStyleSheet(f"color: {dark if isDarkTheme() else light};")


class ToggleButton(PushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setCheckable(True)


class IndeterminateProgressRing(QProgressBar):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRange(0, 0)
        self.setTextVisible(False)

    def start(self):
        self.setRange(0, 0)
        self.show()

    def stop(self):
        self.hide()


class FlowLayout(QLayout):
    """Lay out choice buttons in rows that wrap with the available width."""

    def __init__(self, parent=None, needAni=False):
        super().__init__(parent)
        self._items = []
        self.setSpacing(6)

    def setHorizontalSpacing(self, spacing):
        self.setSpacing(spacing)

    def setVerticalSpacing(self, spacing):
        self.setSpacing(spacing)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < self.count() else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < self.count() else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        )

    def _arrange(self, rect, measure):
        margins = self.contentsMargins()
        area = rect.adjusted(
            margins.left(), margins.top(), -margins.right(), -margins.bottom()
        )
        x, y, height = area.x(), area.y(), 0
        for item in self._items:
            size = item.sizeHint()
            if x + size.width() > area.right() + 1 and height:
                x, y, height = area.x(), y + height + self.spacing(), 0
            if not measure:
                item.setGeometry(QRect(QPoint(x, y), size))
            x += size.width() + self.spacing()
            height = max(height, size.height())
        return y + height - rect.y() + margins.bottom()


class ScrollArea(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

    def enableTransparentBackground(self):
        self.setStyleSheet("QScrollArea { background: transparent; border: 0; }")
        self.viewport().setAutoFillBackground(False)


class CardWidget(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)


BodyLabel = QLabel
CaptionLabel = QLabel
CheckBox = QCheckBox
SpinBox = QSpinBox
DoubleSpinBox = QDoubleSpinBox
ListWidget = QListWidget
TableWidget = QTableWidget
TreeWidget = QTreeWidget
TextBrowser = QTextBrowser
Slider = QSlider
SmoothScrollArea = ScrollArea


class InfoBarPosition(Enum):
    TOP = 0
    TOP_RIGHT = 1
    BOTTOM = 2
    BOTTOM_RIGHT = 3


class InfoBar(QFrame):
    """Non-modal, dismissible messages that never interrupt an operation."""

    def __init__(
        self, title, content, parent=None, duration=3000, severity="info", **kwargs
    ):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setAutoFillBackground(True)
        layout = QHBoxLayout(self)
        label = QLabel(f"<b>{title}</b><br>{content}", self)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setText(f"{title}\n{content}")
        label.setWordWrap(True)
        layout.addWidget(label, 1)
        close = QPushButton("×", self)
        close.setAccessibleName("Dismiss notification")
        close.clicked.connect(self.close)
        layout.addWidget(close)
        self.setToolTip(severity.capitalize())
        width = min(520, max(240, parent.width() - 32)) if parent else 420
        self.setFixedWidth(width)
        self.adjustSize()
        self.move(max(8, parent.width() - width - 16) if parent else 16, 16)
        self.show()
        self.raise_()
        if duration > 0:
            QTimer.singleShot(duration, self.close)

    @classmethod
    def info(cls, title, content, **kwargs):
        return cls(title, content, severity="info", **kwargs)

    @classmethod
    def success(cls, title, content, **kwargs):
        return cls(title, content, severity="success", **kwargs)

    @classmethod
    def warning(cls, title, content, **kwargs):
        return cls(title, content, severity="warning", **kwargs)

    @classmethod
    def error(cls, title, content, **kwargs):
        return cls(title, content, severity="error", **kwargs)


class StateToolTip(QFrame):
    def __init__(self, title, content, parent=None):
        super().__init__(parent)
        self.setAutoFillBackground(True)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        self.titleLabel = StrongBodyLabel(title, self)
        self.contentLabel = QLabel(content, self)
        self.contentLabel.setWordWrap(True)
        self.progressBar = QProgressBar(self)
        self.progressBar.setRange(0, 0)
        layout.addWidget(self.titleLabel)
        layout.addWidget(self.contentLabel)
        layout.addWidget(self.progressBar)
        self.setFixedWidth(320)

    def setTitle(self, title):
        self.titleLabel.setText(title)

    def setContent(self, content):
        self.contentLabel.setText(content)
        self.adjustSize()

    def setState(self, state):
        self.progressBar.setRange(0, 100 if state else 0)
        if state:
            self.progressBar.setValue(100)
            QTimer.singleShot(1200, self.close)


from .navigation import (  # noqa: E402,F401
    NavigationInterface,
    NavigationItemPosition,
    NavigationTreeWidget,
    SegmentedWidget,
)
