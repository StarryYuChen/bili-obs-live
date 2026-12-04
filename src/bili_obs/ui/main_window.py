from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..models import LivePhase
from ..session.controller import AppController
from .achievements.popup import AchievementPopup
from .overlay.window import OverlayWindow
from .pages.achievements_page import AchievementPage
from .pages.live_page import LivePage
from .pages.mic_page import MicTuningPage
from .pages.obs_page import ObsPage
from .pages.settings_page import SettingsPage
from .pages.stats_page import StatsPage
from .pages.viewer_page import ViewerPage


class MainWindow(QMainWindow):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self.controller = controller
        self._allow_close = False
        self._pending_close = False
        self._force_exit = False
        self._services_shutdown = False
        self._tray_notice_shown = False
        self._tray_available = QSystemTrayIcon.isSystemTrayAvailable()
        self.tray_icon: QSystemTrayIcon | None = None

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
        self.viewer_page = ViewerPage(controller)
        self.obs_page = ObsPage(controller)
        self.stats_page = StatsPage(controller)
        self.achievements_page = AchievementPage(controller)
        self.mic_page = MicTuningPage(controller)
        self.settings_page = SettingsPage(controller, self.overlay)
        self.stack.addWidget(self.live_page)
        self.stack.addWidget(self.viewer_page)
        self.stack.addWidget(self.obs_page)
        self.stack.addWidget(self.stats_page)
        self.stack.addWidget(self.achievements_page)
        self.stack.addWidget(self.mic_page)
        self.stack.addWidget(self.settings_page)
        layout.addWidget(self.stack, 1)
        self.achievement_popup = AchievementPopup()
        controller.achievement_unlocked.connect(self._on_achievement)
        self.overlay.locked_changed.connect(lambda _locked: controller.note_overlay_lock_toggle())

        self.statusBar().showMessage("准备就绪")

        self.controller.phase_changed.connect(self._on_phase_for_close)
        self.controller.phase_changed.connect(self._on_phase_overlay)
        self.controller.phase_changed.connect(self._on_phase_indicator)
        self.controller.error.connect(self._on_error_for_close)
        self.controller.obs_connection_changed.connect(self._on_obs_connection)
        self.controller.danmaku_message.connect(self.overlay.append_message)
        self.controller.danmaku_status.connect(self.overlay.set_status)
        self.controller.danmaku_connected.connect(self.overlay.set_connected)
        QApplication.instance().aboutToQuit.connect(self._shutdown_services)
        self._setup_tray()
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
        for index, text in enumerate(
            ("直播控制", "观众", "OBS 遥控", "复盘统计", "成就", "麦克风调音", "设置")
        ):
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

        version = QLabel("v0.5.0")
        version.setObjectName("BrandSub")
        layout.addWidget(version)

        self.controller.account_changed.connect(self._on_account_indicator)
        return sidebar

    def _setup_tray(self) -> None:
        if not self._tray_available:
            return
        tray = QSystemTrayIcon(QApplication.windowIcon(), self)
        tray.setToolTip("BiliOBSLive")
        menu = QMenu(self)
        self.tray_toggle_main = QAction("隐藏主窗口", self)
        self.tray_toggle_main.triggered.connect(self._toggle_main)
        menu.addAction(self.tray_toggle_main)

        self.tray_toggle_overlay = QAction("显示弹幕悬浮窗", self)
        self.tray_toggle_overlay.triggered.connect(self._toggle_overlay)
        menu.addAction(self.tray_toggle_overlay)

        self.tray_toggle_lock = QAction("锁定悬浮窗（鼠标穿透）", self)
        self.tray_toggle_lock.triggered.connect(self._toggle_overlay_lock)
        menu.addAction(self.tray_toggle_lock)

        menu.addSeparator()
        self.tray_stop_live = QAction("停止直播", self)
        self.tray_stop_live.triggered.connect(self._stop_live_from_tray)
        menu.addAction(self.tray_stop_live)

        menu.addSeparator()
        quit_action = QAction("彻底退出", self)
        quit_action.triggered.connect(self._request_quit)
        menu.addAction(quit_action)

        menu.aboutToShow.connect(self._refresh_tray_menu)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self.tray_icon = tray

    def _refresh_tray_menu(self) -> None:
        visible = self.isVisible() and not self.isMinimized()
        self.tray_toggle_main.setText("隐藏主窗口" if visible else "显示主窗口")
        self.tray_toggle_overlay.setText(
            "隐藏弹幕悬浮窗" if self.overlay.isVisible() else "显示弹幕悬浮窗"
        )
        self.tray_toggle_lock.setText(
            "解锁悬浮窗（可交互）" if self.overlay.is_locked else "锁定悬浮窗（鼠标穿透）"
        )
        self.tray_stop_live.setEnabled(self.controller.is_live)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_main()

    def _show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)

    def _show_main(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _toggle_main(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self._show_main()

    def _toggle_overlay(self) -> None:
        if self.overlay.isVisible():
            self.overlay.hide_overlay()
        else:
            self.overlay.show_overlay()

    def _toggle_overlay_lock(self) -> None:
        self.overlay.set_locked(not self.overlay.is_locked)

    def _hide_if_minimized(self) -> None:
        if (
            self.isMinimized()
            and self.controller.settings.minimize_to_tray
            and self._tray_available
            and not self._force_exit
        ):
            self._hide_to_tray()

    def _hide_to_tray(self) -> None:
        if not self._tray_available:
            return
        self.hide()
        if self.tray_icon is not None and not self._tray_notice_shown:
            self.tray_icon.showMessage(
                "BiliOBSLive",
                "已最小化到系统托盘，双击托盘图标恢复。",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
            self._tray_notice_shown = True

    def _stop_live_from_tray(self) -> None:
        if self.controller.is_live:
            self.controller.stop_live()
            if self.tray_icon is not None:
                self.tray_icon.showMessage(
                    "BiliOBSLive",
                    "正在关闭 B 站直播间…",
                    QSystemTrayIcon.MessageIcon.Information,
                    2000,
                )

    def _request_quit(self) -> None:
        if self._pending_close:
            return
        if self.controller.phase in (LivePhase.STARTING, LivePhase.STOPPING):
            QMessageBox.information(self, "请稍候", "正在执行开播或下播操作，请稍后再退出。")
            return
        if self.controller.is_live:
            box = QMessageBox(self)
            box.setWindowTitle("彻底退出")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText("正在直播，退出程序会停止 B 站直播。")
            box.setInformativeText("确定要停止直播并彻底退出吗？")
            yes = box.addButton("停止直播并退出", QMessageBox.ButtonRole.AcceptRole)
            no = box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(no)
            box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            box.exec()
            if box.clickedButton() is not yes:
                return
            self._force_exit = True
            self._pending_close = True
            self.controller.stop_live()
            return
        self._force_exit = True
        self.close()

    def _on_achievement(self, definition: object, count: int) -> None:
        from ..achievements.definitions import AchievementDef

        if isinstance(definition, AchievementDef):
            self.achievement_popup.show_achievement(
                definition,
                count,
                sound_enabled=self.controller.settings.achievement_sound_enabled,
            )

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

    def _on_phase_for_close(self, phase: str, _detail: str) -> None:
        if not self._pending_close:
            return
        if phase in (str(LivePhase.IDLE), str(LivePhase.LOGGED_OUT)):
            self._pending_close = False
            QTimer.singleShot(0, self.close)
        elif phase == str(LivePhase.LIVE):
            self._pending_close = False
            self._force_exit = False

    def _on_error_for_close(self, _message: str) -> None:
        if self._pending_close:
            self._pending_close = False
            self._force_exit = False

    def _shutdown_services(self) -> None:
        if self._services_shutdown:
            return
        self._services_shutdown = True
        if self.tray_icon is not None:
            self.tray_icon.hide()
            self.tray_icon.setContextMenu(None)
            self.tray_icon = None
        self.achievement_popup.shutdown()
        self.mic_page.shutdown()
        self.overlay.shutdown()
        self.controller.shutdown()

    def _finalize_close(self) -> None:
        self._allow_close = True
        self._shutdown_services()
        QApplication.quit()

    def changeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().changeEvent(event)
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and self.controller.settings.minimize_to_tray
            and self._tray_available
            and not self._force_exit
        ):
            QTimer.singleShot(150, self._hide_if_minimized)

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._allow_close:
            self._shutdown_services()
            QApplication.quit()
            event.accept()
            return

        if self._pending_close:
            event.ignore()
            return

        if (
            not self._force_exit
            and self.controller.settings.minimize_to_tray
            and self._tray_available
        ):
            event.ignore()
            self._hide_to_tray()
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
                self._force_exit = True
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

        self._force_exit = True
        self._finalize_close()
        event.accept()
