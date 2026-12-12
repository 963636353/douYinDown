"""In-app QR-code login dialog for Bilibili."""

import io
import threading

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    MessageBoxBase,
    StrongBodyLabel,
)

from gui.compact_style import apply_compact_style
from platforms.bilibili import qr_login


class BilibiliQrLoginDialog(MessageBoxBase):
    """Fluent dialog displaying a Bilibili login QR code and scan status."""

    refresh_requested = pyqtSignal()
    login_succeeded = pyqtSignal(dict)
    _qr_ready = pyqtSignal(int, str, str)
    _qr_failed = pyqtSignal(int, str)
    _poll_finished = pyqtSignal(int, object)

    def __init__(self, parent=None, *, preview_mode: bool = False):
        super().__init__(parent)
        self._preview_mode = preview_mode
        self._closed = False
        self._generation = 0
        self._polling = False
        self._session = None
        self._qrcode_key = ''
        self.login_cookies = None

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._poll_once)

        self._qr_ready.connect(self._on_qr_ready)
        self._qr_failed.connect(self._on_qr_failed)
        self._poll_finished.connect(self._on_poll_finished)

        self.setClosableOnMaskClicked(True)
        self._build_ui()
        if preview_mode:
            self._show_preview_state()
        else:
            self._request_new_qr()

    def _build_ui(self):
        self.title_label = StrongBodyLabel('B站扫码登录', self)
        self.hint_label = CaptionLabel(
            '请使用手机「哔哩哔哩」App 扫描下方二维码登录，登录后可解析与下载高清视频',
            self,
        )
        self.hint_label.setWordWrap(True)

        self.qr_frame = QFrame(self)
        self.qr_frame.setFixedSize(212, 212)
        self.qr_frame.setStyleSheet(
            'QFrame { background-color: #FFFFFF; '
            'border: 1px solid rgba(0, 0, 0, 0.12); border-radius: 10px; }'
        )
        qr_layout = QVBoxLayout(self.qr_frame)
        qr_layout.setContentsMargins(10, 10, 10, 10)
        self.qr_label = QLabel(self.qr_frame)
        self.qr_label.setAlignment(Qt.AlignCenter)
        self.qr_label.setFixedSize(192, 192)
        qr_layout.addWidget(self.qr_label, 0, Qt.AlignCenter)

        qr_row = QHBoxLayout()
        qr_row.addStretch(1)
        qr_row.addWidget(self.qr_frame)
        qr_row.addStretch(1)

        self.status_label = BodyLabel('正在生成二维码…', self)
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)

        self.viewLayout.setSpacing(10)
        self.viewLayout.addWidget(self.title_label)
        self.viewLayout.addWidget(self.hint_label)
        self.viewLayout.addLayout(qr_row)
        self.viewLayout.addWidget(self.status_label)

        self.yesButton.setText('刷新二维码')
        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._on_refresh_clicked)
        self.cancelButton.setText('关闭')

        self.widget.setMinimumWidth(360)
        apply_compact_style(self)

    def _on_refresh_clicked(self):
        if self._preview_mode:
            self.set_status('界面预览模式', '#005FB8')
            return
        self.refresh_requested.emit()
        self._request_new_qr()

    def _request_new_qr(self):
        self._poll_timer.stop()
        self._polling = False
        self._generation += 1
        gen = self._generation
        self._qrcode_key = ''
        self._session = qr_login.create_login_session()
        self.yesButton.setEnabled(False)
        self.set_status('正在获取 B站登录二维码…', '#005FB8')

        def _worker():
            try:
                key, url = qr_login.generate_qrcode(self._session)
            except Exception as exc:
                self._qr_failed.emit(gen, str(exc))
                return
            self._qr_ready.emit(gen, key, url)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_qr_ready(self, gen: int, qrcode_key: str, qr_url: str):
        if self._closed or gen != self._generation:
            return
        self.yesButton.setEnabled(True)
        self._qrcode_key = qrcode_key
        try:
            self.set_qrcode_pixmap(self._render_qr_pixmap(qr_url))
        except Exception as exc:
            self.set_status(f'二维码渲染失败：{exc}', '#C42B1C')
            return
        self.set_status('请使用手机「哔哩哔哩」App 扫码', '#005FB8')
        self._poll_timer.start()

    def _on_qr_failed(self, gen: int, error: str):
        if self._closed or gen != self._generation:
            return
        self.yesButton.setEnabled(True)
        self.set_status(f'获取二维码失败：{error}', '#C42B1C')

    def _poll_once(self):
        if self._closed or self._polling or not self._qrcode_key or self._session is None:
            return
        self._polling = True
        gen = self._generation
        key = self._qrcode_key
        sess = self._session

        def _worker():
            try:
                res = qr_login.poll_qrcode(key, sess, save=True)
            except Exception as exc:
                res = qr_login.QrPollResult('error', f'网络异常：{exc}')
            self._poll_finished.emit(gen, res)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_poll_finished(self, gen: int, result):
        self._polling = False
        if self._closed or gen != self._generation:
            return
        state = getattr(result, 'state', 'error')
        msg = getattr(result, 'message', '')
        if state == 'waiting':
            self.set_status(msg or '请使用手机「哔哩哔哩」App 扫码', '#606060')
        elif state == 'scanned':
            self.set_status(msg or '已扫码，请在手机上确认登录', '#005FB8')
        elif state == 'expired':
            self._poll_timer.stop()
            self.set_status(msg or '二维码已过期，请点击“刷新二维码”', '#C42B1C')
        elif state == 'success':
            self._poll_timer.stop()
            self.login_cookies = result.cookies or {}
            self.set_status('登录成功，Cookie 已保存', '#107C10')
            self.login_succeeded.emit(self.login_cookies)
            self.accept()
        else:
            self.set_status(msg or '查询扫码状态失败', '#C42B1C')

    def _show_preview_state(self):
        self.set_qrcode_pixmap(self._build_preview_pixmap())
        self.set_status('等待扫码（界面预览模式，确认后接入真实扫码接口）', '#606060')

    def set_qrcode_pixmap(self, pixmap: QPixmap):
        scaled = pixmap.scaled(
            self.qr_label.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.qr_label.setPixmap(scaled)

    def set_status(self, text: str, color: str = '#333333'):
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f'color: {color};')

    @staticmethod
    def _build_preview_pixmap(size: int = 192) -> QPixmap:
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor('#FAFAFA'))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor('#D0D7DE'), 1.5, Qt.DashLine)
        painter.setPen(pen)
        painter.drawRoundedRect(8, 8, size - 16, size - 16, 8, 8)

        # Draw stylized QR finder corners for realistic visual preview
        corner_color = QColor('#00A1D6')
        painter.setPen(QPen(corner_color, 3))
        for x, y in ((22, 22), (size - 54, 22), (22, size - 54)):
            painter.drawRoundedRect(x, y, 32, 32, 4, 4)
            painter.fillRect(x + 9, y + 9, 14, 14, corner_color)

        painter.setPen(QColor('#59636E'))
        font = QFont('Microsoft YaHei')
        font.setPixelSize(12)
        painter.setFont(font)
        painter.drawText(
            16, size // 2 - 14, size - 32, 48,
            Qt.AlignCenter | Qt.TextWordWrap,
            'B站扫码二维码\n（界面预览）',
        )
        painter.end()
        return pixmap


    def done(self, result):
        self._closed = True
        self._poll_timer.stop()
        super().done(result)

    @staticmethod
    def _render_qr_pixmap(qr_url: str) -> QPixmap:
        import qrcode

        qr = qrcode.QRCode(border=2, box_size=6)
        qr.add_data(qr_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color='black', back_color='white')
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        pixmap = QPixmap()
        pixmap.loadFromData(buf.getvalue(), 'PNG')
        return pixmap
