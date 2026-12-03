from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..models import LivePhase
from ..session.controller import AppController
from .overlay.window import OverlayWindow
from .pages.live_page import LivePage
from .pages.settings_page import SettingsPage


class MainWindow(QMainWindow):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self.controller = controller
        self._allow_close = False
        self._pending_close = False
        self._services_shutdown = False

        self.setWindowTitle("BiliOBSLive - B 站直播与 OBS 联动")
        self.setWindowIcon(QApplication.windowIcon())
        self.resize(1020, 720)
        self.setMinimumSize(900, 640)

        central = QWidget()
        central.setObjectName("Root")
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_sidebar())

        self.overlay = OverlayWindow(controller)
        self.stack = QStackedWidget()
        self.live_page = LivePage(controller)
        self.settings_page = SettingsPage(controller, self.overlay)
        self.stack.addWidget(self.live_page)
        self.stack.addWidget(self.settings_page)
        layout.addWidget(self.stack, 1)

        self.statusBar().showMessage("准备就绪")

        self.controller.phase_changed.connect(self._on_phase_for_close)
        self.controller.phase_changed.connect(self._on_phase_overlay)
        self.controller.error.connect(self._on_error_for_close)
        self.controller.obs_connection_changed.connect(self._on_obs_connection)
        self.controller.danmaku_message.connect(self.overlay.append_message)
        self.controller.danmaku_status.connect(self.overlay.set_status)
        self.controller.danmaku_connected.connect(self.overlay.set_connected)
        QApplication.instance().aboutToQuit.connect(self._shutdown_services)
        if controller.settings.overlay_visible:
            self.overlay.show_overlay()

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(210)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 20, 16, 18)
        layout.setSpacing(8)

        brand = QLabel("BiliOBS")
        brand.setObjectName("Brand")
        layout.addWidget(brand)
        brand_sub = QLabel("LIVE CONTROL")
        brand_sub.setObjectName("BrandSub")
        layout.addWidget(brand_sub)
        layout.addSpacing(18)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for index, text in enumerate(("直播控制", "设置")):
            button = QPushButton(text)
            button.setObjectName("SidebarButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, i=index: self._show_page(i))
            self.nav_group.addButton(button, index)
            layout.addWidget(button)
        self.nav_group.button(0).setChecked(True)

        layout.addStretch(1)

        self.obs_indicator = QLabel("● OBS 未连接")
        self.obs_indicator.setObjectName("TinyMuted")
        self.obs_indicator.setStyleSheet("color: #9ca3af;")
        layout.addWidget(self.obs_indicator)

        self.account_indicator = QLabel("○ 未登录")
        self.account_indicator.setObjectName("TinyMuted")
        self.account_indicator.setStyleSheet("color: #9ca3af;")
        layout.addWidget(self.account_indicator)

        version = QLabel("阶段 3 · v0.3.0")
        version.setObjectName("BrandSub")
        layout.addWidget(version)

        self.controller.account_changed.connect(self._on_account_indicator)
        self.controller.phase_changed.connect(self._on_phase_indicator)
        return sidebar

    def _show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)

    def _on_account_indicator(self, account: object) -> None:
        if account is None:
            self.account_indicator.setText("○ 未登录")
            self.account_indicator.setStyleSheet("color: #9ca3af;")
        else:
            uname = getattr(account, "uname", "已登录")
            self.account_indicator.setText(f"● {uname}")
            self.account_indicator.setStyleSheet("color: #047857;")

    def _on_phase_indicator(self, phase: str, _detail: str) -> None:
        labels = {
            str(LivePhase.LOGGED_OUT): "未登录",
            str(LivePhase.IDLE): "待开播",
            str(LivePhase.STARTING): "开播中",
            str(LivePhase.LIVE): "直播中",
            str(LivePhase.STOPPING): "下播中",
        }
        self.statusBar().showMessage(labels.get(phase, phase))

    def _on_obs_connection(self, connected: bool, message: str) -> None:
        if connected:
            self.obs_indicator.setText("● OBS 已连接")
            self.obs_indicator.setStyleSheet("color: #047857;")
            self.obs_indicator.setToolTip("")
        else:
            self.obs_indicator.setText("● OBS 未连接")
            self.obs_indicator.setStyleSheet("color: #9ca3af;")
            self.obs_indicator.setToolTip(message)

    def _on_phase_overlay(self, phase: str, _detail: str) -> None:
        if phase == str(LivePhase.LIVE) and self.controller.settings.overlay_auto_show:
            self.overlay.show_overlay()

    def _shutdown_services(self) -> None:
        if self._services_shutdown:
            return
        self._services_shutdown = True
        self.overlay.shutdown()
        self.controller.shutdown()

    def _on_phase_for_close(self, phase: str, _detail: str) -> None:
        if not self._pending_close:
            return
        if phase == str(LivePhase.IDLE) or phase == str(LivePhase.LOGGED_OUT):
            self._pending_close = False
            QTimer.singleShot(0, self.close)
        elif phase == str(LivePhase.LIVE):
            self._pending_close = False

    def _on_error_for_close(self, _message: str) -> None:
        if self._pending_close:
            self._pending_close = False

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._allow_close:
            self._shutdown_services()
            event.accept()
            return

        if self._pending_close:
            event.ignore()
            return

        if self.controller.is_live:
            box = QMessageBox(self)
            box.setWindowTitle("退出程序")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText("正在直播，退出程序会停止 B 站直播。")
            box.setInformativeText("确定要退出吗？")
            yes = box.addButton("停止直播并退出", QMessageBox.ButtonRole.AcceptRole)
            no = box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(no)
            box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            box.exec()
            if box.clickedButton() is yes:
                self._pending_close = True
                self.controller.stop_live()
                event.ignore()
            else:
                event.ignore()
            return

        if self.controller.phase in (LivePhase.STARTING, LivePhase.STOPPING):
            QMessageBox.information(self, "请稍候", "正在执行开播或下播操作，请稍后再退出。")
            event.ignore()
            return

        self._allow_close = True
        self._shutdown_services()
        event.accept()
