"""User interactions that must survive replacement of the Fluent controls."""

import gc

from PySide6.QtCore import Qt

from chemunited.shared.icon import OrchestratorIcon
from chemunited.shared.widgets.qt_widgets import (
    Action,
    AppIcon,
    EditableComboBox,
    NavigationInterface,
    RoundMenu,
    SegmentedWidget,
    SwitchButton,
    Theme,
    qconfig,
    setTheme,
)


def test_manual_api_entry_emits_text_and_submit(qtbot):
    combo = EditableComboBox()
    qtbot.addWidget(combo)
    combo.show()
    combo.lineEdit().setFocus()
    with qtbot.waitSignal(combo.textEdited):
        qtbot.keyClicks(combo.lineEdit(), "http://localhost:8000")
    with qtbot.waitSignal(combo.returnPressed):
        qtbot.keyClick(combo.lineEdit(), Qt.Key.Key_Return)
    assert combo.text() == "http://localhost:8000"


def test_first_discovered_server_is_selected_with_a_placeholder(qtbot):
    combo = EditableComboBox()
    qtbot.addWidget(combo)
    combo.setPlaceholderText("Server address")
    with qtbot.waitSignal(combo.currentTextChanged) as signal:
        combo.addItem("http://localhost:8000")
    assert signal.args == ["http://localhost:8000"]
    assert combo.text() == "http://localhost:8000"


def test_menu_owns_actions_created_without_a_parent(qtbot):
    menu = RoundMenu()
    qtbot.addWidget(menu)
    menu.addAction(Action(AppIcon.SAVE, "Save"))
    gc.collect()
    assert [action.text() for action in menu.actions()] == ["Save"]
    with qtbot.waitSignal(menu.actions()[0].triggered):
        menu.actions()[0].trigger()


def test_navigation_click_selects_page_and_calls_handler(qtbot):
    navigation = NavigationInterface()
    qtbot.addWidget(navigation)
    selected = []
    first = navigation.addItem(
        "first", AppIcon.EDIT, "First", lambda: selected.append("first")
    )
    second = navigation.addItem(
        "second", AppIcon.VIEW, "Second", lambda: selected.append("second")
    )
    first.click()
    second.click()
    assert selected == ["first", "second"]
    assert not first.isChecked()
    assert second.isChecked()


def test_segment_buttons_emit_page_route(qtbot):
    tabs = SegmentedWidget()
    qtbot.addWidget(tabs)
    tabs.addItem("draw", "Draw")
    run = tabs.addItem("run", "Run")
    with qtbot.waitSignal(tabs.currentItemChanged) as signal:
        run.click()
    assert signal.args == ["run"]
    assert run.isChecked()


def test_switch_text_tracks_value(qtbot):
    switch = SwitchButton()
    qtbot.addWidget(switch)
    switch.setOnText("Enabled")
    switch.setOffText("Disabled")
    with qtbot.waitSignal(switch.checkedChanged) as signal:
        switch.click()
    assert signal.args == [True]
    assert switch.text() == "Enabled"


def test_theme_round_trips_existing_settings_format(tmp_path):
    config = tmp_path / "theme.json"
    original_path, original_mode = qconfig.path, qconfig.mode
    try:
        qconfig.load(config)
        setTheme(Theme.DARK, save=True)
        setTheme(Theme.LIGHT)
        qconfig.load(config)
        assert qconfig.get(qconfig.themeMode) == Theme.DARK
    finally:
        qconfig.path = original_path
        setTheme(original_mode)


def test_existing_resource_icon_repaints_after_theme_change(qtbot):
    original_mode = qconfig.mode
    try:
        setTheme(Theme.LIGHT)
        icon = OrchestratorIcon.CHEMICAL.icon()
        light = icon.pixmap(32, 32).toImage()
        setTheme(Theme.DARK)
        dark = icon.pixmap(32, 32).toImage()
        assert not light.isNull()
        assert light != dark
    finally:
        setTheme(original_mode)
