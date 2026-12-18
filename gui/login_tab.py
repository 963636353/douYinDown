import logging
import threading

from PyQt5.QtCore import Qt, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CardWidget,
    FluentIcon as FIF,
    MessageBox,
    PrimaryPushButton,
    PushButton,
    SegmentedWidget,
    StrongBodyLabel,
)

from core.browser_login import perform_browser_login
from core.cookie_manager import clear_cookies, load_cookies
from gui.compact_style import (
    CARD_MARGINS,
    CARD_SPACING,
    PAGE_MARGINS,
    PAGE_SPACING,
    apply_compact_style,
)
from gui.platform_registry import get_platform_ui_spec


class LoginTab(QWidget):
    """Page for managing platform login and cookies."""

    status_message = pyqtSignal(str)
    scan_ready = pyqtSignal(str)
    login_done = pyqtSignal(object)
    login_status_changed = pyqtSignal(str)

    def __init__(self, parent, platform=None, status_callback=None, platforms=None):
        super().__init__(parent)
        self.setObjectName('loginInterface')
        if platforms is not None:
            self.platform_list = [p for p in platforms if p is not None]
        elif platform is not None:
            self.platform_list = [platform]
        else:
            self.platform_list = []
        self.platform = self.platform_list[0] if self.platform_list else None
        self.status_callback = status_callback
        self._cookies = None
        self._last_login_message = ''

        if status_callback is not None:
            self.status_message.connect(status_callback)
        self.scan_ready.connect(self._show_scan_status)
        self.login_done.connect(self._login_done)

        self._build_ui()
        self._sync_platform_ui()
        self._refresh_status()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(*PAGE_MARGINS)
        root.setSpacing(PAGE_SPACING)

        self.platform_pivot = SegmentedWidget(self)
        for p in self.platform_list:
            self.platform_pivot.addItem(
                routeKey=p.name,
                text=f'{p.display_name}账号',
                onClick=lambda _checked=False, name=p.name: self.select_platform(name),
            )
        if self.platform is not None:
            self.platform_pivot.setCurrentItem(self.platform.name)
        if len(self.platform_list) > 1:
            root.addWidget(self.platform_pivot, 0, Qt.AlignLeft)
        else:
            self.platform_pivot.hide()

        status_card = CardWidget(self)
        status_layout = QGridLayout(status_card)
        status_layout.setContentsMargins(*CARD_MARGINS)
        status_layout.setHorizontalSpacing(CARD_SPACING)
        status_layout.setVerticalSpacing(CARD_SPACING)

        self.status_value = StrongBodyLabel('未知', status_card)
        self.cookie_path_value = BodyLabel(self._cookie_path(), status_card)
        status_layout.addWidget(BodyLabel('状态:', status_card), 0, 0, Qt.AlignRight)
        status_layout.addWidget(self.status_value, 0, 1)
        status_layout.addWidget(BodyLabel('Cookie 文件:', status_card), 1, 0, Qt.AlignRight)
        status_layout.addWidget(self.cookie_path_value, 1, 1)
        status_layout.setColumnStretch(1, 1)
        root.addWidget(status_card)

        action_card = CardWidget(self)
        action_layout = QHBoxLayout(action_card)
        action_layout.setContentsMargins(*CARD_MARGINS)
        action_layout.setSpacing(CARD_SPACING)

        self.login_btn = PrimaryPushButton(FIF.FINGERPRINT, '浏览器扫码登录', action_card)
        self.login_btn.clicked.connect(self._start_login)
        self.clear_btn = PushButton(FIF.DELETE, '清除 Cookie', action_card)
        self.clear_btn.clicked.connect(self._do_clear_cookies)
        self.verify_btn = PushButton(FIF.SYNC, '检查登录信息', action_card)
        self.verify_btn.clicked.connect(self._refresh_status)
        action_layout.addWidget(self.login_btn)
        action_layout.addWidget(self.clear_btn)
        action_layout.addWidget(self.verify_btn)
        action_layout.addStretch(1)
        root.addWidget(action_card)

        hint_card = CardWidget(self)
        hint_layout = QVBoxLayout(hint_card)
        hint_layout.setContentsMargins(*CARD_MARGINS)
        hint_layout.setSpacing(CARD_SPACING)
        hint_layout.addWidget(StrongBodyLabel('使用说明', hint_card))
        self.hint_text = BodyLabel('', hint_card)
        self.hint_text.setWordWrap(True)
        hint_layout.addWidget(self.hint_text)
        self.chrome_download_btn = PushButton(FIF.LINK, '下载 Chrome 浏览器', hint_card)
        self.chrome_download_btn.clicked.connect(self._open_chrome_download)
        hint_layout.addWidget(self.chrome_download_btn, 0, Qt.AlignLeft)
        root.addWidget(hint_card)
        root.addStretch(1)
        apply_compact_style(self)

    def select_platform(self, platform_name: str):
        target = next((p for p in self.platform_list if p.name == platform_name), None)
        if target is None:
            return
        self.platform = target
        if len(self.platform_list) > 1:
            self.platform_pivot.setCurrentItem(target.name)
        self._sync_platform_ui()
        self._refresh_status()

    def _current_ui_spec(self):
        return get_platform_ui_spec(self.platform.name) if self.platform else None

    def _sync_platform_ui(self):
        self.cookie_path_value.setText(self._cookie_path())
        spec = self._current_ui_spec()
        if spec and spec.in_app_qr_dialog_cls is not None:
            self.login_btn.setIcon(FIF.QRCODE)
            self.login_btn.setText('软件内扫码登录')
            self.hint_text.setText(spec.login_hint)
            self.chrome_download_btn.hide()
            return

        platform_name = self.platform.display_name if self.platform else '平台'
        self.login_btn.setIcon(FIF.FINGERPRINT)
        self.login_btn.setText('浏览器扫码登录')
        default_hint = (
            '1. 点击“浏览器扫码登录”按钮\n'
            f'2. 软件会用本机 Edge 或 Chrome 打开{platform_name}登录页\n'
            f'3. 使用{platform_name} App 扫描二维码\n'
            '4. 登录成功后 Cookie 将自动保存，窗口自动关闭'
        )
        self.hint_text.setText(spec.login_hint if spec else default_hint)
        self.chrome_download_btn.show()

    def _cookie_path(self):
        if not self.platform:
            return '未配置平台'
        return f'cookies/{self.platform.name}_cookies.txt'

    def _set_status(self, text, color):
        self.status_value.setText(text)
        self.status_value.setStyleSheet(f'color: {color};')

    def _show_scan_status(self, prompt):
        self._set_status(prompt, '#005FB8')

    def refresh_status(self):
        if not self.platform:
            self._cookies = None
            self._set_status('无可用平台', '#C42B1C')
            self.status_message.emit('[!] 没有可用的平台')
            return

        cookies = load_cookies(self.platform.name)
        if cookies and any(cookies.get(k) for k in self.platform.session_cookie_names):
            self._cookies = cookies
            self._set_status('已保存登录信息', '#107C10')
            self.status_message.emit(
                f'[OK] 本地{self.platform.display_name}登录 Cookie 存在且未过期；实际访问结果以平台接口为准'
            )
        else:
            self._cookies = None
            self._set_status('未登录', '#C42B1C')
            self.status_message.emit(
                f'[!] {self.platform.display_name}登录 Cookie 缺失或已过期，请重新扫码登录'
            )

    _refresh_status = refresh_status

    def _open_chrome_download(self):
        url = 'https://www.google.cn/chrome/index.html'
        if QDesktopServices.openUrl(QUrl(url)):
            self.status_message.emit('[OK] 已打开 Chrome 下载页面')
            return

        self._show_message('错误', f'无法打开 Chrome 下载页面，请手动访问 {url}')

    def _start_login(self):
        if not self.platform:
            self._show_message('错误', '没有可用的平台')
            return

        spec = self._current_ui_spec()
        if spec and spec.in_app_qr_dialog_cls is not None:
            dialog = spec.in_app_qr_dialog_cls(self.window(), preview_mode=False)
            try:
                accepted = bool(dialog.exec())
            finally:
                dialog.deleteLater()
            self.refresh_status()
            self.login_status_changed.emit(self.platform.name)
            if accepted and self._cookies:
                self.status_message.emit(f'[OK] {self.platform.display_name}登录成功，登录信息已保存')
                self._show_message('登录成功', f'{self.platform.display_name}登录信息已保存，可以开始解析下载视频。')
            return

        self.login_btn.setEnabled(False)
        self.login_btn.setText('登录中...')
        self._set_status('正在打开浏览器...', '#005FB8')

        def _login_thread():
            last_message = {'text': ''}

            def _emit_status(message):
                message = str(message)
                cleaned = message.replace('\r', '').strip()
                if cleaned:
                    last_message['text'] = cleaned
                self.status_message.emit(message)

            try:
                result = perform_browser_login(self.platform, _emit_status, on_scan_ready=self.scan_ready.emit)
            except Exception as exc:
                logging.getLogger(__name__).error(
                    '浏览器扫码登录线程异常: platform=%s, exc_type=%s, detail=%s',
                    getattr(self.platform, 'name', ''),
                    type(exc).__name__,
                    exc,
                    exc_info=True,
                )
                result = None
                _emit_status(f'[!] 登录线程异常: {exc}')
            self.login_done.emit((result, last_message['text']))

        threading.Thread(target=_login_thread, daemon=True).start()

    def _login_done(self, payload):
        last_message = ''
        result = payload
        if isinstance(payload, tuple) and len(payload) == 2:
            result, last_message = payload
        self._last_login_message = last_message

        self.login_btn.setEnabled(True)
        self._sync_platform_ui()
        if result:
            self._cookies = result
            self._set_status('已保存登录信息', '#107C10')
            self.status_message.emit('[OK] 登录成功，登录信息已保存')
            if self.platform:
                self.login_status_changed.emit(self.platform.name)
            self._show_message('登录成功', '登录信息已保存，可以开始解析视频。')
        else:
            self._set_status('登录失败', '#C42B1C')
            self.status_message.emit('[!] 登录失败')
            detail = last_message or '浏览器未能启动或未取得登录 Cookie'
            logging.getLogger(__name__).warning(
                '平台登录未完成: platform=%s, detail=%s',
                getattr(self.platform, 'name', ''),
                detail,
            )
            self._show_message(
                '登录失败',
                f'{detail}\n\n详细日志见 logs/app.log。',
            )

    def _do_clear_cookies(self):
        if not self.platform:
            self._show_message('错误', '没有可用的平台')
            return

        dialog = MessageBox(
            '确认',
            f'确定要清除{self.platform.display_name} Cookie 吗？需要重新登录才能使用。',
            self.window(),
        )
        dialog.yesButton.setText('确定')
        dialog.cancelButton.setText('取消')
        apply_compact_style(dialog)
        if not dialog.exec():
            return

        clear_cookies(self.platform.name)
        self._refresh_status()
        self.login_status_changed.emit(self.platform.name)
        self.status_message.emit(f'[OK] {self.platform.display_name} Cookie 已清除')

    def _show_message(self, title, content):
        dialog = MessageBox(title, content, self.window())
        dialog.hideCancelButton()
        dialog.yesButton.setText('知道了')
        apply_compact_style(dialog)
        dialog.exec()

    def get_cookies(self):
        if not self._cookies:
            self._refresh_status()
        return self._cookies
