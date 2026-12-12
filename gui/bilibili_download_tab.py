"""Dedicated Bilibili download page reusing DownloadTab queue & list infrastructure."""

import re

from PyQt5.QtCore import QDate, Qt, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QShortcut,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CardWidget,
    CheckBox,
    ComboBox,
    DateEdit,
    FluentIcon as FIF,
    PrimaryPushButton,
    PushButton,
    RadioButton,
    TextEdit,
)

from core.cookie_manager import load_cookies
from core.url_extractor import extract_urls
from gui.bilibili_qr_dialog import BilibiliQrLoginDialog
from gui.compact_style import CARD_MARGINS, CARD_SPACING
from gui.download_tab import DownloadTab
from platforms.bilibili.url_parser import normalize_input_url

BILIBILI_QUALITY_PREFERENCES = (
    ('highest', '最高可用'),
    ('2160', '4K (2160p)'),
    ('1080p60', '1080P60'),
    ('1080p+', '1080P高码率'),
    ('1080', '1080P'),
    ('720', '720P'),
    ('480', '480P'),
    ('lowest', '最低可用'),
)

BILIBILI_AUDIO_FORMATS = (
    ('m4a', '原声 (.m4a)'),
    ('mp3', '转码 (.mp3)'),
)


class BilibiliDownloadTab(DownloadTab):
    """Dedicated download tab tailored for Bilibili videos, multi-P, collections, spaces & bangumi."""

    login_status_changed = pyqtSignal(str)

    def __init__(
        self,
        parent,
        platform,
        status_callback,
        settings_getter,
        authorization_check=None,
        download_success_callback=None,
        navigate_callback=None,
        switch_platform_callback=None,
        *,
        preview_mode: bool = False,
    ):
        self._bilibili_platform = platform
        self._preview_mode = preview_mode
        platforms = [platform] if platform is not None else []
        super().__init__(
            parent,
            platforms=platforms,
            status_callback=status_callback,
            settings_getter=settings_getter,
            authorization_check=authorization_check,
            download_success_callback=download_success_callback,
            navigate_callback=navigate_callback,
            show_platform_selector=False,
            object_name='bilibiliDownloadInterface',
            switch_platform_callback=switch_platform_callback,
        )
        self.refresh_login_badge()

    def _build_input_card(self, root):
        input_card = CardWidget(self)
        card_layout = QVBoxLayout(input_card)
        card_layout.setContentsMargins(*CARD_MARGINS)
        card_layout.setSpacing(CARD_SPACING)

        # Keep hidden compatibility platform combo expected by base helpers
        self.platform_combo = ComboBox(input_card)
        if self._bilibili_platform is not None:
            self.platform_combo.addItem(self._bilibili_platform.display_name)
        self.platform_combo.hide()

        self._build_top_controls(input_card, card_layout)
        self._build_filter_and_input(input_card, card_layout)

        self._sync_quality_enabled()
        self._sync_date_filter_enabled()
        root.addWidget(input_card)

    def _build_top_controls(self, input_card, card_layout):
        top_row = QWidget(input_card)
        top_layout = QHBoxLayout(top_row)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(8)

        top_layout.addWidget(BodyLabel('类型:', top_row))
        self.video_radio = RadioButton('视频', top_row)
        self.audio_radio = RadioButton('音频', top_row)
        self.video_radio.setChecked(True)
        self.media_group = QButtonGroup(self)
        self.media_group.addButton(self.video_radio)
        self.media_group.addButton(self.audio_radio)
        top_layout.addWidget(self.video_radio)
        top_layout.addWidget(self.audio_radio)

        top_layout.addSpacing(2)
        top_layout.addWidget(BodyLabel('画质:', top_row))
        self.quality_combo = ComboBox(top_row)
        self.quality_combo.addItems([label for _, label in BILIBILI_QUALITY_PREFERENCES])
        self.quality_combo.setCurrentIndex(0)
        self.quality_combo.setMinimumWidth(104)
        self.quality_combo.currentIndexChanged.connect(self._apply_quality_to_pending_items)
        top_layout.addWidget(self.quality_combo)

        top_layout.addSpacing(2)
        top_layout.addWidget(BodyLabel('音频格式:', top_row))
        self.audio_format_combo = ComboBox(top_row)
        self.audio_format_combo.addItems([label for _, label in BILIBILI_AUDIO_FORMATS])
        self.audio_format_combo.setCurrentIndex(0)
        self.audio_format_combo.setMinimumWidth(104)
        top_layout.addWidget(self.audio_format_combo)

        self.video_radio.toggled.connect(self._sync_quality_enabled)
        self.audio_radio.toggled.connect(self._sync_quality_enabled)

        top_layout.addStretch(1)
        self.login_badge_label = BodyLabel('未登录', top_row)
        self.quick_login_btn = PushButton(FIF.QRCODE, '扫码登录', top_row)
        self.quick_login_btn.clicked.connect(self._open_qr_login_dialog)
        top_layout.addWidget(self.login_badge_label)
        top_layout.addWidget(self.quick_login_btn)
        card_layout.addWidget(top_row)

    def _build_filter_and_input(self, input_card, card_layout):
        filter_row = QWidget(input_card)
        filter_layout = QHBoxLayout(filter_row)
        filter_layout.setContentsMargins(0, 0, 0, 0)
        filter_layout.setSpacing(6)

        self.date_filter_check = CheckBox('主页按发布日期筛选', filter_row)
        self.date_filter_check.setToolTip('仅对 UP 主主页链接生效，不影响单视频、多P、合集与番剧')
        today = QDate.currentDate()
        self.start_date_edit = DateEdit(filter_row)
        self.start_date_edit.setDisplayFormat('yyyy-MM-dd')
        self.start_date_edit.setDate(today.addDays(-30))
        self.start_date_edit.setFixedWidth(148)
        self.end_date_edit = DateEdit(filter_row)
        self.end_date_edit.setDisplayFormat('yyyy-MM-dd')
        self.end_date_edit.setDate(today)
        self.end_date_edit.setFixedWidth(148)
        self.date_filter_check.stateChanged.connect(self._sync_date_filter_enabled)

        self.expand_collection_check = CheckBox('解析视频所属合集', filter_row)
        self.expand_collection_check.setToolTip(
            '勾选后，粘贴属于合集、多P或番剧中的单集链接时，将自动解析所属完整合集并选集'
        )

        filter_layout.addWidget(self.date_filter_check)
        filter_layout.addWidget(BodyLabel('开始:', filter_row))
        filter_layout.addWidget(self.start_date_edit)
        filter_layout.addWidget(BodyLabel('结束:', filter_row))
        filter_layout.addWidget(self.end_date_edit)
        filter_layout.addSpacing(10)
        filter_layout.addWidget(self.expand_collection_check)
        filter_layout.addStretch(1)
        card_layout.addWidget(filter_row)

        url_row = QWidget(input_card)
        url_layout = QHBoxLayout(url_row)
        url_layout.setContentsMargins(0, 0, 0, 0)
        url_layout.setSpacing(CARD_SPACING)

        self.url_text = TextEdit(url_row)
        self.url_text.setAcceptRichText(False)
        self.url_text.setPlaceholderText(
            '粘贴 B 站视频链接(BV/av/b23.tv)、多P分集、合集、UP主主页或番剧链接，支持一次粘贴多条'
        )
        self.url_text.setFixedHeight(84)
        url_layout.addWidget(self.url_text, 1)

        self.parse_btn = PrimaryPushButton(FIF.SEARCH, '解析', url_row)
        self.parse_btn.clicked.connect(self._parse_url)
        url_layout.addWidget(self.parse_btn, 0, Qt.AlignTop)
        QShortcut(QKeySequence('Ctrl+Return'), self.url_text, self._parse_url)
        card_layout.addWidget(url_row)

    def _sync_quality_enabled(self, *_):
        is_video = self.video_radio.isChecked()
        self.quality_combo.setEnabled(is_video)
        if hasattr(self, 'audio_format_combo'):
            self.audio_format_combo.setEnabled(not is_video)

    def _selected_quality_preference(self):
        index = self.quality_combo.currentIndex()
        if 0 <= index < len(BILIBILI_QUALITY_PREFERENCES):
            return BILIBILI_QUALITY_PREFERENCES[index][0]
        return 'highest'

    def selected_audio_format(self) -> str:
        index = self.audio_format_combo.currentIndex()
        if 0 <= index < len(BILIBILI_AUDIO_FORMATS):
            return BILIBILI_AUDIO_FORMATS[index][0]
        return 'm4a'

    def refresh_login_badge(self):
        platform = self._bilibili_platform
        cookies = load_cookies(platform.name) if platform else None
        logged_in = bool(
            platform and cookies and any(cookies.get(k) for k in platform.session_cookie_names)
        )
        if logged_in:
            self.login_badge_label.setText('已登录')
            self.login_badge_label.setStyleSheet('color: #107C10; font-weight: 600;')
        else:
            self.login_badge_label.setText('未登录')
            self.login_badge_label.setStyleSheet('color: #C42B1C; font-weight: 600;')

    def _selected_audio_format(self):
        return self.selected_audio_format()

    def _login_navigation_target(self):
        return 'login:bilibili'

    def _open_qr_login_dialog(self):
        dialog = BilibiliQrLoginDialog(self.window(), preview_mode=self._preview_mode)
        try:
            accepted = bool(dialog.exec())
        finally:
            dialog.deleteLater()
        self.refresh_login_badge()
        if accepted:
            self.login_status_changed.emit('bilibili')
            self.status_message.emit('[OK] B站扫码登录成功，可以开始解析下载')

    @staticmethod
    def _extract_bilibili_inputs(raw: str) -> list:
        urls = extract_urls(raw)
        seen = set(urls)
        stripped = raw
        for u in urls:
            stripped = stripped.replace(u, ' ')
        for match in re.finditer(r'\b(BV[0-9A-Za-z]{10}|av\d+)\b', stripped, re.IGNORECASE):
            normalized = normalize_input_url(match.group(1))
            if normalized and normalized not in seen:
                seen.add(normalized)
                urls.append(normalized)
        return urls

    def _parse_url(self):
        raw = self.url_text.toPlainText().strip()
        if not raw:
            self._show_warning('提示', '请先粘贴 B 站视频、多P、合集、UP主主页或番剧链接')
            return
        if self._preview_mode:
            self._show_info('界面预览', 'B站界面已就绪，确认界面细节后将接入解析与下载功能')
            return
        urls = self._extract_bilibili_inputs(raw)
        if not urls:
            self._show_warning('提示', '未在输入内容中找到有效 B 站链接或 BV/av 号，请检查粘贴内容')
            return
        self._start_parse_urls(urls)
