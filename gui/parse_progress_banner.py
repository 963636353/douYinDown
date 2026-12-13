"""Animated inline parsing progress banner with elapsed timer and stop action."""

import re
from time import monotonic

from PyQt5.QtCore import QRectF, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    FluentIcon as FIF,
    IndeterminateProgressBar,
    IndeterminateProgressRing,
    PushButton,
    isDarkTheme,
    setFont,
)

from gui.compact_style import (
    FONT_SIZE_BODY,
    FONT_SIZE_CAPTION,
    apply_compact_style,
)

_PREFIX_RE = re.compile(r'^\[[^\]]+\]\s*')


def _clean_status_text(text: str) -> str:
    return _PREFIX_RE.sub('', str(text or '').strip())


class ParseProgressBanner(QFrame):
    """Compact animated banner shown while links/profiles/collections are being parsed."""

    stop_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('parseProgressBanner')
        self._started_at = 0.0
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._tick_elapsed)
        self._build_ui()
        self.hide()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 8, 10, 8)
        root.setSpacing(6)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self.spinner = IndeterminateProgressRing(self)
        self.spinner.setFixedSize(16, 16)
        self.spinner.setStrokeWidth(2)

        self.status_label = BodyLabel('正在解析，请稍候…', self)
        self.status_label.setWordWrap(True)
        self.elapsed_label = CaptionLabel('已耗时 0s', self)

        self.stop_btn = PushButton(FIF.CLOSE, '停止解析', self)
        self.stop_btn.clicked.connect(self.stop_requested.emit)

        row.addWidget(self.spinner, 0)
        row.addWidget(self.status_label, 1)
        row.addWidget(self.elapsed_label, 0)
        row.addWidget(self.stop_btn, 0)
        root.addLayout(row)

        self.progress_bar = IndeterminateProgressBar(self)
        self.progress_bar.setFixedHeight(3)
        root.addWidget(self.progress_bar)

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        apply_compact_style(self)
        setFont(self.status_label, FONT_SIZE_BODY)
        setFont(self.elapsed_label, FONT_SIZE_CAPTION)

    def paintEvent(self, event):
        super().paintEvent(event)
        if isDarkTheme():
            bg, border, accent = QColor(96, 205, 255, 24), QColor(96, 205, 255, 76), QColor('#60CDFF')
        else:
            bg, border, accent = QColor(0, 120, 212, 16), QColor(0, 120, 212, 64), QColor('#0078D4')
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 6, 6)
        painter.fillPath(path, bg)
        painter.setPen(QPen(border, 1))
        painter.drawPath(path)

        painter.save()
        painter.setClipPath(path)
        painter.fillRect(QRectF(rect.left(), rect.top(), 3.5, rect.height()), accent)
        painter.restore()

    def _tick_elapsed(self):
        elapsed = max(0, int(monotonic() - self._started_at))
        self.elapsed_label.setText(f'已耗时 {elapsed}s')

    def start(self, initial_text: str = '正在解析，请稍候…'):
        self._started_at = monotonic()
        self.status_label.setText(_clean_status_text(initial_text) or '正在解析，请稍候…')
        self.elapsed_label.setText('已耗时 0s')
        self.stop_btn.setEnabled(True)
        self.stop_btn.setText('停止解析')
        self.spinner.start()
        self.progress_bar.start()
        self._elapsed_timer.start()
        self.show()

    def update_status(self, text: str):
        cleaned = _clean_status_text(text)
        if cleaned:
            self.status_label.setText(cleaned)

    def mark_stopping(self):
        self.stop_btn.setEnabled(False)
        self.stop_btn.setText('正在停止...')
        self.status_label.setText('正在停止解析，已解析的作品将保留…')

    def finish(self):
        self._elapsed_timer.stop()
        self.spinner.stop()
        self.progress_bar.stop()
        self.hide()
