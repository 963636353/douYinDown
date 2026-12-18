"""Dedicated Bilibili download page reusing DownloadTab queue & list infrastructure."""

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QButtonGroup, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CardWidget,
    ComboBox,
    FluentIcon as FIF,
    RadioButton,
)

from gui.bilibili_qr_dialog import BilibiliQrLoginDialog
from gui.compact_style import CARD_MARGINS, CARD_SPACING
from gui.download_input_widgets import LoginStatusBadge
from gui.download_tab import DownloadTab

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

        self._build_top_controls(input_card, card_layout)
        self._attach_filter_row(
            input_card,
            card_layout,
            date_tooltip='仅对 UP 主主页链接生效，不影响单视频、多P、合集与番剧',
            collection_tooltip='勾选后，粘贴属于合集、多P或番剧中的单集链接时，将自动解析所属完整合集并选集',
        )
        self._attach_url_row(
            input_card,
            card_layout,
            '粘贴 B 站视频链接(BV/av/b23.tv)、多P分集、合集、UP主主页或番剧链接，支持一次粘贴多条',
        )

        self._sync_quality_enabled()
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
        self._login_badge = LoginStatusBadge(FIF.QRCODE, self._open_qr_login_dialog, top_row)
        self.login_badge_label = self._login_badge.badge_label
        self.quick_login_btn = self._login_badge.login_btn
        top_layout.addWidget(self._login_badge)
        card_layout.addWidget(top_row)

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
        self._login_badge.refresh(self._bilibili_platform)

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

    def _extract_bilibili_inputs(self, raw: str) -> list:
        return self._extract_input_urls(raw)

    def _parse_url(self):
        raw = self.url_text.toPlainText().strip()
        if not raw:
            self._show_warning('提示', '请先粘贴 B 站视频、多P、合集、UP主主页或番剧链接')
            return
        if self._preview_mode:
            self._show_info('界面预览', 'B站界面已就绪，确认界面细节后将接入解析与下载功能')
            return
        urls = self._extract_input_urls(raw)
        if not urls:
            self._show_warning('提示', '未在输入内容中找到有效 B 站链接或 BV/av 号，请检查粘贴内容')
            return
        self._start_parse_urls(urls)
