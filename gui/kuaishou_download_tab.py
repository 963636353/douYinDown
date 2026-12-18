"""Dedicated Kuaishou download page reusing DownloadTab queue & list infrastructure."""

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CardWidget,
    ComboBox,
    FluentIcon as FIF,
)

from gui.compact_style import CARD_MARGINS, CARD_SPACING
from gui.download_input_widgets import LoginStatusBadge, build_hidden_media_radios
from gui.download_tab import DownloadTab

KUAISHOU_QUALITY_PREFERENCES = (
    ('highest', '最高可用'),
    ('1080', '1080P'),
    ('720', '720P'),
    ('lowest', '最低可用'),
)


class KuaishouDownloadTab(DownloadTab):
    """Minimalist download tab for Kuaishou videos, original images, collections & profiles."""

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
        self._kuaishou_platform = platform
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
            object_name='kuaishouDownloadInterface',
            switch_platform_callback=switch_platform_callback,
        )
        self.refresh_login_badge()


    def _build_input_card(self, root):
        input_card = CardWidget(self)
        card_layout = QVBoxLayout(input_card)
        card_layout.setContentsMargins(*CARD_MARGINS)
        card_layout.setSpacing(CARD_SPACING)

        self.video_radio, self.audio_radio = build_hidden_media_radios(input_card)
        self._build_top_controls(input_card, card_layout)
        self._attach_filter_row(
            input_card,
            card_layout,
            date_tooltip='仅对博主主页链接生效，不影响单条作品与合集',
            collection_tooltip='勾选后，粘贴属于某个合集的单条快手作品时，将自动解析整个合集供选集下载',
        )
        self._attach_url_row(
            input_card,
            card_layout,
            '粘贴快手分享文案、单条视频/图文链接(v.kuaishou.com / short-video)、合集或博主主页链接，支持一次粘贴多条',
        )
        root.addWidget(input_card)

    def _build_top_controls(self, input_card, card_layout):
        top_row = QWidget(input_card)
        top_layout = QHBoxLayout(top_row)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(10)

        top_layout.addWidget(BodyLabel('画质:', top_row))
        self.quality_combo = ComboBox(top_row)
        self.quality_combo.addItems([label for _, label in KUAISHOU_QUALITY_PREFERENCES])
        self.quality_combo.setCurrentIndex(0)
        self.quality_combo.setMinimumWidth(104)
        self.quality_combo.currentIndexChanged.connect(self._apply_quality_to_pending_items)
        top_layout.addWidget(self.quality_combo)

        top_layout.addStretch(1)
        self._login_badge = LoginStatusBadge(FIF.FINGERPRINT, self._open_login_page, top_row)
        self.login_badge_label = self._login_badge.badge_label
        self.quick_login_btn = self._login_badge.login_btn
        top_layout.addWidget(self._login_badge)
        card_layout.addWidget(top_row)

    def _selected_quality_preference(self):
        index = self.quality_combo.currentIndex()
        if 0 <= index < len(KUAISHOU_QUALITY_PREFERENCES):
            return KUAISHOU_QUALITY_PREFERENCES[index][0]
        return 'highest'

    def _save_caption_enabled(self):
        return False

    def _convert_webp_enabled(self):
        return False

    def refresh_login_badge(self):
        self._login_badge.refresh(self._kuaishou_platform)

    def _login_navigation_target(self):
        return 'login:kuaishou'

    def _open_login_page(self):
        self._navigate_to(self._login_navigation_target())

    def _parse_url(self):
        raw = self.url_text.toPlainText().strip()
        if not raw:
            self._show_warning('提示', '请先粘贴快手作品链接、分享文案、合集或博主主页链接')
            return
        if self._preview_mode:
            self._show_info('界面预览', '快手界面已就绪，确认界面细节后将接入解析与下载功能')
            return
        urls = self._extract_input_urls(raw)
        if not urls:
            self._show_warning('提示', '未在输入内容中找到有效快手链接，请检查粘贴内容')
            return
        self._start_parse_urls(urls)
