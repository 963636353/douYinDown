"""Reusable input controls shared across platform download tabs."""

from datetime import datetime, time as datetime_time

from PyQt5.QtCore import QDate, Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QHBoxLayout, QShortcut, QWidget
from qfluentwidgets import (
    BodyLabel,
    CheckBox,
    DateEdit,
    FluentIcon as FIF,
    PrimaryPushButton,
    PushButton,
    RadioButton,
    TextEdit,
)

from core.cookie_manager import load_cookies
from gui.compact_style import CARD_SPACING


class DateFilterCollectionRow(QWidget):
    """Reusable profile publish-date filter plus expand-collection checkbox row."""

    def __init__(
        self,
        parent=None,
        *,
        date_tooltip: str = '仅对作者主页链接生效，不影响合集与单视频解析',
        collection_tooltip: str = '勾选后，粘贴属于合集的单作品链接时，将自动解析所属完整合集并选集',
        show_collection_check: bool = True,
    ):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.date_filter_check = CheckBox('主页按发布日期筛选', self)
        self.date_filter_check.setToolTip(date_tooltip)
        today = QDate.currentDate()
        self.start_date_edit = DateEdit(self)
        self.start_date_edit.setDisplayFormat('yyyy-MM-dd')
        self.start_date_edit.setDate(today.addDays(-30))
        self.start_date_edit.setFixedWidth(148)
        self.end_date_edit = DateEdit(self)
        self.end_date_edit.setDisplayFormat('yyyy-MM-dd')
        self.end_date_edit.setDate(today)
        self.end_date_edit.setFixedWidth(148)
        self.date_filter_check.stateChanged.connect(self.sync_enabled)

        layout.addWidget(self.date_filter_check)
        layout.addWidget(BodyLabel('开始:', self))
        layout.addWidget(self.start_date_edit)
        layout.addWidget(BodyLabel('结束:', self))
        layout.addWidget(self.end_date_edit)

        self.expand_collection_check = CheckBox('解析视频所属合集', self)
        self.expand_collection_check.setToolTip(collection_tooltip)
        if show_collection_check:
            layout.addSpacing(10)
            layout.addWidget(self.expand_collection_check)
        else:
            self.expand_collection_check.hide()
        layout.addStretch(1)
        self.sync_enabled()

    def sync_enabled(self, *_):
        enabled = self.date_filter_check.isChecked()
        self.start_date_edit.setEnabled(enabled)
        self.end_date_edit.setEnabled(enabled)

    def date_range(self):
        if not self.date_filter_check.isChecked():
            return None, None, ''
        start_date = self.start_date_edit.date().toPyDate()
        end_date = self.end_date_edit.date().toPyDate()
        if start_date > end_date:
            raise ValueError('开始日期不能晚于结束日期')
        start_ts = int(datetime.combine(start_date, datetime_time.min).timestamp())
        end_ts = int(datetime.combine(end_date, datetime_time.max).timestamp())
        return start_ts, end_ts, f'{start_date:%Y-%m-%d} 至 {end_date:%Y-%m-%d}'


class UrlInputRow(QWidget):
    """Reusable multiline URL input box paired with a parse button and Ctrl+Return shortcut."""

    def __init__(self, placeholder: str, on_parse, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(CARD_SPACING)

        self.url_text = TextEdit(self)
        # 分享内容可能携带网页配色；链接输入只接收纯文本。
        self.url_text.setAcceptRichText(False)
        self.url_text.setPlaceholderText(placeholder)
        self.url_text.setFixedHeight(84)
        layout.addWidget(self.url_text, 1)

        self.parse_btn = PrimaryPushButton(FIF.SEARCH, '解析', self)
        self.parse_btn.clicked.connect(on_parse)
        layout.addWidget(self.parse_btn, 0, Qt.AlignTop)
        QShortcut(QKeySequence('Ctrl+Return'), self.url_text, on_parse)


class LoginStatusBadge(QWidget):
    """Reusable login status badge + quick login button for dedicated platform tabs."""

    def __init__(self, icon, on_login, parent=None, button_text: str = '扫码登录'):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.badge_label = BodyLabel('未登录', self)
        self.login_btn = PushButton(icon, button_text, self)
        self.login_btn.clicked.connect(on_login)
        layout.addWidget(self.badge_label)
        layout.addWidget(self.login_btn)

    def refresh(self, platform) -> bool:
        cookies = load_cookies(platform.name) if platform else None
        logged_in = bool(
            platform and cookies and any(cookies.get(k) for k in platform.session_cookie_names)
        )
        if logged_in:
            self.badge_label.setText('已登录')
            self.badge_label.setStyleSheet('color: #107C10; font-weight: 600;')
        else:
            self.badge_label.setText('未登录')
            self.badge_label.setStyleSheet('color: #C42B1C; font-weight: 600;')
        return logged_in


def build_hidden_media_radios(parent) -> tuple:
    """Create hidden video/audio radios for video-only minimalist tabs."""
    video_radio = RadioButton('视频', parent)
    video_radio.setChecked(True)
    video_radio.hide()
    audio_radio = RadioButton('音频', parent)
    audio_radio.hide()
    return video_radio, audio_radio
