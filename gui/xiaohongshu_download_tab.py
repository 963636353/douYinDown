"""Dedicated Xiaohongshu download page reusing DownloadTab queue & list infrastructure."""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QHBoxLayout, QShortcut, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CardWidget,
    CheckBox,
    ComboBox,
    FluentIcon as FIF,
    PrimaryPushButton,
    PushButton,
    RadioButton,
    TextEdit,
)

from core.cookie_manager import load_cookies
from core.url_extractor import extract_urls
from gui.compact_style import CARD_MARGINS, CARD_SPACING
from gui.download_tab import DownloadTab, STATUS_FAILED, STATUS_PENDING

XIAOHONGSHU_QUALITY_PREFERENCES = (
    ('highest', '最高可用'),
    ('1080', '1080P'),
    ('720', '720P'),
    ('lowest', '最低可用'),
)


class XiaohongshuDownloadTab(DownloadTab):
    """Dedicated download tab for Xiaohongshu notes, images, Live Photos & profiles."""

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
        self._xhs_platform = platform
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
            object_name='xiaohongshuDownloadInterface',
            switch_platform_callback=switch_platform_callback,
        )
        self.refresh_login_badge()

    def _build_input_card(self, root):
        input_card = CardWidget(self)
        card_layout = QVBoxLayout(input_card)
        card_layout.setContentsMargins(*CARD_MARGINS)
        card_layout.setSpacing(CARD_SPACING)

        self._init_compat_controls(input_card)
        self._build_top_controls(input_card, card_layout)
        self._build_url_row(input_card, card_layout)
        root.addWidget(input_card)

    def _init_compat_controls(self, parent):
        """Hidden compatibility controls expected by shared DownloadTab helpers."""
        self.platform_combo = ComboBox(parent)
        if self._xhs_platform is not None:
            self.platform_combo.addItem(self._xhs_platform.display_name)
        self.platform_combo.hide()

        self.video_radio = RadioButton('视频', parent)
        self.video_radio.setChecked(True)
        self.video_radio.hide()
        self.audio_radio = RadioButton('音频', parent)
        self.audio_radio.hide()

        self.date_filter_check = CheckBox('', parent)
        self.date_filter_check.setChecked(False)
        self.date_filter_check.hide()
        self.expand_collection_check = CheckBox('', parent)
        self.expand_collection_check.setChecked(False)
        self.expand_collection_check.hide()

    def _build_top_controls(self, input_card, card_layout):
        top_row = QWidget(input_card)
        top_layout = QHBoxLayout(top_row)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(10)

        top_layout.addWidget(BodyLabel('画质:', top_row))
        self.quality_combo = ComboBox(top_row)
        self.quality_combo.addItems([label for _, label in XIAOHONGSHU_QUALITY_PREFERENCES])
        self.quality_combo.setCurrentIndex(0)
        self.quality_combo.setMinimumWidth(100)
        self.quality_combo.currentIndexChanged.connect(self._apply_quality_to_pending_items)
        top_layout.addWidget(self.quality_combo)

        self.save_caption_check = CheckBox('同时保存笔记文案 (.txt)', top_row)
        self.save_caption_check.setChecked(True)
        self.save_caption_check.setToolTip(
            '勾选后，下载视频或图文笔记时，将在同目录保存包含标题、作者、标签与正文的 .txt 文案文件'
        )
        self.save_caption_check.stateChanged.connect(self._sync_xhs_options_to_pending_items)
        top_layout.addWidget(self.save_caption_check)

        self.convert_webp_check = CheckBox('WebP 等自动转 JPG', top_row)
        self.convert_webp_check.setChecked(True)
        self.convert_webp_check.setToolTip(
            '原图已是 JPG/PNG 时保持原样；遇到 WebP 等非通用格式时自动高质量转为 JPG'
        )
        self.convert_webp_check.stateChanged.connect(self._sync_xhs_options_to_pending_items)
        top_layout.addWidget(self.convert_webp_check)

        top_layout.addStretch(1)
        self.login_badge_label = BodyLabel('未登录', top_row)
        self.quick_login_btn = PushButton(FIF.FINGERPRINT, '扫码登录', top_row)
        self.quick_login_btn.clicked.connect(self._open_login_page)
        top_layout.addWidget(self.login_badge_label)
        top_layout.addWidget(self.quick_login_btn)
        card_layout.addWidget(top_row)

    def _build_url_row(self, input_card, card_layout):
        url_row = QWidget(input_card)
        url_layout = QHBoxLayout(url_row)
        url_layout.setContentsMargins(0, 0, 0, 0)
        url_layout.setSpacing(CARD_SPACING)

        self.url_text = TextEdit(url_row)
        self.url_text.setAcceptRichText(False)
        self.url_text.setPlaceholderText(
            '粘贴小红书分享文案、单篇笔记链接(xhslink.com / explore)或博主主页链接，支持一次粘贴多条'
        )
        self.url_text.setFixedHeight(84)
        url_layout.addWidget(self.url_text, 1)

        self.parse_btn = PrimaryPushButton(FIF.SEARCH, '解析', url_row)
        self.parse_btn.clicked.connect(self._parse_url)
        url_layout.addWidget(self.parse_btn, 0, Qt.AlignTop)
        QShortcut(QKeySequence('Ctrl+Return'), self.url_text, self._parse_url)
        card_layout.addWidget(url_row)

    def _selected_quality_preference(self):
        index = self.quality_combo.currentIndex()
        if 0 <= index < len(XIAOHONGSHU_QUALITY_PREFERENCES):
            return XIAOHONGSHU_QUALITY_PREFERENCES[index][0]
        return 'highest'

    def save_caption_enabled(self) -> bool:
        return bool(self.save_caption_check.isChecked())

    def convert_webp_enabled(self) -> bool:
        return bool(self.convert_webp_check.isChecked())

    def _save_caption_enabled(self):
        return self.save_caption_enabled()

    def _convert_webp_enabled(self):
        return self.convert_webp_enabled()

    def _sync_xhs_options_to_pending_items(self, *_):
        if not hasattr(self, 'download_list'):
            return
        save_cap = self.save_caption_enabled()
        conv_webp = self.convert_webp_enabled()
        for iid, data in self.download_list.item_data.items():
            if self.download_list.status(iid) in (STATUS_PENDING, STATUS_FAILED):
                data['save_caption'] = save_cap
                data['convert_webp'] = conv_webp

    def refresh_login_badge(self):
        platform = self._xhs_platform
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

    def _login_navigation_target(self):
        return 'login:xiaohongshu'

    def _open_login_page(self):
        self._navigate_to(self._login_navigation_target())

    def _parse_url(self):
        raw = self.url_text.toPlainText().strip()
        if not raw:
            self._show_warning('提示', '请先粘贴小红书笔记链接、分享文案或博主主页链接')
            return
        if self._preview_mode:
            self._show_info('界面预览', '小红书界面已就绪，确认界面细节后将接入解析与下载功能')
            return
        urls = extract_urls(raw)
        if not urls:
            self._show_warning('提示', '未在输入内容中找到有效小红书链接，请检查粘贴内容')
            return
        self._start_parse_urls(urls)
