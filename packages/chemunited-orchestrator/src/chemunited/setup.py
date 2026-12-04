import sys
import webbrowser
from pathlib import Path
from typing import Any, override

from PyQt5.QtCore import QStandardPaths, QTimer, pyqtSlot
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QFileDialog, QMessageBox
from qfluentwidgets import (
    Action,
    FluentIcon,
    NavigationItemPosition,
    RoundMenu,
    Theme,
)

from .bundle import app_version, bundled_python
from .connectivity.graph import ConnectivityGraphicView
from .connectivity.online_list import OnlineComponent
from .draw.graph import DrawGraphicView
from .draw.tree_add import TreeAddItem
from .elements.compounds import CompoundsWidget
from .elements.inventory import InventoryWorkspace
from .elements.reactions import ReactionsWidget
from .mcp import ProjectMcpService
from .orchestrator import Orchestrator
from .pre_run.pre_run_frame import PreRunFrame
from .protocols.graph import ProtocolGraphicView
from .protocols.process_list import ProtocolsWidget
from .protocols.workflows.workflow_widget import WorkflowsWidget
from .shared.editor.parameters.main import MainParametersEditor
from .shared.editor.protocols.command_list import CommandList, CommandListPanel
from .shared.enums import SetupStepMode, WindowCategory
from .shared.graph import SceneCore
from .shared.icon import OrchestratorIcon
from .shared.widgets.app_theme import current_theme_mode, set_theme_mode
from .shared.widgets.frame_base import FrameBase
from .shared.widgets.main_window import MainWindowBase
from .shared.widgets.segment_widget import SegmentWindow
from .simulation import SimGraphicView, SimulateWindowReport
from .windows_launcher import (
    ICON_PATH,
    PROJECT_ROOT,
    SHORTCUT_NAME,
    LauncherBuildError,
    ShortcutBuildError,
    build_launcher,
    create_windows_shortcut,
)

IS_WINDOWS = sys.platform == "win32"


class SetupWindow(MainWindowBase):
    TITLE = "ChemUnited Orchestrator"
    WINDOW_TYPE = WindowCategory.SETUP

    def __init__(self):
        super().__init__()

        self._version_check_thread = None
        self.scene_attribute = SceneCore()
        self.SegmentWindow = SegmentWindow(self)

        # Draw frame
        self.drawGraph = DrawGraphicView(self.scene_attribute, self)
        self.drawFrame = FrameBase(
            parent=self,
            classification=SetupStepMode.DESIGN.name,
        )
        self.tree_add = TreeAddItem(self)

        # Protocol frame
        self.protocolFrame = FrameBase(
            parent=self,
            classification=SetupStepMode.PROTOCOLS.name,
        )
        self.protocolGraph = ProtocolGraphicView(self.scene_attribute, self)
        self.workflows_protocol = WorkflowsWidget(self)
        self.command_list = CommandList(self)
        self.command_list_panel = CommandListPanel(self.command_list, self)
        self.parameter_list_widget: MainParametersEditor | None = None

        # Connectivity frame
        self.connectivityFrame = FrameBase(
            parent=self,
            classification=SetupStepMode.CONNECTIVITY.name,
        )
        self.connectivityGraph = ConnectivityGraphicView(self.scene_attribute, self)
        self.online_list = OnlineComponent(self)

        # Compounds frame (not a main segment tab, but used in the protocols editor)
        self.compounds_widget = CompoundsWidget(self)
        self.compound_list = self.compounds_widget

        # Uses a lazy provider because the orchestrator is constructed below.
        self.inventory_widget = InventoryWorkspace(
            component_provider=self._inventory_component_items,
            parent=self,
        )

        # Project reaction definitions used by the simulator.
        self.reactions_widget = ReactionsWidget(self)

        # Simulation Report Window
        # Own SceneCore, not self.scene_attribute: the simulation window must not
        # share live components/connections with the design canvas.
        self.SimGraphicView = SimGraphicView(SceneCore(), self)
        self.SimulateWindowReport = SimulateWindowReport(self.SimGraphicView, self)

        # Main Orchestrator Object
        # It depends on drawGraph being available during construction.
        self.orchestrator = Orchestrator(self)
        self.mcp_service = ProjectMcpService(self)

        self.preRunFrame = PreRunFrame(self)  # Run step: dashboard launcher

        self.protocols_widget = ProtocolsWidget(self)

        self.buildUi()

        # Signal connections
        self.SegmentWindow.current_widget_changed.connect(  # type: ignore[attr-defined]
            self._on_current_widget_changed
        )
        self.compounds_widget.compound_list.compounds_changed.connect(  # type: ignore[attr-defined]
            self.inventory_widget.sync_compounds
        )

    def _inventory_component_items(self):
        orchestrator = getattr(self, "orchestrator", None)
        components = getattr(orchestrator, "components", None)
        return [] if components is None else components.items()

    def initProjectMenu(self) -> None:
        self.project_menu = RoundMenu(parent=self)
        self.project_menu_button = self.navigationInterface.addItem(
            routeKey="project_menu",
            icon=FluentIcon.FOLDER,
            text="Project",
            onClick=self._show_project_menu,
            selectable=True,
            position=NavigationItemPosition.TOP,
            tooltip="Project management: create, load, save, and manage recent projects",
        )

        self.add_project_action = Action(
            OrchestratorIcon.ADD_FOLDER,
            "Add Project...",
            self,
        )
        self.add_project_action.triggered.connect(self.add_project)
        self.project_menu.addAction(self.add_project_action)

        self.load_project_action = Action(
            OrchestratorIcon.OPEN_FOLDER,
            "Load Project...",
            self,
        )
        self.load_project_action.setShortcut(QKeySequence("Ctrl+A"))
        self.load_project_action.triggered.connect(self.load_project)
        self.project_menu.addAction(self.load_project_action)
        self.addAction(self.load_project_action)

        self.recent_projects_menu = RoundMenu("Recent Files", self.project_menu)
        self.project_menu.addMenu(self.recent_projects_menu)
        self.refresh_recent_projects_menu()

        self.project_menu.addSeparator()

        self.refresh_project_action = Action(
            OrchestratorIcon.UPDATE,
            "Refresh Project",
            self,
        )
        self.refresh_project_action.triggered.connect(self.refresh_project)
        self.project_menu.addAction(self.refresh_project_action)

        self.mcp_project_action = Action(
            OrchestratorIcon.LINK,
            "Enable MCP",
            self,
        )
        self.mcp_project_action.setCheckable(True)
        self.mcp_project_action.triggered.connect(self.toggle_mcp_service)
        self.project_menu.addAction(self.mcp_project_action)

        self.save_project_action = Action(FluentIcon.SAVE, "Save Project", self)
        self.save_project_action.setShortcut(QKeySequence.Save)
        self.save_project_action.triggered.connect(self.save)
        self.project_menu.addAction(self.save_project_action)
        self.addAction(self.save_project_action)

        self.project_menu.addSeparator()

        self.create_shortcut_action = Action(
            FluentIcon.APPLICATION, "Create Desktop Shortcut...", self
        )
        self.create_shortcut_action.triggered.connect(self.create_desktop_shortcut)
        # The Windows installer creates the shortcuts for the installed app.
        self.create_shortcut_action.setVisible(IS_WINDOWS and bundled_python() is None)
        self.project_menu.addAction(self.create_shortcut_action)

        self.update_project_actions()

    def _show_project_menu(self) -> None:
        self.refresh_recent_projects_menu()
        self.update_project_actions()

        current_widget = self.stackWidget.currentWidget()
        if current_widget is not None:
            self.navigationInterface.setCurrentItem(current_widget.objectName())

        pos = self.project_menu_button.mapToGlobal(
            self.project_menu_button.rect().bottomRight()
        )
        self.project_menu.exec(pos)

    def _init_theme_menu(self) -> None:
        """Appearance override: bottom nav item opening a theme menu."""
        self.theme_menu = RoundMenu(parent=self)
        self.theme_menu_button = self.navigationInterface.addItem(
            routeKey="theme_menu",
            icon=FluentIcon.PALETTE,
            text="Theme",
            onClick=self._show_theme_menu,
            selectable=True,
            position=NavigationItemPosition.BOTTOM,
            tooltip="App appearance: follow the system theme, or force dark or light",
        )

        self._theme_actions: dict[Theme, Action] = {}
        for mode, label in (
            (Theme.AUTO, "Follow System"),
            (Theme.LIGHT, "Light"),
            (Theme.DARK, "Dark"),
        ):
            action = Action(label, self)
            action.setCheckable(True)
            action.triggered.connect(  # type: ignore[attr-defined]
                lambda _checked=False, _mode=mode: self._on_theme_mode_selected(_mode)
            )
            self.theme_menu.addAction(action)
            self._theme_actions[mode] = action

    def _show_theme_menu(self) -> None:
        # Selecting the nav item would highlight "Theme"; keep the actual
        # page highlighted while the menu is open (same as the Project menu).
        current_widget = self.stackWidget.currentWidget()
        if current_widget is not None:
            self.navigationInterface.setCurrentItem(current_widget.objectName())

        mode = current_theme_mode()
        for theme_mode, action in self._theme_actions.items():
            action.setChecked(theme_mode == mode)

        pos = self.theme_menu_button.mapToGlobal(
            self.theme_menu_button.rect().bottomRight()
        )
        self.theme_menu.exec(pos)

    def _on_theme_mode_selected(self, mode: Theme) -> None:
        set_theme_mode(mode)

    def refresh_recent_projects_menu(self) -> None:
        self.recent_projects_menu.clear()

        recent_projects = self.orchestrator.recent_projects.prune_missing()
        if not recent_projects:
            empty_action = Action(FluentIcon.INFO, "No Recent Files", self)
            empty_action.setEnabled(False)
            self.recent_projects_menu.addAction(empty_action)
            return

        for project_path in recent_projects:
            action = Action(FluentIcon.DOCUMENT, project_path.name, self)
            action.setToolTip(str(project_path))
            action.triggered.connect(
                lambda checked=False, path=project_path: self.open_recent_project(path)
            )
            self.recent_projects_menu.addAction(action)

    @override
    def initNavigation(self):
        super().initNavigation()
        self.initProjectMenu()

        self.drawFrame.setGraphWidget(self.drawGraph)

        self.drawFrame.addNavigationAction(
            icon=OrchestratorIcon.HOME,
            text="Home",
            onClick=self.recenter_views,
            position=NavigationItemPosition.TOP,
            tooltip="Recenter the view",
        )

        self.drawFrame.addSubInterface(
            self.tree_add,
            FluentIcon.ADD,
            "Add",
            NavigationItemPosition.TOP,
        )

        self.drawFrame.addNavigationAction(
            icon=FluentIcon.SAVE,
            text="Save",
            onClick=self.save,
            position=NavigationItemPosition.BOTTOM,
            tooltip="Save the graph",
        )

        self.SegmentWindow.addSubInterface(
            widget=self.drawFrame,
            objectName="drawFrame",
            text="Draw",
            icon=FluentIcon.EDIT,
        )

        self.protocolFrame.setGraphWidget(self.protocolGraph)

        self.protocolFrame.setWorkflowWidget(self.workflows_protocol)

        self.protocolFrame.addNavigationAction(
            icon=OrchestratorIcon.HOME,
            text="Home",
            onClick=self.recenter_views,
            position=NavigationItemPosition.TOP,
            tooltip="Recenter the view",
        )

        self.protocolFrame.addNavigationAction(
            icon=FluentIcon.SAVE,
            text="Save",
            onClick=self.save,
            position=NavigationItemPosition.BOTTOM,
            tooltip="Save the graph",
        )

        self.protocolFrame.addSubInterface(
            widget=self.protocols_widget,
            text="Process List",
            icon=OrchestratorIcon.PROCESS,
            routeKey="protocols_widget",
        )

        self.protocolFrame.addSubInterface(
            widget=self.command_list_panel,
            text="Command List",
            icon=OrchestratorIcon.BUILD,
            routeKey="command_list",
            onClick=self.command_list.sync_protocols,
        )

        self.protocolFrame.addNavigationAction(
            icon=OrchestratorIcon.VARIABLE,
            text="Main Parameters",
            position=NavigationItemPosition.TOP,
            onClick=self.open_main_parameters_editor,
            tooltip="Open the main parameters editor",
        )

        self.SegmentWindow.addSubInterface(
            widget=self.protocolFrame,
            objectName="protocolFrame",
            text="Protocol",
            icon=FluentIcon.MOVIE,
        )

        self.connectivityFrame.setGraphWidget(self.connectivityGraph)

        self.connectivityFrame.addNavigationAction(
            icon=OrchestratorIcon.HOME,
            text="Home",
            onClick=self.recenter_views,
            position=NavigationItemPosition.TOP,
            tooltip="Recenter the view",
        )

        self.connectivityFrame.addSubInterface(
            widget=self.online_list,
            routeKey="online_list",
            text="Online List",
            icon=OrchestratorIcon.WIFI,
        )

        self.connectivityFrame.addNavigationAction(
            icon=FluentIcon.SAVE,
            text="Save",
            onClick=self.save,
            position=NavigationItemPosition.BOTTOM,
            tooltip="Save the graph",
        )

        self.SegmentWindow.addSubInterface(
            widget=self.connectivityFrame,
            objectName="connectivityFrame",
            text="Connectivity",
            icon=FluentIcon.CONNECT,
        )

        self.SegmentWindow.addSubInterface(
            widget=self.preRunFrame,
            objectName="preRunFrame",
            text="Run",
            icon=FluentIcon.ACCEPT_MEDIUM,
        )

        self.addSubInterface(
            self.SegmentWindow,
            OrchestratorIcon.CHEMUNITED,
            "Segment",
            tooltip="Switch between the mains panels",
        )

        self.navigationInterface.addSeparator(position=NavigationItemPosition.BOTTOM)

        self.addSubInterface(
            self.compounds_widget,
            OrchestratorIcon.CHEMICAL,
            "Compounds",
            position=NavigationItemPosition.BOTTOM,
            tooltip="Simulation: Manage chemical compounds",
        )
        self.addSubInterface(
            self.inventory_widget,
            FluentIcon.LIBRARY,
            "Inventory",
            position=NavigationItemPosition.BOTTOM,
            tooltip="Simulation: Manage inventory items",
        )
        self.addSubInterface(
            self.reactions_widget,
            OrchestratorIcon.MOLECULE,
            "Reactions",
            position=NavigationItemPosition.BOTTOM,
            tooltip="Simulation: Manage chemical reactions",
        )
        self.switchTo(self.SegmentWindow)

        # The installed app shows its version, the release date, until it
        # finds a newer one.
        installed_app = app_version()
        self._update_nav_item = self.navigationInterface.addItem(
            routeKey="package_updates",
            icon=FluentIcon.SYNC,
            text="Updates",
            onClick=self._on_update_clicked,
            position=NavigationItemPosition.BOTTOM,
            tooltip=(
                f"ChemUnited {installed_app}"
                if installed_app
                else "Checking for updates…"
            ),
            selectable=False,
        )
        self._update_nav_item.setEnabled(False)
        self._pending_updates: list = []

        self._init_theme_menu()

    def save(self) -> None:
        self.orchestrator.save()
        self.update_project_actions()

    def add_project(self):
        self.orchestrator.new_project()
        self.update_project_actions()

    def load_project(self):
        self.orchestrator.load()
        self.update_project_actions()

    def open_recent_project(self, path):
        self.orchestrator.open_recent_project(path)
        self.update_project_actions()

    def refresh_project(self) -> None:
        self.update_project_actions()
        if self.orchestrator.refresh_project():
            self.refresh_project_action.setEnabled(False)

    def create_desktop_shortcut(self) -> None:
        desktop = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
        if not desktop or not Path(desktop).is_dir():
            desktop = str(Path.home())
        destination = QFileDialog.getExistingDirectory(
            self,
            "Choose shortcut location",
            desktop,
            QFileDialog.ShowDirsOnly,
        )
        if not destination:
            return

        shortcut_path = Path(destination) / SHORTCUT_NAME
        if shortcut_path.exists():
            answer = QMessageBox.question(
                self,
                "Replace shortcut?",
                f"{shortcut_path.name} already exists. Replace it?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return

        self.create_shortcut_action.setEnabled(False)
        try:
            launcher_path = build_launcher(PROJECT_ROOT, Path(sys.prefix))
            create_windows_shortcut(
                shortcut_path,
                launcher_path,
                ICON_PATH,
                working_directory=PROJECT_ROOT,
            )
        except LauncherBuildError as error:
            missing = "\n".join(f"  - {path}" for path in error.missing_paths)
            QMessageBox.critical(
                self,
                "Shortcut creation failed",
                f"Could not build the launcher. Required files are missing:\n{missing}",
            )
        except (ShortcutBuildError, OSError) as error:
            QMessageBox.critical(self, "Shortcut creation failed", str(error))
        else:
            QMessageBox.information(
                self,
                "Shortcut created",
                f"Created:\n{shortcut_path}",
            )
        finally:
            self.create_shortcut_action.setEnabled(True)

    def update_project_actions(self) -> None:
        if not hasattr(self, "refresh_project_action"):
            return
        busy = self.orchestrator.is_project_operation_running

        self.add_project_action.setEnabled(not busy)
        self.load_project_action.setEnabled(not busy)
        self.save_project_action.setEnabled(not busy)
        for action in self.recent_projects_menu.actions():
            if action.text() != "No Recent Files":
                action.setEnabled(not busy)

        block_reason = self.orchestrator.refresh_project_block_reason()
        self.refresh_project_action.setEnabled(block_reason is None and not busy)
        self.refresh_project_action.setToolTip(
            "Project operation in progress"
            if busy
            else block_reason or "Reload the current project from disk"
        )
        self._update_mcp_action()

    def toggle_mcp_service(self) -> None:
        if self.mcp_service.is_running:
            result = self.mcp_service.stop()
        else:
            result = self.mcp_service.start()
        self.update_project_actions()
        if not result.ok:
            self.FrameLoggings.detail_loggins.append(result.message)

    def _update_mcp_action(self) -> None:
        if not hasattr(self, "mcp_project_action"):
            return
        busy = self.orchestrator.is_project_operation_running
        running = self.mcp_service.is_running
        can_start = self.orchestrator.working_dir is not None
        self.mcp_project_action.setEnabled((running or can_start) and not busy)
        self.mcp_project_action.setChecked(running)
        self.mcp_project_action.setText("Disable MCP" if running else "Enable MCP")
        if busy:
            self.mcp_project_action.setToolTip("Project operation in progress")
        elif running and self.mcp_service.url:
            self.mcp_project_action.setToolTip(f"Project MCP: {self.mcp_service.url}")
        elif can_start:
            self.mcp_project_action.setToolTip("Expose project files over local MCP")
        else:
            self.mcp_project_action.setToolTip(
                "Load or create a project before enabling MCP."
            )

    def open_main_parameters_editor(self):
        if self.orchestrator.working_dir is None:
            return

        if self.parameter_list_widget is None:
            self.parameter_list_widget = MainParametersEditor(
                path=Path(
                    self.orchestrator.working_dir / "protocols" / "main_parameters.py"
                ),
                class_name="MainParameter",
                parent=self,
            )
        self.parameter_list_widget.show()
        self.parameter_list_widget.raise_()
        self.parameter_list_widget.activateWindow()

    def close_main_parameters_editor(self) -> None:
        if self.parameter_list_widget is None:
            return
        self.parameter_list_widget.close()
        self.parameter_list_widget = None

    def recenter_views(self):
        self.drawGraph.recenter_view()
        self.protocolGraph.recenter_view()
        self.connectivityGraph.recenter_view()
        self.workflows_protocol.recenter_view()

    @override
    def initWindow(self) -> None:
        super().initWindow()
        QTimer.singleShot(1000, self._start_version_check)

    def _start_version_check(self) -> None:
        from chemunited.utils.version_check import VersionCheckThread

        self._version_check_thread = VersionCheckThread(parent=self)
        self._version_check_thread.updates_found.connect(self._on_updates_found)  # type: ignore[attr-defined]
        self._version_check_thread.start()

    def _on_updates_found(self, updates: list) -> None:
        self._pending_updates = updates
        release = self._release_page()
        if release is not None:
            update = updates[0]
            self._update_nav_item.setToolTip(
                f"ChemUnited {update.latest} is available (you have "
                f"{update.installed}). Click to open its download page."
            )
        else:
            lines = "\n".join(
                f"• {u.package}  {u.installed} → {u.latest}" for u in updates
            )
            self._update_nav_item.setToolTip(f"Updates available:\n{lines}")
        self._update_nav_item.setEnabled(True)

    def _release_page(self) -> str | None:
        """The page of the newer installer, when the installed app found one."""
        return next((u.url for u in self._pending_updates if u.url), None)

    def _on_update_clicked(self) -> None:
        # The installed app has no pip: it updates by running the new installer.
        release = self._release_page()
        if release is not None:
            webbrowser.open(release)
            return

        from chemunited.utils.update_dialog import UpdateDialog

        UpdateDialog(self._pending_updates, parent=self).exec_()

    def closeEvent(self, a0):
        if self.SimulateWindowReport.export_in_progress:
            a0.ignore()
            if not getattr(self, "_waiting_for_playback_export", False):
                self._waiting_for_playback_export = True
                self.SimulateWindowReport.export_finished.connect(
                    self._resume_close_after_export
                )
            self.SimulateWindowReport.cancel_export()
            return
        if self.mcp_service.is_running:
            self.mcp_service.stop()
        if self._version_check_thread is not None:
            # Without this, a version check still in flight when the window
            # closes can get torn down mid-run by Qt's parent/child cascade,
            # which aborts the process ("QThread: Destroyed while thread is
            # still running").
            self._version_check_thread.stop()
            self._version_check_thread.wait()
        self.SimulateWindowReport.close()
        super().closeEvent(a0)

    def _resume_close_after_export(self) -> None:
        self._waiting_for_playback_export = False
        self.SimulateWindowReport.export_finished.disconnect(
            self._resume_close_after_export
        )
        QTimer.singleShot(0, self.close)  # type: ignore[arg-type]  # Qt discards the bool return

    @pyqtSlot(str)
    def _on_current_widget_changed(self, _route_key: str) -> None:
        current_widget = self.SegmentWindow.stackedWidget.currentWidget()
        classification = getattr(current_widget, "classification", None)
        step = self._setup_step_mode(classification)
        if step is not None:
            self.orchestrator.switch_to_step(step)

    @staticmethod
    def _setup_step_mode(classification: Any) -> SetupStepMode | None:
        if isinstance(classification, SetupStepMode):
            return classification
        if isinstance(classification, str):
            return SetupStepMode.__members__.get(classification)
        return None

    def open_simulate_window(self, process: str):
        if self.orchestrator.working_dir:
            self.orchestrator.save()
            self.SimulateWindowReport.simulate(
                process=process, project_path=self.orchestrator.working_dir
            )
            self.SimulateWindowReport.show()
