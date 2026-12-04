"""Tests for SetupWindow — adding a component via the orchestrator.

What is tested:
- add_component registers the component in orchestrator.components
- add_component places the component's graph item in the scene
- duplicate name raises ValueError
"""

import json
import sys
import threading
import zipfile
from pathlib import Path

import pytest
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QFileDialog, QMessageBox
from pytestqt.qtbot import QtBot
from qfluentwidgets import NavigationTreeWidget

import chemunited.setup as chemunited_setup
from chemunited import bundle
from chemunited.elements.component.component_parts.svg_layer import SvgLayer
from chemunited.mcp import McpServiceResult
from chemunited.orchestrator import project_file as project_file_module
from chemunited.project.recent import RecentProjectsStore
from chemunited.project.session import ProjectSession
from chemunited.setup import SetupWindow
from chemunited.shared.enums import SetupStepMode
from chemunited.utils.flowchem_listener import FLOWCHEM_SERVERS
from chemunited.utils.version_check import UpdateAvailable
from chemunited.windows_launcher import SHORTCUT_NAME, LauncherBuildError
from chemunited_core.common.enums import ConnectionType
from chemunited_core.compounds import COMPOUNDS, ChemicalEntity
from chemunited_core.figure_registry import clear_project_components


def _magnitude(value, unit: str) -> float:
    return float(value.to(unit).magnitude)


@pytest.fixture(autouse=True)
def reset_flowchem_servers():
    original_servers = dict(FLOWCHEM_SERVERS.servers)
    original_openapi = dict(FLOWCHEM_SERVERS.openapi)
    original_correspondent = dict(FLOWCHEM_SERVERS.correspondent)
    FLOWCHEM_SERVERS.servers = {}
    FLOWCHEM_SERVERS.openapi = {}
    FLOWCHEM_SERVERS.correspondent = {}
    yield
    FLOWCHEM_SERVERS.servers = original_servers
    FLOWCHEM_SERVERS.openapi = original_openapi
    FLOWCHEM_SERVERS.correspondent = original_correspondent


def test_create_shortcut_action_visible_on_windows(monkeypatch, qtbot: QtBot):
    monkeypatch.setattr(chemunited_setup, "IS_WINDOWS", True)

    window = SetupWindow()
    qtbot.addWidget(window)

    assert window.create_shortcut_action.isVisible()


def test_create_shortcut_action_hidden_outside_windows(monkeypatch, qtbot: QtBot):
    monkeypatch.setattr(chemunited_setup, "IS_WINDOWS", False)

    window = SetupWindow()
    qtbot.addWidget(window)

    assert not window.create_shortcut_action.isVisible()


def _installed_app(monkeypatch, tmp_path: Path, app_version: str) -> None:
    """Make this Python look like the Windows installer's."""
    python_dir = tmp_path / "python"
    python_dir.mkdir()
    marker = json.dumps({"app_version": app_version})
    (python_dir / bundle.MARKER).write_text(marker, encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(python_dir))


def test_create_shortcut_action_hidden_in_the_installed_app(
    monkeypatch, qtbot: QtBot, tmp_path
):
    monkeypatch.setattr(chemunited_setup, "IS_WINDOWS", True)
    _installed_app(monkeypatch, tmp_path, "2026.12.04")

    window = SetupWindow()
    qtbot.addWidget(window)

    assert not window.create_shortcut_action.isVisible()


def test_installed_app_updates_through_the_release_page(
    monkeypatch, qtbot: QtBot, tmp_path
):
    _installed_app(monkeypatch, tmp_path, "2026.12.04")
    opened: list[str] = []
    monkeypatch.setattr(chemunited_setup.webbrowser, "open", opened.append)
    window = SetupWindow()
    qtbot.addWidget(window)

    assert window._update_nav_item.toolTip() == "ChemUnited 2026.12.04"

    page = "https://github.com/o/r/releases/tag/v2026.12.18"
    window._on_updates_found(
        [UpdateAvailable("ChemUnited", "2026.12.04", "2026.12.18", page)]
    )
    window._on_update_clicked()

    assert "ChemUnited 2026.12.18 is available" in window._update_nav_item.toolTip()
    assert window._update_nav_item.isEnabled()
    assert opened == [page]


def test_pip_install_updates_through_pip(monkeypatch, qtbot: QtBot):
    shown: list[list] = []

    class FakeDialog:
        def __init__(self, updates, parent=None) -> None:
            shown.append(updates)

        def exec_(self) -> int:
            return 0

    monkeypatch.setattr("chemunited.utils.update_dialog.UpdateDialog", FakeDialog)
    window = SetupWindow()
    qtbot.addWidget(window)
    updates = [UpdateAvailable("chemunited-workflow", "0.1.14", "0.1.15")]

    window._on_updates_found(updates)
    window._on_update_clicked()

    assert "chemunited-workflow  0.1.14 → 0.1.15" in window._update_nav_item.toolTip()
    assert shown == [updates]


class TestAddComponent:
    @pytest.fixture
    def window(self, qtbot: QtBot):
        w = SetupWindow()
        qtbot.addWidget(w)
        w.show()
        qtbot.waitExposed(w)
        return w

    def test_component_registered_in_orchestrator(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="HPLCPump",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )

        assert "HPLCPump" in window.orchestrator.components

    def test_component_graph_item_in_scene(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="HPLCPump",
            figure="HPLCPump",
            position=(100.0, 100.0),
        )

        component = window.orchestrator.components["HPLCPump"]
        scene_items = window.scene_attribute.items()
        assert component.graph in scene_items

    def test_component_string_quantities_are_validated(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="FlowReactor",
            figure="FlowReactor",
            position=(0.0, 0.0),
            length="100 mm",
            diameter="1 mm",
        )

        component = window.orchestrator.components["FlowReactor"]
        assert component.inf.length.to_base_units().magnitude == pytest.approx(0.1)
        assert component.inf.diameter.to_base_units().magnitude == pytest.approx(0.001)

    def test_gantry3d_component_restores_movement_ports(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="gantry",
            figure="Gantry3D",
            position=(0.0, 0.0),
            connections_number=6,
        )

        component = window.orchestrator.components["gantry"]
        assert component.inf.figure == "Gantry3D"
        assert len(component.inf.ports_by_number) == 7

    def test_photoreactor_restores_flow_ports(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="photo reactor",
            figure="PhotoReactor",
            position=(0.0, 0.0),
        )

        component = window.orchestrator.components["photo reactor"]
        assert component.inf.figure == "PhotoReactor"
        assert set(component.inf.ports_by_number) == {1, 2}
        assert component.inf.ports_by_number[1].category == ConnectionType.HYDRAULIC
        assert component.inf.ports_by_number[2].category == ConnectionType.HYDRAULIC

    def test_thermal_controls_restore_heat_ports(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="peltier",
            figure="PeltierCoolerTemperatureControl",
            position=(0.0, 0.0),
        )
        window.orchestrator.add_component(
            name="chiller",
            figure="TemperatureControl",
            position=(100.0, 0.0),
        )

        peltier = window.orchestrator.components["peltier"]
        chiller = window.orchestrator.components["chiller"]
        assert set(peltier.inf.ports_by_number) == {1}
        assert peltier.inf.ports_by_number[1].category == ConnectionType.HEAT
        assert set(chiller.inf.ports_by_number) == {1}
        assert chiller.inf.ports_by_number[1].category == ConnectionType.HEAT

    def test_pressure_control_restores_pressure_port(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="PressureControl",
            figure="PressureControl",
            position=(0.0, 0.0),
        )

        component = window.orchestrator.components["PressureControl"]
        assert set(component.inf.ports_by_number) == {1}
        assert component.inf.ports_by_number[1].category == ConnectionType.HYDRAULIC

    def test_duplicate_name_is_handled(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="HPLCPump",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )

        window.orchestrator.add_component(
            name="HPLCPump",
            figure="HPLCPump",
            position=(50.0, 50.0),
        )

        assert len(window.orchestrator.components) == 1

    def test_project_menu_shortcuts(self, window: SetupWindow):
        assert isinstance(window.project_menu_button, NavigationTreeWidget)
        assert (
            window.navigationInterface.widget("project_menu")
            is window.project_menu_button
        )
        assert window.load_project_action.shortcut() == QKeySequence("Ctrl+A")
        assert window.refresh_project_action.text() == "Refresh Project"
        assert not window.refresh_project_action.isEnabled()
        assert window.mcp_project_action.text() == "Enable MCP"
        assert not window.mcp_project_action.isEnabled()
        assert window.save_project_action.shortcut() == QKeySequence.Save

    def test_shortcut_dialog_cancellation_does_nothing(
        self, window: SetupWindow, monkeypatch
    ):
        window.create_shortcut_action.setVisible(True)
        monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_args: "")

        def unexpected_build(*_args):
            raise AssertionError("BAT builder should not run after cancellation")

        monkeypatch.setattr(chemunited_setup, "build_launcher", unexpected_build)

        window.create_shortcut_action.trigger()

        assert window.create_shortcut_action.isEnabled()

    def test_existing_shortcut_is_not_replaced_without_confirmation(
        self, window: SetupWindow, tmp_path, monkeypatch
    ):
        shortcut_path = tmp_path / SHORTCUT_NAME
        shortcut_path.write_bytes(b"existing")
        monkeypatch.setattr(
            QFileDialog, "getExistingDirectory", lambda *_args: str(tmp_path)
        )
        monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.No)

        def unexpected_build(*_args):
            raise AssertionError("BAT builder should not run after overwrite rejection")

        monkeypatch.setattr(chemunited_setup, "build_launcher", unexpected_build)

        window.create_shortcut_action.trigger()

        assert shortcut_path.read_bytes() == b"existing"

    def test_create_desktop_shortcut_builds_with_running_environment_and_icon(
        self, window: SetupWindow, tmp_path, monkeypatch
    ):
        window.create_shortcut_action.setVisible(True)
        shortcut_path = tmp_path / SHORTCUT_NAME
        shortcut_path.write_bytes(b"existing")
        launcher_path = tmp_path / "chemunited.bat"
        calls = {}
        messages = []

        monkeypatch.setattr(
            QFileDialog, "getExistingDirectory", lambda *_args: str(tmp_path)
        )
        monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.Yes)
        monkeypatch.setattr(
            QMessageBox, "information", lambda *_args: messages.append(_args)
        )

        def fake_build(project_root, venv_dir):
            calls["build"] = (project_root, venv_dir)
            return launcher_path

        def fake_create(shortcut, launcher, icon, *, working_directory):
            calls["shortcut"] = (shortcut, launcher, icon, working_directory)
            shortcut.write_bytes(b"new shortcut")
            return shortcut

        monkeypatch.setattr(chemunited_setup, "build_launcher", fake_build)
        monkeypatch.setattr(chemunited_setup, "create_windows_shortcut", fake_create)

        window.create_shortcut_action.trigger()

        assert calls["build"] == (chemunited_setup.PROJECT_ROOT, Path(sys.prefix))
        assert calls["shortcut"] == (
            shortcut_path,
            launcher_path,
            chemunited_setup.ICON_PATH,
            chemunited_setup.PROJECT_ROOT,
        )
        assert shortcut_path.read_bytes() == b"new shortcut"
        assert messages
        assert window.create_shortcut_action.isEnabled()

    def test_shortcut_build_error_is_shown_and_action_is_reenabled(
        self, window: SetupWindow, tmp_path, monkeypatch
    ):
        window.create_shortcut_action.setVisible(True)
        missing_path = tmp_path / "missing" / "chemunited.exe"
        errors = []
        monkeypatch.setattr(
            QFileDialog, "getExistingDirectory", lambda *_args: str(tmp_path)
        )

        def fake_build(*_args):
            raise LauncherBuildError([missing_path])

        monkeypatch.setattr(chemunited_setup, "build_launcher", fake_build)
        monkeypatch.setattr(
            QMessageBox, "critical", lambda *_args: errors.append(_args)
        )

        window.create_shortcut_action.trigger()

        assert errors
        assert str(missing_path) in errors[0][-1]
        assert window.create_shortcut_action.isEnabled()

    def test_setup_step_mode_accepts_enum_and_name_strings(self):
        assert (
            SetupWindow._setup_step_mode(SetupStepMode.DESIGN) == SetupStepMode.DESIGN
        )
        assert SetupWindow._setup_step_mode("PROTOCOLS") == SetupStepMode.PROTOCOLS
        assert SetupWindow._setup_step_mode("not-a-step") is None

    def test_mcp_project_action_is_disabled_without_project(self, window: SetupWindow):
        window.update_project_actions()

        assert not window.mcp_project_action.isEnabled()
        assert (
            window.mcp_project_action.toolTip()
            == "Load or create a project before enabling MCP."
        )

    def test_mcp_project_action_starts_and_stops_service(
        self, window: SetupWindow, tmp_path
    ):
        class DummyMcpService:
            def __init__(self):
                self.is_running = False
                self.url = None

            def start(self):
                self.is_running = True
                self.url = "http://127.0.0.1:8765/mcp"
                return McpServiceResult(True, "started", self.url)

            def stop(self):
                self.is_running = False
                return McpServiceResult(True, "stopped")

        window.orchestrator.working_dir = tmp_path
        window.mcp_service = DummyMcpService()

        window.update_project_actions()
        assert window.mcp_project_action.isEnabled()

        window.toggle_mcp_service()

        assert window.mcp_project_action.isChecked()
        assert window.mcp_project_action.text() == "Disable MCP"
        assert (
            window.mcp_project_action.toolTip()
            == "Project MCP: http://127.0.0.1:8765/mcp"
        )

        window.toggle_mcp_service()

        assert not window.mcp_project_action.isChecked()
        assert window.mcp_project_action.text() == "Enable MCP"

    def test_association_merges_dynamic_flowchem_commands(
        self, window: SetupWindow, monkeypatch
    ):
        window.orchestrator.add_component(
            name="PumpA",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )
        FLOWCHEM_SERVERS.register_openapi(
            "http://127.0.0.1:9",
            {
                "paths": {
                    "/Pump/device/prime": {
                        "put": {
                            "parameters": [{"name": "volume", "in": "query"}],
                        }
                    }
                }
            },
        )
        syncs: list[bool] = []
        monkeypatch.setattr(
            window.command_list,
            "sync_protocols",
            lambda *args, **kwargs: syncs.append(True),
        )

        window.orchestrator.associate_component(
            "PumpA",
            "http://127.0.0.1:9/Pump/device",
            validate_object=False,
        )

        command_class = window.orchestrator.components["PumpA"].protocols.commands[
            "prime"
        ]
        assert command_class.model_fields["command"].default == "prime"
        assert command_class.model_fields["method"].default == "PUT"
        assert command_class.model_fields["volume"].annotation is str
        assert syncs

    def test_disassociation_restores_default_commands(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="PumpA",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )
        FLOWCHEM_SERVERS.register_openapi(
            "http://127.0.0.1:9",
            {"paths": {"/Pump/device/prime": {"put": {}}}},
        )
        window.orchestrator.associate_component(
            "PumpA",
            "http://127.0.0.1:9/Pump/device",
            validate_object=False,
        )

        window.orchestrator.disassociate_component("PumpA")

        commands = window.orchestrator.components["PumpA"].protocols.commands
        assert "prime" not in commands
        assert {"is-pumping", "infuse", "stop"} <= set(commands)

    def test_build_connectivity_data_writes_new_format(self, window: SetupWindow):
        window.orchestrator._session = ProjectSession()
        window.orchestrator.add_component(
            name="PumpA",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )
        window.orchestrator.add_component(
            name="PumpB",
            figure="HPLCPump",
            position=(100.0, 0.0),
        )
        FLOWCHEM_SERVERS.register_openapi(
            "http://127.0.0.1:9", {"paths": {"/Pump/device/prime": {"put": {}}}}
        )
        window.orchestrator.associate_component(
            "PumpA",
            "http://127.0.0.1:9/Pump/device",
            validate_object=False,
        )

        data = window.orchestrator._build_connectivity_data()

        assert "server_url" not in data
        associations = {
            a["component"]: a["component_url"] for a in data["associations"]
        }
        assert associations["PumpA"] == "http://127.0.0.1:9/Pump/device"
        assert associations["PumpB"] == ""

    def test_project_open_restores_dynamic_flowchem_commands(
        self, window: SetupWindow, tmp_path
    ):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpA",
                        "figure": "HPLCPump",
                        "position": [0.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        session.save_connectivity(
            {
                "server_url": "http://127.0.0.1:9",
                "associations": [
                    {
                        "component": "PumpA",
                        "component_url": "Pump/device",
                    }
                ],
            }
        )
        FLOWCHEM_SERVERS.register_openapi(
            "http://127.0.0.1:9",
            {"paths": {"/Pump/device/prime": {"put": {}}}},
        )

        window.orchestrator.open_project(tmp_path / "demo")

        commands = window.orchestrator.components["PumpA"].protocols.commands
        assert "prime" in commands

    def test_project_open_restores_dynamic_flowchem_commands_new_format(
        self, window: SetupWindow, tmp_path
    ):
        """New associations.json format: no top-level server_url,
        component_url is already a full absolute URL."""
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpA",
                        "figure": "HPLCPump",
                        "position": [0.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        session.save_connectivity(
            {
                "associations": [
                    {
                        "component": "PumpA",
                        "component_url": "http://127.0.0.1:9/Pump/device",
                    }
                ],
            }
        )
        FLOWCHEM_SERVERS.register_openapi(
            "http://127.0.0.1:9",
            {"paths": {"/Pump/device/prime": {"put": {}}}},
        )

        window.orchestrator.open_project(tmp_path / "demo")

        commands = window.orchestrator.components["PumpA"].protocols.commands
        assert "prime" in commands

    def test_save_preserves_hand_written_sila_association(
        self, window: SetupWindow, tmp_path
    ):
        """A hand-written protocol: sila2 block must round-trip untouched
        through open -> (unrelated save) -> rebuild, not get clobbered by
        the flowchem-only connectivity writer."""
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {"name": "PumpA", "figure": "HPLCPump", "position": [0.0, 0.0]}
                ],
                "connections": [],
            }
        )
        sila_association = {
            "component": "PumpA",
            "protocol": "sila2",
            "sila_host": "localhost",
            "sila_port": 50052,
            "sila_insecure": True,
        }
        session.save_connectivity({"associations": [sila_association]})

        window.orchestrator.open_project(tmp_path / "demo")

        data = window.orchestrator._build_connectivity_data()
        assert data["associations"] == [sila_association]

    def test_save_preserves_association_for_component_not_on_canvas(
        self, window: SetupWindow, tmp_path
    ):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw({"components": [], "connections": []})
        opcua_association = {
            "component": "Valve16",
            "protocol": "opcua",
            "opcua_endpoint": "opc.tcp://localhost:4841/runze/valve/lads/",
            "opcua_node_id": "ns=6;i=101",
        }
        session.save_connectivity({"associations": [opcua_association]})

        window.orchestrator.open_project(tmp_path / "demo")

        data = window.orchestrator._build_connectivity_data()
        assert data["associations"] == [opcua_association]

    def test_opcua_association_sets_offline_badge_with_address(
        self, window: SetupWindow, tmp_path
    ):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {"name": "Valve16", "figure": "RotaryValve", "position": [0.0, 0.0]}
                ],
                "connections": [],
            }
        )
        session.save_connectivity(
            {
                "associations": [
                    {
                        "component": "Valve16",
                        "protocol": "opcua",
                        "opcua_endpoint": "opc.tcp://localhost:4841/runze/valve/lads/",
                        "opcua_node_id": "ns=6;i=101",
                    }
                ],
            }
        )

        window.orchestrator.open_project(tmp_path / "demo")

        badge = window.orchestrator.components["Valve16"].graph._badge
        assert badge is not None
        assert badge._status is False
        assert badge._api == "opc.tcp://localhost:4841/runze/valve/lads//ns=6;i=101"

    def test_refresh_project_action_is_disabled_without_project(
        self, window: SetupWindow
    ):
        window.update_project_actions()

        assert not window.refresh_project_action.isEnabled()
        assert (
            window.refresh_project_action.toolTip()
            == "Load or create a project before refreshing."
        )

    def test_refresh_project_asks_before_reloading(
        self, window: SetupWindow, tmp_path, monkeypatch
    ):
        confirmed: list[bool] = []
        refreshed: list[bool] = []
        window.orchestrator.working_dir = tmp_path
        monkeypatch.setattr(
            window.orchestrator,
            "_confirm_refresh_project",
            lambda: confirmed.append(True) or False,
        )
        monkeypatch.setattr(
            window.orchestrator,
            "refresh_current_project",
            lambda: refreshed.append(True) or True,
        )

        window.refresh_project()

        assert confirmed == [True]
        assert refreshed == []

    def test_refresh_project_reloads_external_draw_changes(
        self, window: SetupWindow, tmp_path, monkeypatch, qtbot: QtBot
    ):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpA",
                        "figure": "HPLCPump",
                        "position": [0.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        window.orchestrator.open_project(tmp_path / "demo")
        source_file = tmp_path / "demo.chemunited"
        window.orchestrator._session.source_file = source_file

        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpB",
                        "figure": "HPLCPump",
                        "position": [100.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        monkeypatch.setattr(
            window.orchestrator,
            "_confirm_refresh_project",
            lambda: True,
        )

        window.refresh_project()
        qtbot.waitUntil(lambda: "PumpB" in window.orchestrator.components, timeout=1000)

        assert "PumpA" not in window.orchestrator.components
        assert "PumpB" in window.orchestrator.components
        assert window.orchestrator._session.source_file == source_file

    def test_async_project_load_shows_busy_status_and_disables_actions(
        self, window: SetupWindow, tmp_path, monkeypatch, qtbot: QtBot
    ):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpA",
                        "figure": "HPLCPump",
                        "position": [0.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        original_load_payload = project_file_module._load_project_payload
        started = threading.Event()
        release = threading.Event()

        def slow_load_payload(*args, **kwargs):
            started.set()
            release.wait(timeout=2)
            return original_load_payload(*args, **kwargs)

        monkeypatch.setattr(
            project_file_module,
            "_load_project_payload",
            slow_load_payload,
        )

        assert window.orchestrator.open_project_async(tmp_path / "demo")
        qtbot.waitUntil(started.is_set, timeout=1000)

        assert window._busy_status.last_title == "Loading project"
        assert window.orchestrator.is_project_operation_running
        assert not window.load_project_action.isEnabled()
        assert not window.refresh_project_action.isEnabled()

        release.set()
        qtbot.waitUntil(lambda: "PumpA" in window.orchestrator.components, timeout=2000)
        assert window._busy_status.last_content == "Project loaded"
        assert window.load_project_action.isEnabled()

    def test_async_project_load_failure_keeps_current_project(
        self, window: SetupWindow, tmp_path, qtbot: QtBot
    ):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpA",
                        "figure": "HPLCPump",
                        "position": [0.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        working_dir = tmp_path / "demo"
        window.orchestrator.open_project(working_dir)
        (working_dir / "draw" / "setup.py").write_text(
            "def build_draw(platform):\n    raise RuntimeError('boom')\n",
            encoding="utf-8",
        )

        assert window.orchestrator.open_project_async(working_dir)
        qtbot.waitUntil(lambda: window._busy_status.last_failed, timeout=2000)

        assert "PumpA" in window.orchestrator.components
        assert window.orchestrator.working_dir == working_dir
        assert window.load_project_action.isEnabled()

    def test_failed_refresh_keeps_current_project(self, window: SetupWindow, tmp_path):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpA",
                        "figure": "HPLCPump",
                        "position": [0.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        working_dir = tmp_path / "demo"
        window.orchestrator.open_project(working_dir)
        (working_dir / "draw" / "setup.py").write_text(
            "def build_draw(platform):\n    raise RuntimeError('boom')\n",
            encoding="utf-8",
        )

        assert window.orchestrator.refresh_current_project() is False
        assert "PumpA" in window.orchestrator.components

    def test_mcp_refresh_reloads_without_confirmation(
        self, window: SetupWindow, tmp_path, monkeypatch
    ):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpA",
                        "figure": "HPLCPump",
                        "position": [0.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        window.orchestrator.open_project(tmp_path / "demo")
        session.save_draw(
            {
                "components": [
                    {
                        "name": "PumpB",
                        "figure": "HPLCPump",
                        "position": [100.0, 0.0],
                    }
                ],
                "connections": [],
            }
        )
        monkeypatch.setattr(
            window.orchestrator,
            "_confirm_refresh_project",
            lambda: pytest.fail("MCP refresh must not show confirmation"),
        )

        result = window.mcp_service.refresh_project_from_mcp()

        assert result["ok"] is True
        assert "PumpA" not in window.orchestrator.components
        assert "PumpB" in window.orchestrator.components

    def test_mcp_exports_platform_svg(self, window: SetupWindow, tmp_path):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session
        window.orchestrator.add_component(
            name="PumpA",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )

        result = window.mcp_service.export_platform_svg_from_mcp(scale=3.0)

        svg_path = working_dir / "draw" / "platform.svg"
        assert result == {
            "ok": True,
            "path": "draw/platform.svg",
            "bytes": svg_path.stat().st_size,
            "scale": 3.0,
            "message": "Platform SVG exported.",
        }
        assert "<svg" in svg_path.read_text(encoding="utf-8")

    def test_recent_projects_menu_lists_saved_paths(
        self, window: SetupWindow, tmp_path
    ):
        store = RecentProjectsStore(tmp_path / "recent_projects.json")
        project_path = tmp_path / "demo.chemunited"
        missing_path = tmp_path / "missing.chemunited"
        project_path.write_text("", encoding="utf-8")
        store.add(project_path)
        store.add(missing_path)
        window.orchestrator.recent_projects = store

        window.refresh_recent_projects_menu()

        recent_actions = window.recent_projects_menu.actions()
        assert len(recent_actions) == 1
        assert recent_actions[0].text() == "demo.chemunited"
        assert recent_actions[0].toolTip() == str(project_path.resolve())
        assert store.list() == [project_path.resolve()]

    def test_save_updates_existing_project_file(self, window: SetupWindow, tmp_path):
        class DummySession:
            def __init__(self, source_file):
                self.source_file = source_file
                self.export_destination = None
                self.manifest = None

            def save_draw(self, draw_data):
                self.draw_data = draw_data

            def sync_process(self, _process_name, _workflow):
                return True

            def save_main_parameters(self, _content):
                pass

            def load_connectivity(self):
                return {"server_url": "", "associations": []}

            def save_connectivity(self, _data):
                pass

            def export_chemunited(self, destination=None):
                self.export_destination = destination
                return self.source_file

        source_file = tmp_path / "loaded.chemunited"
        session = DummySession(source_file)
        store = RecentProjectsStore(tmp_path / "recent_projects.json")
        window.orchestrator.working_dir = tmp_path / "loaded"
        window.orchestrator._session = session
        window.orchestrator.recent_projects = store

        window.orchestrator.save()

        assert session.draw_data == {
            "compounds": [],
            "components": [],
            "connections": [],
            "reactions": [],
            "inventory": {},
            "port_closures": {},
            "displays": [],
        }
        assert session.export_destination == source_file
        assert store.list() == [source_file.resolve()]

    def test_save_exports_platform_svg_into_project_archive(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session

        window.orchestrator.add_component(
            name="PumpA",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )

        window.orchestrator.save()

        svg_path = working_dir / "draw" / "platform.svg"
        assert svg_path.exists()
        assert "<svg" in svg_path.read_text(encoding="utf-8")
        assert window.orchestrator._session.source_file == tmp_path / "demo.chemunited"

        with zipfile.ZipFile(tmp_path / "demo.chemunited") as archive:
            assert "draw/platform.svg" in archive.namelist()

    def test_save_exports_process_workflow_svg(self, window: SetupWindow, tmp_path):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session

        window.orchestrator.add_process("Demo")

        window.orchestrator.save()

        svg_path = working_dir / "draw" / "workflows" / "Demo.svg"
        assert svg_path.exists()
        assert "<svg" in svg_path.read_text(encoding="utf-8")

        with zipfile.ZipFile(tmp_path / "demo.chemunited") as archive:
            assert "draw/workflows/Demo.svg" in archive.namelist()

    def test_save_removes_stale_process_workflow_svg_after_rename(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session

        window.orchestrator.add_process("Demo")
        window.orchestrator.save()
        old_svg = working_dir / "draw" / "workflows" / "Demo.svg"
        assert old_svg.exists()

        window.orchestrator.rename_process("Demo", "Renamed")
        window.orchestrator.save()

        assert not old_svg.exists()
        assert (working_dir / "draw" / "workflows" / "Renamed.svg").exists()

    def test_save_preserves_existing_main_parameters_file(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        main_parameters_path = working_dir / "protocols" / "main_parameters.py"
        main_parameters_path.parent.mkdir(parents=True, exist_ok=True)
        custom_content = (
            "from pydantic import BaseModel\n\n"
            "class MainParameter(BaseModel):\n"
            "    custom_value: str = 'keep-me'\n"
        )
        main_parameters_path.write_text(custom_content, encoding="utf-8")
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session

        window.orchestrator.save()

        assert main_parameters_path.read_text(encoding="utf-8") == custom_content
        with zipfile.ZipFile(tmp_path / "demo.chemunited") as archive:
            assert "protocols/main_parameters.py" in archive.namelist()
            archived_content = archive.read("protocols/main_parameters.py").decode(
                "utf-8"
            )
            assert archived_content.replace("\r\n", "\n") == custom_content

    def test_save_creates_main_parameters_file_when_missing(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        main_parameters_path = working_dir / "protocols" / "main_parameters.py"
        if main_parameters_path.exists():
            main_parameters_path.unlink()
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session

        window.orchestrator.save()

        content = main_parameters_path.read_text(encoding="utf-8")
        assert "class MainParameter(BaseModel):" in content
        with zipfile.ZipFile(tmp_path / "demo.chemunited") as archive:
            assert "protocols/main_parameters.py" in archive.namelist()

    def test_save_syncs_existing_process_file_in_place(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        existing_process = working_dir / "protocols" / "React.py"
        existing_process.parent.mkdir(parents=True, exist_ok=True)
        existing_process.write_text(
            """
from __future__ import annotations

import networkx as nx
from pydantic import BaseModel, ConfigDict

from chemunited_workflow import (
    NodeExecutionContext,
    Process,
    WorkflowEdgeSpec,
    WorkflowNodeSpec,
)


class ProcessConfig(BaseModel):
    model_config = ConfigDict(frozen=True)


class CustomProcess(Process[ProcessConfig]):
    \"\"\"User-defined workflow process.\"\"\"

    def build_workflow(self) -> nx.DiGraph:
        graph = nx.DiGraph()

        graph.add_node(
            "start",
            **WorkflowNodeSpec(
                node_id="start",
                method="start",
                position=(0.0, 0.0),
            ).model_dump(exclude_none=True),
        )

        graph.add_node(
            "legacy_node",
            **WorkflowNodeSpec(
                node_id="legacy_node",
                method="legacy_step",
                position=(100.0, 0.0),
            ).model_dump(exclude_none=True),
        )

        graph.add_node(
            "end",
            **WorkflowNodeSpec(
                node_id="end",
                method="finish",
                position=(200.0, 0.0),
            ).model_dump(exclude_none=True),
        )

        graph.add_edge(
            "start",
            "legacy_node",
            **WorkflowEdgeSpec(
                condition=True,
            ).model_dump(exclude_none=True),
        )

        graph.add_edge(
            "legacy_node",
            "end",
            **WorkflowEdgeSpec(
                condition=True,
            ).model_dump(exclude_none=True),
        )

        return graph

    def legacy_step(self, ctx: NodeExecutionContext) -> bool:
        ctx.runtime.status_message = "Legacy step"
        return True

    def _prepare_stock(self) -> str:
        return "helper"
""".strip() + "\n",
            encoding="utf-8",
        )
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session
        window.orchestrator.add_process("React")
        workflow = window.orchestrator.protocols["React"]
        workflow.add_block(
            node_id="fresh_node",
            method="fresh_step",
            position=(100.0, 100.0),
        )
        workflow.add_connection("start", "fresh_node")
        workflow.add_connection("fresh_node", "end")

        window.orchestrator.save()

        updated = existing_process.read_text(encoding="utf-8")
        assert '"fresh_node"' in updated
        assert "def legacy_step(" not in updated
        assert "def fresh_step(self, ctx: NodeExecutionContext) -> bool:" in updated
        assert "def _prepare_stock(self) -> str:" in updated

    def test_rename_process_saves_project_when_original_file_is_missing(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session
        window.orchestrator.add_process("React")

        window.orchestrator.rename_process("React", "ReactRenamed")

        renamed_process = working_dir / "protocols" / "ReactRenamed.py"
        assert renamed_process.exists()
        assert not (working_dir / "protocols" / "React.py").exists()
        assert session.source_file == tmp_path / "demo.chemunited"

    def test_rename_process_updates_existing_saved_process_file(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session
        window.orchestrator.add_process("React")
        window.orchestrator.save()
        original_content = (working_dir / "protocols" / "React.py").read_text(
            encoding="utf-8"
        )

        window.orchestrator.rename_process("React", "ReactRenamed")

        old_process = working_dir / "protocols" / "React.py"
        renamed_process = working_dir / "protocols" / "ReactRenamed.py"
        renamed_content = renamed_process.read_text(encoding="utf-8")
        init_content = (working_dir / "protocols" / "__init__.py").read_text(
            encoding="utf-8"
        )

        assert not old_process.exists()
        assert renamed_process.exists()
        assert renamed_content == original_content
        assert "class ProcessConfig(BaseModel):" in renamed_content
        assert "class CustomProcess(Process[ProcessConfig]):" in renamed_content
        assert "ReactRenamedProcess" not in renamed_content
        assert "__process_label__" not in renamed_content
        assert "__process_description__" not in renamed_content
        assert (
            "from .ReactRenamed import CustomProcess as ReactRenamedProcess, "
            "ProcessConfig as ReactRenamedConfig"
        ) in init_content
        assert '    "ReactRenamed": ReactRenamedProcess,' in init_content
        assert '    "React": ReactProcess,' not in init_content

    def test_remove_process_deletes_existing_saved_process_file(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session
        window.orchestrator.add_process("React")
        window.orchestrator.save()

        window.orchestrator.remove_process("React")

        assert "React" not in window.orchestrator.protocols
        assert not (working_dir / "protocols" / "React.py").exists()
        assert session.list_processes() == []

    def test_remove_process_without_saved_file_does_not_create_files(
        self, window: SetupWindow, tmp_path
    ):
        working_dir = tmp_path / "demo"
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        window.orchestrator.working_dir = working_dir
        window.orchestrator._session = session
        window.orchestrator.add_process("React")

        window.orchestrator.remove_process("React")

        assert "React" not in window.orchestrator.protocols
        assert not (working_dir / "protocols" / "React.py").exists()
        assert session.source_file is None

    def test_build_draw_data_persists_current_component_geometry(
        self, window: SetupWindow
    ):
        window.orchestrator.add_component(
            name="HPLCPump",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )

        component = window.orchestrator.components["HPLCPump"]
        component.graph.setPos(123.5, 456.25)
        component.graph.setRotation(90)

        assert component.inf.position == (123.5, 456.25)
        assert component.inf.angle == 90

        draw_data = window.orchestrator._build_draw_data()
        saved_component = draw_data["components"][0]

        assert saved_component["position"] == [123.5, 456.25]
        assert saved_component["angle"] == 90

    def test_build_draw_data_persists_user_compounds_only(self, window: SetupWindow):
        COMPOUNDS.clear()
        COMPOUNDS.register(
            ChemicalEntity(
                name="reagent_a",
                molecular_weight=120.0,
                cp_liquid=150.0,
                cp_gas=0.0,
                density_liquid=1050.0,
                color_red=240,
                color_green=157,
                color_blue=0,
                color_alpha=255,
            )
        )

        try:
            draw_data = window.orchestrator._build_draw_data()
        finally:
            COMPOUNDS.clear()

        assert draw_data["compounds"] == [
            {
                "name": "reagent_a",
                "molecular_weight": 120.0,
                "cp_liquid": 150.0,
                "cp_gas": 0.0,
                "density_liquid": 1050.0,
                "color_red": 240,
                "color_green": 157,
                "color_blue": 0,
                "color_alpha": 255,
            }
        ]

    def test_build_draw_data_excludes_inventory_status(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="BottleA",
            figure="GlassBottle",
            position=(0.0, 0.0),
        )
        inventory = window.orchestrator.components["BottleA"].inf.internal_inventory
        assert inventory is not None
        inventory.liq_content.volume = 2.5e-6
        inventory.liq_content.initial_species = {"water": 0.125}

        draw_data = window.orchestrator._build_draw_data()

        assert "inventory" not in draw_data["components"][0]

    def test_open_project_restores_compounds(self, window: SetupWindow, tmp_path):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "compounds": [
                    {
                        "name": "reagent_a",
                        "molecular_weight": 120.0,
                        "cp_liquid": 150.0,
                        "cp_gas": 0.0,
                        "density_liquid": 1050.0,
                        "color_red": 240,
                        "color_green": 157,
                        "color_blue": 0,
                        "color_alpha": 255,
                    }
                ],
                "components": [],
                "connections": [],
            }
        )

        window.orchestrator.open_project(tmp_path / "demo")

        entity = COMPOUNDS["reagent_a"]
        assert _magnitude(entity.molecular_weight, "g/mol") == pytest.approx(120.0)
        assert _magnitude(entity.cp_liquid, "J/(mol*K)") == pytest.approx(150.0)
        assert _magnitude(entity.cp_gas, "J/(mol*K)") == 0.0
        assert _magnitude(entity.density_liquid, "kg/m^3") == pytest.approx(1050.0)
        assert entity.rgb_hex == "#F09D00"
        assert entity.color_alpha == 255
        assert "reagent_a" in window.compound_list.visible_names()

    def test_open_project_ignores_legacy_inventory_content(
        self, window: SetupWindow, tmp_path
    ):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw(
            {
                "compounds": [
                    {
                        "name": "water",
                        "molecular_weight": 18.015,
                        "cp_liquid": 75.3,
                        "cp_gas": 33.6,
                        "density_liquid": 997.0,
                        "color_red": 0,
                        "color_green": 0,
                        "color_blue": 255,
                        "color_alpha": 255,
                    }
                ],
                "components": [
                    {
                        "name": "BottleA",
                        "figure": "GlassBottle",
                        "position": [0.0, 0.0],
                        "inventory": {
                            "Inventory": {
                                "liquid": {
                                    "volume": 2.5e-6,
                                    "initial_species": {"water": 0.125},
                                }
                            }
                        },
                    }
                ],
                "connections": [],
            }
        )

        window.orchestrator.open_project(tmp_path / "demo")

        inventory = window.orchestrator.components["BottleA"].inf.internal_inventory
        assert inventory is not None
        assert inventory.liq_content.volume == 0
        assert inventory.liq_content.initial_species == {}

    def test_build_draw_data_includes_inventory_status(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="BottleA",
            figure="GlassBottle",
            position=(0.0, 0.0),
            capacity="10 ml",
        )
        inventory = window.orchestrator.components["BottleA"].inf.internal_inventory
        assert inventory is not None
        inventory.liq_content.volume = 2.5e-6
        inventory.liq_content.initial_species = {"water": 0.125}

        draw_data = window.orchestrator._build_draw_data()

        assert draw_data["inventory"]["BottleA"]["Inventory"]["liquid"] == {
            "volume": 2.5e-6,
            "initial_species": {"water": 0.125},
        }

    def test_build_draw_data_includes_default_air_inventory(self, window: SetupWindow):
        window.orchestrator.add_component(
            name="BottleA",
            figure="GlassBottle",
            position=(0.0, 0.0),
        )

        draw_data = window.orchestrator._build_draw_data()

        gas = draw_data["inventory"]["BottleA"]["Inventory"]["gas"]
        assert gas["volume"] == pytest.approx(1e-6)
        assert gas["initial_species"]["air"] > 0

    def test_open_project_without_compounds_clears_stale_compounds(
        self, window: SetupWindow, tmp_path
    ):
        COMPOUNDS.clear()
        COMPOUNDS.register(ChemicalEntity(name="stale", molecular_weight=10.0))
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw({"components": [], "connections": []})

        window.orchestrator.open_project(tmp_path / "demo")

        assert COMPOUNDS.names == ["air"]
        assert window.compound_list.visible_names() == ["air"]

    def test_refresh_project_restores_compounds(self, window: SetupWindow, tmp_path):
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw({"compounds": [], "components": [], "connections": []})
        window.orchestrator.open_project(tmp_path / "demo")

        session.save_draw(
            {
                "compounds": [
                    {
                        "name": "refreshed_reagent",
                        "molecular_weight": 75.0,
                        "cp_liquid": 0.0,
                        "cp_gas": 20.0,
                        "density_liquid": 0.0,
                        "color_red": 0,
                        "color_green": 0,
                        "color_blue": 0,
                        "color_alpha": 0,
                    }
                ],
                "components": [],
                "connections": [],
            }
        )

        assert window.orchestrator.refresh_current_project() is True

        entity = COMPOUNDS["refreshed_reagent"]
        assert _magnitude(entity.molecular_weight, "g/mol") == pytest.approx(75.0)
        assert _magnitude(entity.cp_gas, "J/(mol*K)") == pytest.approx(20.0)
        assert "refreshed_reagent" in window.compound_list.visible_names()

    def test_segment_window_switching_updates_component_and_connection_modes(
        self, window: SetupWindow, qtbot: QtBot
    ):
        window.orchestrator.add_component(
            name="PumpA",
            figure="HPLCPump",
            position=(0.0, 0.0),
        )
        window.orchestrator.add_component(
            name="PumpB",
            figure="HPLCPump",
            position=(200.0, 0.0),
        )
        window.orchestrator.add_connection(
            origin="PumpA",
            destiny="PumpB",
            origin_port=2,
            destiny_port=1,
        )

        component = window.orchestrator.components["PumpA"].graph
        connection = window.orchestrator.connections["PumpA_2_PumpB_1"]
        connection.addInflectionPoint()
        qtbot.wait(0)

        expected_port_visibility = {
            port_num: port.show_in_graph
            for port_num, port in window.orchestrator.components[
                "PumpA"
            ].inf.ports_by_number.items()
        }

        assert {
            port_num: point.isVisible() for port_num, point in component._points.items()
        } == expected_port_visibility
        assert {
            port_num: label.isVisible()
            for port_num, label in component._port_labels.items()
        } == expected_port_visibility
        assert all(handle.isVisible() for handle in connection._handles)

        window.SegmentWindow.switchTo(window.protocolFrame)
        qtbot.wait(0)

        assert {
            port_num: point.isVisible() for port_num, point in component._points.items()
        } == expected_port_visibility
        assert {
            port_num: label.isVisible()
            for port_num, label in component._port_labels.items()
        } == expected_port_visibility
        assert all(not handle.isVisible() for handle in connection._handles)

        window.SegmentWindow.switchTo(window.connectivityFrame)
        qtbot.wait(0)

        assert not any(point.isVisible() for point in component._points.values())
        assert not any(label.isVisible() for label in component._port_labels.values())
        assert all(not handle.isVisible() for handle in connection._handles)

        window.SegmentWindow.switchTo(window.drawFrame)
        qtbot.wait(0)

        assert {
            port_num: point.isVisible() for port_num, point in component._points.items()
        } == expected_port_visibility
        assert {
            port_num: label.isVisible()
            for port_num, label in component._port_labels.items()
        } == expected_port_visibility
        assert all(handle.isVisible() for handle in connection._handles)

    def test_custom_component_shows_in_draw_tree_after_project_open(
        self, window: SetupWindow, tmp_path
    ):
        """Regression test: TreeAddItem only fetches list_components() once, at
        SetupWindow construction time — before any project (and its custom
        components) is loaded. Opening a project with a
        customizations/components/ folder must refresh the tree so the
        "Custom" category actually appears."""
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)
        session.save_draw({"components": [], "connections": []})

        working_dir = tmp_path / "demo"
        components_dir = working_dir / "customizations" / "components"
        components_dir.mkdir(parents=True)
        (components_dir / "__init__.py").write_text(
            "from . import my_valve\n", encoding="utf-8"
        )
        (components_dir / "my_valve.py").write_text(
            "from chemunited_core.components import ComponentData, ComponentMode\n"
            "from chemunited_core.figure_registry import (\n"
            "    ComponentDefinition,\n"
            "    register_component,\n"
            ")\n"
            "\n"
            "class MyValveMode(ComponentMode):\n"
            "    pass\n"
            "\n"
            "class MyValveData(ComponentData):\n"
            "    pass\n"
            "\n"
            "register_component("
            "'MyValve', ComponentDefinition(MyValveData, MyValveMode))\n",
            encoding="utf-8",
        )

        try:
            window.orchestrator.open_project(working_dir)

            assert "Custom" in window.tree_add._categories
            assert "MyValve" in window.tree_add._categories["Custom"]
        finally:
            clear_project_components()

    def test_broken_custom_component_sync_visuals_does_not_crash_project_load(
        self, window: SetupWindow, tmp_path
    ):
        """Regression test: a custom GraphComponent.sync_visuals() that raises
        (e.g. referencing a *Data field that doesn't actually exist) must not
        prevent the rest of the project from loading. _restore_draw_data
        already catches per-item errors for compounds/components/reactions/
        connections; the sync_visuals() reconciliation loop must too."""
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)

        working_dir = tmp_path / "demo"
        components_dir = working_dir / "customizations" / "components"
        components_dir.mkdir(parents=True)
        (components_dir / "__init__.py").write_text(
            "from . import my_valve\n", encoding="utf-8"
        )
        (components_dir / "my_valve.py").write_text(
            "from chemunited_core.components import ComponentData, ComponentMode\n"
            "from chemunited_core.figure_registry import (\n"
            "    ComponentDefinition,\n"
            "    register_component,\n"
            ")\n"
            "\n"
            "class MyValveMode(ComponentMode):\n"
            "    pass\n"
            "\n"
            "class MyValveData(ComponentData):\n"
            "    pass\n"
            "\n"
            "register_component("
            "'MyValve', ComponentDefinition(MyValveData, MyValveMode))\n",
            encoding="utf-8",
        )
        (components_dir / "graph.py").write_text(
            "from chemunited.elements.component.graph_item import GraphComponent\n"
            "from .my_valve import MyValveData\n"
            "\n"
            "class MyValveGraph(GraphComponent[MyValveData]):\n"
            "    FIGURE = 'MyValve'\n"
            "\n"
            "    def sync_visuals(self) -> None:\n"
            "        raise AttributeError("
            "\"'MyValveData' object has no attribute 'is_open'\")\n",
            encoding="utf-8",
        )

        session.save_draw(
            {
                "components": [
                    {"name": "PumpA", "figure": "HPLCPump", "position": [0.0, 0.0]},
                    {
                        "name": "brokenvalve",
                        "figure": "MyValve",
                        "position": [100.0, 0.0],
                    },
                ],
                "connections": [],
            }
        )

        try:
            window.orchestrator.open_project(working_dir)

            assert "PumpA" in window.orchestrator.components
            assert "brokenvalve" in window.orchestrator.components
        finally:
            clear_project_components()

    def test_custom_component_composited_layer_svg_is_discoverable(
        self, window: SetupWindow, tmp_path
    ):
        """Regression test: an SVG referenced from a custom GraphComponent.build()
        via self._build_svg("ExtraLayer") — with no register_component() call
        of its own — must resolve to a real SvgLayer, not the placeholder
        rectangle fallback (see figure_registry.project_loader's auxiliary-SVG
        auto-discovery)."""
        session = ProjectSession()
        session.new(name="demo", location=tmp_path)

        working_dir = tmp_path / "demo"
        components_dir = working_dir / "customizations" / "components"
        components_dir.mkdir(parents=True)
        (components_dir / "__init__.py").write_text(
            "from . import my_valve\n", encoding="utf-8"
        )
        (components_dir / "my_valve.py").write_text(
            "from chemunited_core.components import ComponentData, ComponentMode\n"
            "from chemunited_core.figure_registry import (\n"
            "    ComponentDefinition,\n"
            "    register_component,\n"
            ")\n"
            "\n"
            "class MyValveMode(ComponentMode):\n"
            "    pass\n"
            "\n"
            "class MyValveData(ComponentData):\n"
            "    pass\n"
            "\n"
            "register_component("
            "'MyValve', ComponentDefinition(MyValveData, MyValveMode))\n",
            encoding="utf-8",
        )
        minimal_svg = (
            "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'>"
            "<rect width='10' height='10'/></svg>"
        )
        (components_dir / "MyValve.svg").write_text(minimal_svg, encoding="utf-8")
        (components_dir / "ExtraLayer.svg").write_text(minimal_svg, encoding="utf-8")
        (components_dir / "graph.py").write_text(
            "from chemunited.elements.component.graph_item import GraphComponent\n"
            "from .my_valve import MyValveData\n"
            "\n"
            "class MyValveGraph(GraphComponent[MyValveData]):\n"
            "    FIGURE = 'MyValve'\n"
            "\n"
            "    def build(self) -> None:\n"
            "        super().build()\n"
            "        self._build_svg('ExtraLayer')\n",
            encoding="utf-8",
        )

        session.save_draw(
            {
                "components": [
                    {"name": "myvalve", "figure": "MyValve", "position": [0.0, 0.0]},
                ],
                "connections": [],
            }
        )

        try:
            window.orchestrator.open_project(working_dir)

            component = window.orchestrator.components["myvalve"]
            assert isinstance(component.graph._svg, SvgLayer)
        finally:
            clear_project_components()
