import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time as datetime_time

from PyQt5.QtCore import QDate, Qt, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QShortcut,
    QSizePolicy,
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
    InfoBar,
    InfoBarPosition,
    MessageBox,
    PrimaryPushButton,
    PushButton,
    RadioButton,
    StrongBodyLabel,
    TextEdit,
)

from core.cookie_manager import load_cookies
from core.downloader import download_images, download_video
from core.error_diagnosis import (
    ACTION_GO_LOGIN,
    ACTION_GO_SETTINGS,
    ACTION_RETRY_DOWNLOAD,
    ACTION_RETRY_PARSE,
    diagnose_download_error,
    summarize_failures,
)
from core.parse_service import resolve_url_strict, run_batch_parse
from core.paths import runtime_path
from core.quality import (
    QUALITY_PREFERENCES,
    build_video_quality_options,
    safe_int,
    select_quality_option,
)
from core.url_extractor import extract_urls
from gui.collection_dialog import CollectionSelectDialog
from gui.compact_style import (
    CARD_MARGINS,
    CARD_SPACING,
    PAGE_MARGINS,
    PAGE_SPACING,
    apply_compact_style,
)
from gui.error_widgets import DownloadErrorDialog, ParseFailureDialog, ParseNoticeBanner
from gui.widgets import DownloadList, ProgressPanel

_DEFAULT_DL_DIR = runtime_path('downloads')

STATUS_PENDING = '等待中'
STATUS_DOWNLOADING = '下载中'
STATUS_DONE = '完成'
STATUS_FAILED = '失败'


class DownloadTab(QWidget):
    """Page for downloading videos from supported platforms."""

    status_message = pyqtSignal(str)
    add_item_requested = pyqtSignal(object, object)
    collection_parsed = pyqtSignal(object, object)
    parse_done_requested = pyqtSignal()
    parse_finished = pyqtSignal(object)
    clear_url_requested = pyqtSignal()
    show_error_requested = pyqtSignal(str, str)
    show_warning_requested = pyqtSignal(str, str)
    show_info_requested = pyqtSignal(str, str)
    download_started = pyqtSignal(str)
    download_progress = pyqtSignal(str, object, object, str)
    download_done = pyqtSignal(str, str, str)
    download_failed = pyqtSignal(str, str, str)
    open_folder_requested = pyqtSignal(str)

    def __init__(
        self,
        parent,
        platforms,
        status_callback,
        settings_getter,
        authorization_check=None,
        download_success_callback=None,
        navigate_callback=None,
    ):
        super().__init__(parent)
        self.setObjectName('downloadInterface')
        self.platforms = {p.name: p for p in platforms}
        self.platform_list = list(self.platforms.values())
        self.status_callback = status_callback
        self.settings_getter = settings_getter
        self.authorization_check = authorization_check
        self.download_success_callback = download_success_callback
        self.navigate_callback = navigate_callback
        self._authorizing = False
        self._max_workers = self._settings_max_concurrent()
        self._executor = ThreadPoolExecutor(max_workers=self._max_workers)
        self._done_count = 0
        self._total_count = 0
        self._success_count = 0
        self._failed_count = 0
        self._summary_shown = False
        self._dl_progress = {}
        self._download_success_dirs = []
        self._download_success_paths = []
        self._download_batch_label = '全部下载'
        self._batch_failed_diagnoses = []
        self._pending_collections = []
        self._selecting_collections = False
        self._last_parse_result = None

        self.status_message.connect(status_callback)
        self.add_item_requested.connect(self._add_item)
        self.collection_parsed.connect(self._enqueue_collection)
        self.parse_done_requested.connect(self._all_parse_done)
        self.parse_finished.connect(self._on_parse_finished)
        self.clear_url_requested.connect(self.url_text_clear)
        self.show_error_requested.connect(self._show_error)
        self.show_warning_requested.connect(self._show_warning)
        self.show_info_requested.connect(self._show_info)
        self.download_started.connect(self._on_dl_started)
        self.download_progress.connect(self._on_dl_progress)
        self.download_done.connect(self._on_dl_done)
        self.download_failed.connect(self._on_dl_failed)
        self.open_folder_requested.connect(self._open_folder)

        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(*PAGE_MARGINS)
        root.setSpacing(PAGE_SPACING)

        input_card = CardWidget(self)
        input_layout = QGridLayout(input_card)
        input_layout.setContentsMargins(*CARD_MARGINS)
        input_layout.setHorizontalSpacing(CARD_SPACING)
        input_layout.setVerticalSpacing(CARD_SPACING)

        input_layout.addWidget(BodyLabel('平台:', input_card), 0, 0, Qt.AlignRight)
        self.platform_combo = ComboBox(input_card)
        self.platform_combo.setMinimumWidth(96)
        names = [p.display_name for p in self.platform_list]
        self.platform_combo.addItems(names)
        if names:
            self.platform_combo.setCurrentText(names[0])
        input_layout.addWidget(self.platform_combo, 0, 1)

        input_layout.addWidget(BodyLabel('类型:', input_card), 0, 2, Qt.AlignRight)
        media_box = QWidget(input_card)
        media_layout = QHBoxLayout(media_box)
        media_layout.setContentsMargins(0, 0, 0, 0)
        media_layout.setSpacing(8)
        self.video_radio = RadioButton('视频', media_box)
        self.audio_radio = RadioButton('音频', media_box)
        self.video_radio.setChecked(True)
        self.media_group = QButtonGroup(self)
        self.media_group.addButton(self.video_radio)
        self.media_group.addButton(self.audio_radio)
        media_layout.addWidget(self.video_radio)
        media_layout.addWidget(self.audio_radio)
        input_layout.addWidget(media_box, 0, 3)

        input_layout.addWidget(BodyLabel('\u753b\u8d28:', input_card), 0, 4, Qt.AlignRight)
        self.quality_combo = ComboBox(input_card)
        self.quality_combo.addItems([label for _, label in QUALITY_PREFERENCES])
        default_quality_index = next(
            (
                index for index, (key, _label) in enumerate(QUALITY_PREFERENCES)
                if key == 'default'
            ),
            0,
        )
        self.quality_combo.setCurrentIndex(default_quality_index)
        self.quality_combo.setMinimumWidth(104)
        self.quality_combo.setMaximumWidth(136)
        self.quality_combo.currentIndexChanged.connect(self._apply_quality_to_pending_items)
        self.video_radio.toggled.connect(self._sync_quality_enabled)
        self.audio_radio.toggled.connect(self._sync_quality_enabled)
        input_layout.addWidget(self.quality_combo, 0, 5, Qt.AlignLeft)

        filter_box = QWidget(input_card)
        filter_layout = QHBoxLayout(filter_box)
        filter_layout.setContentsMargins(0, 0, 0, 0)
        filter_layout.setSpacing(6)
        self.date_filter_check = CheckBox('主页按发布日期筛选', filter_box)
        self.date_filter_check.setToolTip('仅对作者主页链接生效，不影响合集与单视频解析')
        today = QDate.currentDate()
        self.start_date_edit = DateEdit(filter_box)
        self.start_date_edit.setDisplayFormat('yyyy-MM-dd')
        self.start_date_edit.setDate(today.addDays(-30))
        self.start_date_edit.setFixedWidth(148)
        self.end_date_edit = DateEdit(filter_box)
        self.end_date_edit.setDisplayFormat('yyyy-MM-dd')
        self.end_date_edit.setDate(today)
        self.end_date_edit.setFixedWidth(148)
        self.date_filter_check.stateChanged.connect(self._sync_date_filter_enabled)
        filter_layout.addWidget(self.date_filter_check)
        filter_layout.addWidget(BodyLabel('开始:', filter_box))
        filter_layout.addWidget(self.start_date_edit)
        filter_layout.addWidget(BodyLabel('结束:', filter_box))
        filter_layout.addWidget(self.end_date_edit)
        filter_layout.addSpacing(10)
        self.expand_collection_check = CheckBox('解析视频所属合集', filter_box)
        self.expand_collection_check.setToolTip(
            '勾选后，粘贴电脑浏览器合集页的视频链接时，将自动解析该视频所属的整个合集并选集'
        )
        filter_layout.addWidget(self.expand_collection_check)
        filter_layout.addStretch(1)
        input_layout.addWidget(filter_box, 1, 0, 1, 7)

        self.url_text = TextEdit(input_card)
        # 分享内容可能携带网页配色；链接输入只接收纯文本。
        self.url_text.setAcceptRichText(False)
        self.url_text.setPlaceholderText(
            '可直接粘贴分享文案、视频/图文链接、合集链接或作者主页链接，支持一次粘贴多条'
        )
        self.url_text.setFixedHeight(84)
        input_layout.addWidget(self.url_text, 2, 0, 1, 6)

        self.parse_btn = PrimaryPushButton(FIF.SEARCH, '解析', input_card)
        self.parse_btn.clicked.connect(self._parse_url)
        input_layout.addWidget(self.parse_btn, 2, 6, Qt.AlignTop)
        QShortcut(QKeySequence('Ctrl+Return'), self.url_text, self._parse_url)

        input_layout.setColumnStretch(5, 1)
        self._sync_quality_enabled()
        self._sync_date_filter_enabled()
        root.addWidget(input_card)

        self.parse_notice_banner = ParseNoticeBanner(self)
        self.parse_notice_banner.action_triggered.connect(self._handle_notice_action)
        self.parse_notice_banner.details_requested.connect(self._open_parse_failure_dialog)
        root.addWidget(self.parse_notice_banner)

        list_card = CardWidget(self)
        list_layout = QVBoxLayout(list_card)
        list_layout.setContentsMargins(*CARD_MARGINS)
        list_layout.setSpacing(CARD_SPACING)
        list_layout.addWidget(StrongBodyLabel('下载列表', list_card))

        self.download_list = DownloadList(list_card)
        self.download_list.setMinimumHeight(150)
        self.download_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.download_list.inspect_error_requested.connect(self._inspect_download_error)
        self.download_list.retry_item_requested.connect(self._retry_single_download)
        list_layout.addWidget(self.download_list, 1)

        btn_row = QWidget(list_card)
        btn_layout = QHBoxLayout(btn_row)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(8)
        self.dl_all_btn = PrimaryPushButton(FIF.CLOUD_DOWNLOAD, '全部下载', btn_row)
        self.dl_all_btn.clicked.connect(self._start_all_downloads)
        self.clear_btn = PushButton(FIF.DELETE, '清除已完成', btn_row)
        self.clear_btn.clicked.connect(self._clear_completed)
        self.clear_list_btn = PushButton(FIF.DELETE, '清除列表', btn_row)
        self.clear_list_btn.clicked.connect(self._clear_download_list)
        self.retry_failed_btn = PushButton(FIF.SYNC, '失败重试', btn_row)
        self.retry_failed_btn.clicked.connect(self._retry_failed_downloads)
        btn_layout.addWidget(self.dl_all_btn)
        btn_layout.addWidget(self.clear_btn)
        btn_layout.addWidget(self.clear_list_btn)
        btn_layout.addWidget(self.retry_failed_btn)
        btn_layout.addStretch(1)
        self.download_status_label = BodyLabel('就绪', btn_row)
        self.download_status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.download_status_label.setMinimumWidth(140)
        self.download_status_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        btn_layout.addWidget(self.download_status_label)
        list_layout.addWidget(btn_row)

        root.addWidget(list_card, 1)

        self.progress_panel = ProgressPanel(self, status_label=self.download_status_label)
        root.addWidget(self.progress_panel)
        apply_compact_style(self)

    def _get_current_platform(self):
        name = self.platform_combo.currentText()
        for platform in self.platform_list:
            if platform.display_name == name:
                return platform
        return self.platform_list[0] if self.platform_list else None

    def _selected_media_type(self):
        return 'audio' if self.audio_radio.isChecked() else 'video'

    def _selected_quality_preference(self):
        index = self.quality_combo.currentIndex()
        if 0 <= index < len(QUALITY_PREFERENCES):
            return QUALITY_PREFERENCES[index][0]
        return 'highest'

    def _sync_quality_enabled(self, *_):
        self.quality_combo.setEnabled(self.video_radio.isChecked())

    def _sync_date_filter_enabled(self, *_):
        enabled = self.date_filter_check.isChecked()
        self.start_date_edit.setEnabled(enabled)
        self.end_date_edit.setEnabled(enabled)

    def _profile_date_range(self):
        if not self.date_filter_check.isChecked():
            return None, None, ''

        start_date = self.start_date_edit.date().toPyDate()
        end_date = self.end_date_edit.date().toPyDate()
        if start_date > end_date:
            raise ValueError('开始日期不能晚于结束日期')

        start_time = int(datetime.combine(start_date, datetime_time.min).timestamp())
        end_time = int(datetime.combine(end_date, datetime_time.max).timestamp())
        label = f'{start_date:%Y-%m-%d} 至 {end_date:%Y-%m-%d}'
        return start_time, end_time, label

    def _video_quality_options(self, info):
        return build_video_quality_options(info)

    def _select_quality_option(self, quality_options):
        return select_quality_option(quality_options, self._selected_quality_preference())

    def _apply_quality_to_pending_items(self, *_):
        if not hasattr(self, 'download_list'):
            return

        for iid, data in self.download_list.item_data.items():
            if self.download_list.status(iid) not in (STATUS_PENDING, STATUS_FAILED):
                continue
            if data.get('media_type') == 'image':
                continue

            option = self._select_quality_option(data.get('quality_options'))
            url = option.get('url')
            if url:
                data['video_url'] = url
                data['quality_label'] = option.get('label', '')

    @staticmethod
    def _safe_int(value):
        return safe_int(value)

    @staticmethod
    def _resolve_url_strict(platform, url):
        return resolve_url_strict(platform, url)

    def _parse_url(self):
        raw = self.url_text.toPlainText().strip()
        if not raw:
            self._show_warning('提示', '请先粘贴视频、合集或主页链接')
            return
        urls = extract_urls(raw)
        if not urls:
            self._show_warning('提示', '未在输入内容中找到有效链接，请检查粘贴内容')
            return
        self._start_parse_urls(urls)

    def _start_parse_urls(self, urls):
        platform = self._get_current_platform()
        if not platform:
            self._show_error('错误', '没有可用的平台')
            return

        try:
            start_time, end_time, date_range_label = self._profile_date_range()
        except ValueError as exc:
            self._show_warning('日期范围', str(exc))
            return
        expand_video_collection = self.expand_collection_check.isChecked()

        self._last_parse_result = None
        self.parse_notice_banner.hide()
        self.parse_btn.setEnabled(False)
        self.parse_btn.setText('解析中...')
        self.url_text.setEnabled(False)
        self.status_message.emit(f'[*] 已提取 {len(urls)} 个去重链接，正在解析...')

        def _do_batch_parse():
            batch_result = run_batch_parse(
                platform,
                urls,
                cookies_loader=load_cookies,
                on_status=self.status_message.emit,
                on_item=self.add_item_requested.emit,
                on_collection=self.collection_parsed.emit,
                start_time=start_time,
                end_time=end_time,
                date_range_label=date_range_label,
                expand_video_collection=expand_video_collection,
            )
            self.parse_finished.emit(batch_result)
            self.parse_done_requested.emit()
            if not batch_result.failures and not batch_result.auth_blocked:
                self.clear_url_requested.emit()

        threading.Thread(target=_do_batch_parse, daemon=True).start()

    def _add_item(self, info, platform):
        dl_dir = self._download_dir_from_settings()
        media_type = self._selected_media_type()
        images = list(getattr(info, 'images', None) or [])
        subdir = (info.extra.get('subdir') or '').strip()
        target_dir = os.path.join(dl_dir, subdir) if subdir else dl_dir

        if media_type == 'audio' and info.audio_url:
            url = info.audio_url
            ext = '.mp3'
            quality_options = [{'label': '\u97f3\u9891', 'url': url}]
            filename = info.extra.get('filename', f'{info.video_id}{ext}')
            base = os.path.splitext(filename)[0]
            filepath = os.path.join(target_dir, base + ext)
            display_filename = f'[{subdir}] {base + ext}' if subdir else filename
            item_media_type = 'audio'
            preserve_filename = bool(info.extra.get('preserve_filename'))
            item_images = []
        elif images:
            folder_name = info.extra.get('image_folder') or os.path.splitext(
                info.extra.get('filename', info.video_id)
            )[0]
            filepath = os.path.join(target_dir, folder_name)
            live_count = sum(1 for item in images if getattr(item, 'live_video_url', None))
            tag = f'实况图 {len(images)}张/{live_count}动图' if live_count else f'图文 {len(images)}张'
            display_filename = f'[{subdir}] [{tag}] {folder_name}' if subdir else f'[{tag}] {folder_name}'
            url = images[0].url
            quality_options = [{'label': tag, 'url': url}]
            item_media_type = 'image'
            preserve_filename = True
            item_images = images
        else:
            quality_options = self._video_quality_options(info)
            selected_quality = self._select_quality_option(quality_options)
            url = selected_quality['url']
            ext = '.mp4'
            filename = info.extra.get('filename', f'{info.video_id}{ext}')
            base = os.path.splitext(filename)[0]
            filepath = os.path.join(target_dir, base + ext)
            display_filename = f'[{subdir}] {base + ext}' if subdir else filename
            item_media_type = info.extra.get('media_type', 'video')
            preserve_filename = bool(info.extra.get('preserve_filename'))
            item_images = []

        iid = str(uuid.uuid4())
        self.download_list.add_item(
            iid=iid,
            filename=display_filename,
            platform_name=platform.name,
            video_id=info.video_id,
            video_url=url,
            title=info.title,
            filepath=filepath,
            quality_options=quality_options,
        )
        self.download_list.item_data[iid]['media_type'] = item_media_type
        self.download_list.item_data[iid]['subdir'] = subdir
        self.download_list.item_data[iid]['preserve_filename'] = preserve_filename
        if item_images:
            self.download_list.item_data[iid]['images'] = item_images

    def _enqueue_collection(self, collection, platform):
        self._pending_collections.append((collection, platform))

    def _drain_pending_collections(self):
        if self._selecting_collections:
            return
        self._selecting_collections = True
        try:
            while self._pending_collections:
                collection, platform = self._pending_collections.pop(0)
                dialog = CollectionSelectDialog(collection, self.window())
                try:
                    accepted = bool(dialog.exec())
                    chosen = dialog.selected_videos() if accepted else []
                finally:
                    dialog.deleteLater()
                if chosen:
                    for info in chosen:
                        self._add_item(info, platform)
                    self.status_message.emit(
                        f'[OK] 合集「{collection.title}」已加入 {len(chosen)}/{len(collection.videos)} 集到下载列表'
                    )
                else:
                    self.status_message.emit(f'[*] 已取消添加合集「{collection.title}」')
        finally:
            self._selecting_collections = False

    def _download_dir_from_settings(self, settings=None):
        settings = settings if settings is not None else self.settings_getter()
        return settings.get('download_dir', '') or _DEFAULT_DL_DIR

    def apply_settings(self, config):
        dl_dir = self._download_dir_from_settings(config)
        for iid, data in self.download_list.item_data.items():
            if self.download_list.status(iid) not in (STATUS_PENDING, STATUS_FAILED):
                continue
            filename = os.path.basename(data.get('filepath') or '')
            if filename:
                subdir = (data.get('subdir') or '').strip()
                target_dir = os.path.join(dl_dir, subdir) if subdir else dl_dir
                data['filepath'] = os.path.join(target_dir, filename)

    def _all_parse_done(self):
        self.parse_btn.setEnabled(True)
        self.parse_btn.setText('解析')
        self.url_text.setEnabled(True)
        if self._pending_collections:
            self._drain_pending_collections()

    def _on_parse_finished(self, result):
        self._last_parse_result = result
        if result and result.failures:
            self.parse_notice_banner.show_batch_result(result)
        else:
            self.parse_notice_banner.hide()

    def _navigate_to(self, target):
        if self.navigate_callback is not None:
            self.navigate_callback(target)

    def _handle_notice_action(self, action_type):
        if action_type == ACTION_GO_LOGIN:
            self._navigate_to('login')
        elif action_type == ACTION_GO_SETTINGS:
            self._navigate_to('settings')
        elif action_type == ACTION_RETRY_PARSE:
            self._retry_failed_parse_urls()

    def _retry_failed_parse_urls(self):
        if not self._last_parse_result:
            return
        if self._last_parse_result.auth_blocked:
            self._parse_url()
            return
        failed_urls = self._last_parse_result.failed_urls
        if failed_urls:
            self._start_parse_urls(failed_urls)

    def _keep_failed_urls_in_input(self):
        if not self._last_parse_result:
            return
        failed_urls = self._last_parse_result.failed_urls
        if failed_urls:
            self.url_text.setPlainText('\n'.join(failed_urls))
            self._show_info('已更新输入框', f'已仅保留 {len(failed_urls)} 条失败链接，可修改后重新解析')

    def _open_parse_failure_dialog(self):
        if not self._last_parse_result or not self._last_parse_result.failures:
            return
        dialog = ParseFailureDialog(self._last_parse_result, self.window())
        try:
            dialog.exec()
            action = dialog.selected_action
        finally:
            dialog.deleteLater()
        if action == ACTION_GO_LOGIN:
            self._navigate_to('login')
        elif action == ACTION_GO_SETTINGS:
            self._navigate_to('settings')
        elif action == 'retry_failed':
            self._retry_failed_parse_urls()
        elif action == 'keep_failed':
            self._keep_failed_urls_in_input()

    def url_text_clear(self):
        self.url_text.clear()

    def _start_all_downloads(self):
        self._apply_quality_to_pending_items()
        pending = self.download_list.pending_ids((STATUS_PENDING, STATUS_FAILED))
        if not pending:
            self._show_info('提示', '没有等待下载的项目')
            return

        self._start_download_batch(pending, '全部下载', renumber=True)

    def _retry_failed_downloads(self):
        failed = self.download_list.pending_ids((STATUS_FAILED,))
        if not failed:
            self._show_info('提示', '全部下载成功，没有下载失败的')
            return

        self._start_download_batch(failed, '失败重试', renumber=False)

    def _start_download_batch(self, iids, batch_label, renumber=True):
        if self._authorizing or not iids:
            return
        if self.authorization_check is not None:
            self._authorizing = True
            self._set_download_buttons_enabled(False)
            try:
                authorized = self.authorization_check('视频、音频及图文下载')
            finally:
                self._authorizing = False
                self._set_download_buttons_enabled(True)
            if not authorized:
                return
        self._sync_executor_workers()
        self._total_count = len(iids)
        self._done_count = 0
        self._success_count = 0
        self._failed_count = 0
        self._summary_shown = False
        self._dl_progress = {iid: {'down': 0, 'total': 0} for iid in iids}
        self._download_success_dirs = []
        self._download_success_paths = []
        self._download_batch_label = batch_label
        self._batch_failed_diagnoses = []
        self._set_download_buttons_enabled(False)

        if renumber:
            import re as _re

            pad_width = len(str(len(iids)))
            for index, iid in enumerate(iids, start=1):
                data = self.download_list.item_data[iid]
                if data.get('preserve_filename'):
                    continue
                prefix = f'{index:0{pad_width}d}_'
                current_name = os.path.basename(data['filepath'])
                if not _re.match(r'^\d+_', current_name):
                    dir_name = os.path.dirname(data['filepath'])
                    data['filepath'] = os.path.join(dir_name, prefix + current_name)

        first = self.download_list.item_data[iids[0]]
        platform = self.platforms.get(first['platform'])
        headers = None
        if platform:
            cookies = load_cookies(platform.name)
            headers = platform.build_download_headers(cookies or {})

        for iid in iids:
            data = self.download_list.item_data[iid]
            self._executor.submit(self._download_one, iid, data, headers)
        self.status_message.emit(
            f'[*] {batch_label}已加入下载队列 {len(iids)} 个，最多同时下载 {self._max_workers} 个'
        )

    def _set_download_buttons_enabled(self, enabled):
        self.dl_all_btn.setEnabled(enabled)
        self.clear_list_btn.setEnabled(enabled)
        self.retry_failed_btn.setEnabled(enabled)

    def _settings_max_concurrent(self):
        try:
            value = int(self.settings_getter().get('max_concurrent', 2))
        except (TypeError, ValueError):
            value = 2
        return max(1, min(value, 10))

    def _sync_executor_workers(self):
        max_workers = self._settings_max_concurrent()
        if max_workers == self._max_workers:
            return

        old_executor = self._executor
        self._max_workers = max_workers
        self._executor = ThreadPoolExecutor(max_workers=self._max_workers)
        old_executor.shutdown(wait=False, cancel_futures=False)

    def _download_one(self, iid, data, headers):
        title_trunc = data['title'][:30]
        self.download_started.emit(iid)

        last_emit_time = 0.0
        last_percent = -1

        def progress_cb(downloaded, total):
            nonlocal last_emit_time, last_percent
            downloaded = int(downloaded)
            total = int(total or 0)
            now = time.monotonic()
            percent = int(downloaded * 100 / total) if total else None

            is_done = bool(total and downloaded >= total)
            percent_changed = percent is not None and percent != last_percent
            interval_elapsed = now - last_emit_time >= 0.5
            unknown_total_interval = percent is None and interval_elapsed

            if not (is_done or (percent_changed and interval_elapsed) or unknown_total_interval):
                return

            last_emit_time = now
            if percent is not None:
                last_percent = percent
            self.download_progress.emit(iid, downloaded, total, title_trunc)

        try:
            platform = self.platforms.get(data['platform'])
            if not headers and platform:
                cookies = load_cookies(platform.name)
                headers = platform.build_download_headers(cookies or {})

            if data.get('media_type') == 'image' and data.get('images'):
                download_images(data['images'], data['filepath'], headers or {}, progress_cb)
            else:
                download_video(data['video_url'], data['filepath'], headers or {}, progress_cb)
            media_type = data.get('media_type')
            is_video = media_type == 'video' or (media_type is None and str(data['filepath']).lower().endswith('.mp4'))
            if is_video and self.download_success_callback is not None:
                try:
                    self.download_success_callback()
                except Exception:
                    # 统计写入异常不能把已成功保存的视频改成下载失败。
                    import logging
                    logging.getLogger(__name__).warning('视频下载已完成，但本机统计记录暂未保存')
            self.download_done.emit(iid, title_trunc, data['filepath'])
        except Exception as exc:
            self.download_failed.emit(iid, title_trunc, str(exc))

    def _on_dl_started(self, iid):
        self.download_list.update_status(iid, STATUS_DOWNLOADING)

    def _on_dl_progress(self, iid, downloaded, total, title_trunc):
        self._dl_progress[iid] = {'down': downloaded, 'total': total}
        item_pct = f'{int(downloaded * 100 / total)}%' if total else ''
        self.download_list.update_status(iid, STATUS_DOWNLOADING, item_pct)

    def _on_dl_done(self, iid, title_trunc, filepath):
        self.download_list.update_status(iid, STATUS_DONE, '100%')
        self._done_count += 1
        self._success_count += 1
        if filepath:
            self._download_success_paths.append(filepath)
        download_dir = filepath if os.path.isdir(filepath) else os.path.dirname(filepath)
        if download_dir and download_dir not in self._download_success_dirs:
            self._download_success_dirs.append(download_dir)
        self.status_message.emit(f'[OK] 下载完成: {title_trunc}')

        done = self._done_count
        pct = int(done * 100 / self._total_count) if self._total_count else 100
        if done >= self._total_count:
            if self._download_batch_label == '失败重试':
                status = f'失败重试完成 ({done} 个)'
            else:
                status = f'全部下载完成 ({done} 个)'
            self._finish_download_batch(status)
        else:
            self.progress_panel.set_progress(pct, f'完成 {done}/{self._total_count} 个')

    def _on_dl_failed(self, iid, title_trunc, error):
        diagnosis = diagnose_download_error(error, title=title_trunc)
        self.download_list.update_status(iid, STATUS_FAILED)
        self.download_list.set_item_error(iid, diagnosis)
        self._batch_failed_diagnoses.append(diagnosis)
        self._done_count += 1
        self._failed_count += 1
        self.status_message.emit(f'[!] 下载失败: {title_trunc}（{diagnosis.title}）')
        if error:
            self.status_message.emit(f'[!] 下载失败详情: {error}')

        done = self._done_count
        pct = int(done * 100 / self._total_count) if self._total_count else 100
        if done >= self._total_count:
            if self._download_batch_label == '失败重试':
                status = f'失败重试完成 ({done} 个)'
            else:
                status = f'下载完成 ({done} 个)'
            self._finish_download_batch(status)
        else:
            self.progress_panel.set_progress(pct, f'完成 {done}/{self._total_count} 个')

    def _inspect_download_error(self, iid):
        data = self.download_list.item_data.get(iid) or {}
        diagnosis = data.get('error_diagnosis')
        if diagnosis is None:
            diagnosis = diagnose_download_error('', title=data.get('title', ''))
        filename = os.path.basename(data.get('filepath') or '') or data.get('title') or '未知任务'
        dialog = DownloadErrorDialog(filename, diagnosis, self.window())
        try:
            dialog.exec()
            action = dialog.selected_action
        finally:
            dialog.deleteLater()
        if action == ACTION_GO_LOGIN:
            self._navigate_to('login')
        elif action == ACTION_GO_SETTINGS:
            self._navigate_to('settings')
        elif action == ACTION_RETRY_DOWNLOAD:
            self._retry_single_download(iid)

    def _retry_single_download(self, iid):
        if iid not in self.download_list.item_data:
            return
        if not self.dl_all_btn.isEnabled():
            self._show_info('提示', '当前有下载任务正在进行，请等待本轮完成后重试')
            return
        self._start_download_batch([iid], '失败重试', renumber=False)

    def _resolve_download_open_target(self):
        if not self._download_success_dirs:
            return '', ''
        display_dir = (
            self._download_success_dirs[0]
            if len(self._download_success_dirs) == 1
            else self._download_dir_from_settings()
        )
        display_dir = os.path.normpath(display_dir) if display_dir else ''
        if len(self._download_success_paths) == 1:
            single_path = os.path.normpath(self._download_success_paths[0])
            if os.path.isfile(single_path):
                return display_dir, single_path
        return display_dir, display_dir

    def _finish_download_batch(self, status_text):
        self._set_download_buttons_enabled(True)
        self.progress_panel.set_progress(100, status_text)
        if self._summary_shown:
            return
        self._summary_shown = True
        display_dir, open_target = self._resolve_download_open_target()
        opened_from_dialog = self._show_download_summary(
            self._total_count,
            self._success_count,
            self._failed_count,
            display_dir=display_dir,
        )
        if open_target and (
            opened_from_dialog or self.settings_getter().get('open_folder_after')
        ):
            self.open_folder_requested.emit(open_target)

    def _show_download_summary(self, total, success, failed, display_dir=''):
        if success == 0 and failed > 0:
            title = '下载失败'
        elif success > 0 and failed > 0:
            title = '下载完成（部分失败）'
        else:
            title = '下载完成'

        lines = [f'此次下载任务 {total} 个', f'成功 {success} 个', f'失败 {failed} 个']
        if success > 0 and display_dir:
            lines.append(f'保存位置：{display_dir}')
        if failed > 0 and self._batch_failed_diagnoses:
            _headline, detail, _act, _lbl = summarize_failures(self._batch_failed_diagnoses)
            lines.append('')
            lines.append(detail)
            lines.append('提示：双击或右键列表中的“失败”项可查看单条详细原因。')

        dialog = MessageBox(title, '\n'.join(lines), self.window())
        can_open = bool(success > 0 and display_dir)
        try:
            if can_open:
                dialog.yesButton.setText('打开所在文件夹')
                dialog.cancelButton.setText('确定')
            else:
                dialog.hideCancelButton()
                dialog.yesButton.setText('确定')
            apply_compact_style(dialog)
            accepted = bool(dialog.exec())
        finally:
            dialog.deleteLater()
        return bool(can_open and accepted)

    def _clear_completed(self):
        self.download_list.remove_completed(STATUS_DONE)

    def _clear_download_list(self):
        self.download_list.clear_all()
        self._dl_progress = {}
        self.progress_panel.set_progress(0, '就绪')

    def _open_folder(self, path):
        import subprocess

        if not path:
            return
        norm_path = os.path.normpath(path)
        if os.path.isfile(norm_path):
            subprocess.Popen(['explorer', '/select,', norm_path])
        elif os.path.exists(norm_path):
            subprocess.Popen(['explorer', norm_path])
        else:
            parent = os.path.dirname(norm_path)
            if parent and os.path.exists(parent):
                subprocess.Popen(['explorer', parent])

    def _show_error(self, title, content):
        InfoBar.error(
            title=title,
            content=content,
            parent=self.window(),
            position=InfoBarPosition.TOP_RIGHT,
            duration=3000,
        )

    def _show_warning(self, title, content):
        InfoBar.warning(
            title=title,
            content=content,
            parent=self.window(),
            position=InfoBarPosition.TOP_RIGHT,
            duration=2500,
        )

    def _show_info(self, title, content):
        InfoBar.info(
            title=title,
            content=content,
            parent=self.window(),
            position=InfoBarPosition.TOP_RIGHT,
            duration=2200,
        )
