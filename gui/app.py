import threading
from datetime import datetime

from PyQt5.QtCore import Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QDesktopServices  # noqa: F401 - re-exported for test patch targets
from PyQt5.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    FluentIcon as FIF,
    FluentWindow,
    Theme,
    setTheme,
    setThemeColor,
    setFont,
)

from core.paths import ensure_runtime_dirs, runtime_path
from core.update_checker import fetch_update_info, has_new_version
from gui.about_tab import AboutTab
from gui.authorization_tab import AuthorizationTab
from gui.compact_style import (
    FONT_SIZE_CAPTION,
    NAVIGATION_WIDTH,
    TITLE_BAR_HEIGHT,
    apply_compact_style,
    apply_compact_window_chrome,
)
from gui.bilibili_download_tab import BilibiliDownloadTab
from gui.download_tab import DownloadTab
from gui.login_tab import LoginTab
from gui.platform_icons import BILIBILI_ICON, DOUYIN_ICON, XIAOHONGSHU_ICON
from gui.settings_tab import SettingsTab
from gui.xiaohongshu_download_tab import XiaohongshuDownloadTab
from gui.startup_dialogs import (
    AnnouncementDialog,
    UpdateCheckFailedDialog,
    UpdateDialog,
)


_TITLE_BAR_HEIGHT = TITLE_BAR_HEIGHT
_NAVIGATION_WIDTH = NAVIGATION_WIDTH


class MainWindow(FluentWindow):
    """Main application window with QFluentWidgets left navigation."""

    update_checked = pyqtSignal(object)
    update_status = pyqtSignal(str)
    update_check_failed = pyqtSignal(str)

    def __init__(self, platforms):
        super().__init__()
        self.platforms = platforms
        self._startup_notices_handled = False
        self._closing = False
        self.update_checked.connect(self._handle_update_info)
        self.update_status.connect(self._status_log)
        self.update_check_failed.connect(self._show_update_check_failed_dialog)
        setTheme(Theme.AUTO)
        setThemeColor('#0078D4')

        self.setWindowTitle('青柠视频下载')
        self.resize(900, 620)
        self.setMinimumSize(740, 500)

        self._configure_content_area()
        self._configure_navigation()
        self._build_status_bar()
        self._build_ui()
        apply_compact_style(self)
        apply_compact_window_chrome(self)
        setFont(self.status_label, FONT_SIZE_CAPTION)
        self._sync_title_bar()
        QTimer.singleShot(500, self._start_update_check)

    def _configure_content_area(self):
        self.hBoxLayout.setContentsMargins(0, _TITLE_BAR_HEIGHT, 0, 0)
        self.widgetLayout.setContentsMargins(0, 0, 0, 0)

    def _configure_navigation(self):
        self.navigationInterface.setExpandWidth(_NAVIGATION_WIDTH)
        self.navigationInterface.setMinimumExpandWidth(0)
        self.navigationInterface.setMenuButtonVisible(False)
        self.navigationInterface.setReturnButtonVisible(False)
        self.navigationInterface.setCollapsible(False)
        self.navigationInterface.expand(False)
        self.navigationInterface.setFixedWidth(_NAVIGATION_WIDTH)

    def _sync_title_bar(self):
        self.titleBar.move(0, 0)
        self.titleBar.resize(self.width(), _TITLE_BAR_HEIGHT)

    def _build_status_bar(self):
        self.content_wrapper = QWidget(self)
        wrapper_layout = QVBoxLayout(self.content_wrapper)
        wrapper_layout.setContentsMargins(0, 0, 0, 0)
        wrapper_layout.setSpacing(0)

        self.widgetLayout.removeWidget(self.stackedWidget)
        wrapper_layout.addWidget(self.stackedWidget, 1)

        status_bar = QWidget(self.content_wrapper)
        status_bar.setObjectName('statusBar')
        status_layout = QHBoxLayout(status_bar)
        status_layout.setContentsMargins(14, 4, 14, 5)
        status_layout.setSpacing(0)
        self.status_label = BodyLabel('就绪', status_bar)
        setFont(self.status_label, FONT_SIZE_CAPTION)
        status_layout.addWidget(self.status_label)
        wrapper_layout.addWidget(status_bar)

        self.widgetLayout.addWidget(self.content_wrapper)
        self.content_wrapper.setStyleSheet(
            '#statusBar { border-top: 1px solid rgba(0, 0, 0, 0.08); }'
        )

    def _build_ui(self):
        douyin_platform = next((p for p in self.platforms if p.name == 'douyin'), None)
        if douyin_platform is None and self.platforms:
            douyin_platform = self.platforms[0]
        bilibili_platform = next((p for p in self.platforms if p.name == 'bilibili'), None)
        xhs_platform = next((p for p in self.platforms if p.name == 'xiaohongshu'), None)

        self.settings_tab = SettingsTab(self, status_callback=self._status_log)
        self.authorization_tab = AuthorizationTab(self)
        self.authorization_tab.hide()
        self.login_tab = LoginTab(
            self,
            platforms=self.platforms,
            status_callback=self._status_log,
        )
        self.download_tab = DownloadTab(
            self,
            platforms=[douyin_platform] if douyin_platform is not None else [],
            status_callback=self._status_log,
            settings_getter=self.settings_tab.get_config,
            authorization_check=self.authorization_tab.ensure_authorized,
            download_success_callback=self.authorization_tab.record_video_download,
            navigate_callback=self._navigate_to,
            show_platform_selector=False,
            switch_platform_callback=self._switch_platform_with_urls,
        )
        self.settings_tab.config_saved.connect(self.download_tab.apply_settings)

        self.bilibili_download_tab = None
        if bilibili_platform is not None:
            self.bilibili_download_tab = BilibiliDownloadTab(
                self,
                platform=bilibili_platform,
                status_callback=self._status_log,
                settings_getter=self.settings_tab.get_config,
                authorization_check=self.authorization_tab.ensure_authorized,
                download_success_callback=self.authorization_tab.record_video_download,
                navigate_callback=self._navigate_to,
                switch_platform_callback=self._switch_platform_with_urls,
                preview_mode=False,
            )
            self.settings_tab.config_saved.connect(self.bilibili_download_tab.apply_settings)
            self.login_tab.login_status_changed.connect(
                lambda name: self.bilibili_download_tab.refresh_login_badge()
                if name == 'bilibili' else None
            )
            self.bilibili_download_tab.login_status_changed.connect(
                lambda name: self.login_tab._refresh_status()
                if self.login_tab.platform and self.login_tab.platform.name == name else None
            )

        self.xiaohongshu_download_tab = None
        if xhs_platform is not None:
            self.xiaohongshu_download_tab = XiaohongshuDownloadTab(
                self,
                platform=xhs_platform,
                status_callback=self._status_log,
                settings_getter=self.settings_tab.get_config,
                authorization_check=self.authorization_tab.ensure_authorized,
                download_success_callback=self.authorization_tab.record_video_download,
                navigate_callback=self._navigate_to,
                switch_platform_callback=self._switch_platform_with_urls,
                preview_mode=False,
            )
            self.settings_tab.config_saved.connect(self.xiaohongshu_download_tab.apply_settings)
            self.login_tab.login_status_changed.connect(
                lambda name: self.xiaohongshu_download_tab.refresh_login_badge()
                if name == 'xiaohongshu' else None
            )

        self.about_tab = AboutTab(self)
        self.authorization_tab.computer_uuid_changed.connect(self.about_tab.set_computer_uuid)
        if self.authorization_tab.computer_uuid:
            self.about_tab.set_computer_uuid(self.authorization_tab.computer_uuid)

        self.addSubInterface(self.download_tab, DOUYIN_ICON, '抖音下载')
        if self.bilibili_download_tab is not None:
            self.addSubInterface(self.bilibili_download_tab, BILIBILI_ICON, 'B站下载')
        if self.xiaohongshu_download_tab is not None:
            self.addSubInterface(self.xiaohongshu_download_tab, XIAOHONGSHU_ICON, '小红书下载')
        self.addSubInterface(self.login_tab, FIF.FINGERPRINT, '账号登录')
        self.addSubInterface(self.settings_tab, FIF.SETTING, '设置')
        self.addSubInterface(self.about_tab, FIF.INFO, '说明')

    def _navigate_to(self, target):
        if target and target.startswith('login:'):
            platform_name = target.split(':', 1)[1]
            self.login_tab.select_platform(platform_name)
            self.switchTo(self.login_tab)
            return
        targets = {
            'download': self.download_tab,
            'douyin': self.download_tab,
            'bilibili': self.bilibili_download_tab,
            'xiaohongshu': self.xiaohongshu_download_tab,
            'login': self.login_tab,
            'settings': self.settings_tab,
            'about': self.about_tab,
        }
        widget = targets.get(target)
        if widget is not None:
            self.switchTo(widget)

    def _switch_platform_with_urls(self, target_platform, urls):
        tab_map = {
            'douyin': (self.download_tab, '抖音'),
            'bilibili': (self.bilibili_download_tab, 'B站'),
            'xiaohongshu': (self.xiaohongshu_download_tab, '小红书'),
        }
        target_widget, label = tab_map.get(target_platform, (self.download_tab, '抖音'))
        if target_widget is None:
            return
        self.switchTo(target_widget)
        if urls:
            target_widget.url_text.setPlainText('\n'.join(urls))
            self._status_log(
                f'[*] 已切换到{label}下载页，并自动带入 {len(urls)} 条链接'
            )

    @pyqtSlot(str)
    def _status_log(self, message):
        self.status_label.setText(message[:120])
        try:
            print(message)
        except Exception:
            pass
        try:
            ensure_runtime_dirs()
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            log_message = message.replace('\r', '').rstrip()
            with open(runtime_path('logs', 'app.log'), 'a', encoding='utf-8') as log_file:
                log_file.write(f'[{timestamp}] {log_message}\n')
        except Exception:
            pass

    def _start_update_check(self):
        if self._closing or self._startup_notices_handled:
            return
        self.update_status.emit('[*] 正在检查软件更新...')

        def _worker():
            try:
                update_info = fetch_update_info()
                if not self._closing:
                    self.update_checked.emit(update_info)
            except Exception as exc:
                if not self._closing:
                    self.update_check_failed.emit(str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    @pyqtSlot(object)
    def _handle_update_info(self, update_info):
        if self._closing or self._startup_notices_handled:
            return
        # 在打开模态窗口前标记，重复信号或嵌套事件循环不会叠加公告。
        self._startup_notices_handled = True
        if has_new_version(update_info):
            self._show_update_dialog(update_info)
            if update_info.forced_upgrade:
                return
        else:
            self._status_log('[OK] 当前已是最新版本')
        if not self._closing and update_info.announcement:
            self._show_announcement(update_info.announcement)

    @pyqtSlot(object)
    def _show_update_dialog(self, update_info):
        dialog = UpdateDialog(update_info, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
        if update_info.forced_upgrade:
            QApplication.quit()

    def _show_announcement(self, announcement):
        dialog = AnnouncementDialog(announcement, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    @pyqtSlot(str)
    def _show_update_check_failed_dialog(self, reason):
        if self._closing or self._startup_notices_handled:
            return
        self._startup_notices_handled = True
        dialog = UpdateCheckFailedDialog(reason, self)
        dialog.exec()
        QApplication.quit()

    def closeEvent(self, event):
        self._closing = True
        super().closeEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_title_bar()
