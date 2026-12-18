import os
import uuid

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CardWidget,
    ComboBox,
    FluentIcon as FIF,
    MessageBox,  # noqa: F401 - re-exported for test patch targets
    PrimaryPushButton,
    PushButton,
    RadioButton,
    StrongBodyLabel,
)

from core.cookie_manager import load_cookies
from core.download_runner import open_path_in_explorer
from core.downloader import download_video
from core.error_diagnosis import (
    ACTION_GO_LOGIN,
    ACTION_GO_SETTINGS,
    ACTION_RETRY_DOWNLOAD,
    diagnose_download_error,
)
from core.parse_service import resolve_url_strict
from core.paths import runtime_path
from core.quality import (
    QUALITY_PREFERENCES,
    build_video_quality_options,
    safe_int,
    select_quality_option,
)
from gui.compact_style import (
    CARD_MARGINS,
    CARD_SPACING,
    PAGE_MARGINS,
    PAGE_SPACING,
    apply_compact_style,
)
from gui.download_batch_controller import DownloadBatchController, run_single_download_task
from gui.download_feedback import (
    build_queue_item_spec,
    show_download_summary_dialog,
    show_toast,
)
from gui.download_input_widgets import DateFilterCollectionRow, UrlInputRow
from gui.download_parse_mixin import DownloadParseMixin
from gui.error_widgets import DownloadErrorDialog, ParseNoticeBanner
from gui.parse_progress_banner import ParseProgressBanner
from gui.widgets import DownloadList, ProgressPanel

_DEFAULT_DL_DIR = runtime_path('downloads')

STATUS_PENDING = '等待中'
STATUS_DOWNLOADING = '下载中'
STATUS_DONE = '完成'
STATUS_FAILED = '失败'


def _batch_attr(attr_name: str):
    return property(
        lambda self: getattr(self._batch, attr_name),
        lambda self, value: setattr(self._batch, attr_name, value),
    )


class DownloadTab(DownloadParseMixin, QWidget):
    """Page for downloading videos from supported platforms."""

    status_message = pyqtSignal(str)
    add_item_requested = pyqtSignal(object, object)
    collection_parsed = pyqtSignal(object, object)
    parse_done_requested = pyqtSignal()
    parse_finished = pyqtSignal(object)
    parse_progress_updated = pyqtSignal(str)
    clear_url_requested = pyqtSignal()
    show_error_requested = pyqtSignal(str, str)
    show_warning_requested = pyqtSignal(str, str)
    show_info_requested = pyqtSignal(str, str)
    download_started = pyqtSignal(str)
    download_progress = pyqtSignal(str, object, object, str)
    download_done = pyqtSignal(str, str, str)
    download_failed = pyqtSignal(str, str, str)
    open_folder_requested = pyqtSignal(str)

    # Compatibility proxies delegating batch state to DownloadBatchController.
    _max_workers = _batch_attr('max_workers')
    _executor = _batch_attr('executor')
    _done_count = _batch_attr('done_count')
    _total_count = _batch_attr('total_count')
    _success_count = _batch_attr('success_count')
    _failed_count = _batch_attr('failed_count')
    _summary_shown = _batch_attr('summary_shown')
    _dl_progress = _batch_attr('dl_progress')
    _download_success_dirs = _batch_attr('success_dirs')
    _download_success_paths = _batch_attr('success_paths')
    _download_batch_label = _batch_attr('batch_label')
    _batch_failed_diagnoses = _batch_attr('failed_diagnoses')

    def __init__(
        self,
        parent,
        platforms,
        status_callback,
        settings_getter,
        authorization_check=None,
        download_success_callback=None,
        navigate_callback=None,
        show_platform_selector=True,
        object_name='downloadInterface',
        switch_platform_callback=None,
    ):
        super().__init__(parent)
        self.setObjectName(object_name)
        self._show_platform_selector = show_platform_selector
        self.switch_platform_callback = switch_platform_callback
        self.platforms = {p.name: p for p in platforms}
        self.platform_list = list(self.platforms.values())
        self.status_callback = status_callback
        self.settings_getter = settings_getter
        self.authorization_check = authorization_check
        self.download_success_callback = download_success_callback
        self.navigate_callback = navigate_callback
        self._authorizing = False
        self._batch = DownloadBatchController(self.settings_getter())
        self._pending_collections = []
        self._selecting_collections = False
        self._last_parse_result = None
        self._parse_cancel_event = None

        self.status_message.connect(status_callback)
        self.add_item_requested.connect(self._add_item)
        self.collection_parsed.connect(self._enqueue_collection)
        self.parse_done_requested.connect(self._all_parse_done)
        self.parse_finished.connect(self._on_parse_finished)
        self.parse_progress_updated.connect(self._on_parse_progress_updated)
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

        self._build_input_card(root)

        self.parse_notice_banner = ParseNoticeBanner(self)
        self.parse_notice_banner.action_triggered.connect(self._handle_notice_action)
        self.parse_notice_banner.details_requested.connect(self._open_parse_failure_dialog)
        root.addWidget(self.parse_notice_banner)

        self.parse_progress_banner = ParseProgressBanner(self)
        self.parse_progress_banner.stop_requested.connect(self._cancel_parse)
        root.addWidget(self.parse_progress_banner)

        self._build_list_and_progress(root)

    def _build_input_card(self, root):
        input_card = CardWidget(self)
        card_layout = QVBoxLayout(input_card)
        card_layout.setContentsMargins(*CARD_MARGINS)
        card_layout.setSpacing(CARD_SPACING)

        top_row = QWidget(input_card)
        top_layout = QHBoxLayout(top_row)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(8)

        self.platform_label = BodyLabel('平台:', top_row)
        self.platform_combo = ComboBox(top_row)
        self.platform_combo.setMinimumWidth(96)
        names = [p.display_name for p in self.platform_list]
        self.platform_combo.addItems(names)
        if names:
            self.platform_combo.setCurrentText(names[0])
        if self._show_platform_selector:
            top_layout.addWidget(self.platform_label)
            top_layout.addWidget(self.platform_combo)
        else:
            self.platform_label.hide()
            self.platform_combo.hide()

        top_layout.addWidget(BodyLabel('类型:', top_row))
        self.video_radio = RadioButton('视频', top_row)
        self.audio_radio = RadioButton('音频', top_row)
        self.video_radio.setChecked(True)
        self.media_group = QButtonGroup(self)
        self.media_group.addButton(self.video_radio)
        self.media_group.addButton(self.audio_radio)
        top_layout.addWidget(self.video_radio)
        top_layout.addWidget(self.audio_radio)

        top_layout.addWidget(BodyLabel('画质:', top_row))
        self.quality_combo = ComboBox(top_row)
        self.quality_combo.addItems([label for _, label in QUALITY_PREFERENCES])
        default_idx = next((i for i, (k, _) in enumerate(QUALITY_PREFERENCES) if k == 'default'), 0)
        self.quality_combo.setCurrentIndex(default_idx)
        self.quality_combo.setMinimumWidth(104)
        self.quality_combo.setMaximumWidth(136)
        self.quality_combo.currentIndexChanged.connect(self._apply_quality_to_pending_items)
        self.video_radio.toggled.connect(self._sync_quality_enabled)
        self.audio_radio.toggled.connect(self._sync_quality_enabled)
        top_layout.addWidget(self.quality_combo)
        top_layout.addStretch(1)
        card_layout.addWidget(top_row)

        self._attach_filter_row(
            input_card,
            card_layout,
            date_tooltip='仅对作者主页链接生效，不影响合集与单视频解析',
            collection_tooltip='勾选后，粘贴电脑浏览器合集页的视频链接时，将自动解析该视频所属的整个合集并选集',
        )
        self._attach_url_row(
            input_card,
            card_layout,
            '可直接粘贴分享文案、视频/图文链接、合集链接或作者主页链接，支持一次粘贴多条',
        )
        self._sync_quality_enabled()
        root.addWidget(input_card)

    def _attach_filter_row(self, parent, layout, *, date_tooltip: str, collection_tooltip: str):
        self._filter_row = DateFilterCollectionRow(
            parent, date_tooltip=date_tooltip, collection_tooltip=collection_tooltip,
        )
        self.date_filter_check = self._filter_row.date_filter_check
        self.start_date_edit = self._filter_row.start_date_edit
        self.end_date_edit = self._filter_row.end_date_edit
        self.expand_collection_check = self._filter_row.expand_collection_check
        layout.addWidget(self._filter_row)

    def _attach_url_row(self, parent, layout, placeholder: str):
        self._url_row = UrlInputRow(placeholder, self._parse_url, parent)
        self.url_text = self._url_row.url_text
        self.parse_btn = self._url_row.parse_btn
        layout.addWidget(self._url_row)

    def _build_list_and_progress(self, root):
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
        combo = getattr(self, 'platform_combo', None)
        if combo is not None:
            name = combo.currentText()
            for platform in self.platform_list:
                if platform.display_name == name:
                    return platform
        return self.platform_list[0] if self.platform_list else None

    def _selected_media_type(self):
        audio_radio = getattr(self, 'audio_radio', None)
        return 'audio' if (audio_radio is not None and audio_radio.isChecked()) else 'video'

    def _selected_quality_preference(self):
        index = self.quality_combo.currentIndex()
        if 0 <= index < len(QUALITY_PREFERENCES):
            return QUALITY_PREFERENCES[index][0]
        return 'highest'

    def _sync_quality_enabled(self, *_):
        video_radio = getattr(self, 'video_radio', None)
        self.quality_combo.setEnabled(video_radio.isChecked() if video_radio is not None else True)

    def _sync_date_filter_enabled(self, *_):
        filter_row = getattr(self, '_filter_row', None)
        if filter_row is not None:
            filter_row.sync_enabled()

    def _profile_date_range(self):
        filter_row = getattr(self, '_filter_row', None)
        if filter_row is None:
            return None, None, ''
        return filter_row.date_range()

    def _expand_collection_enabled(self) -> bool:
        check = getattr(self, 'expand_collection_check', None)
        return bool(check is not None and check.isChecked())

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
            data['quality_preference'] = self._selected_quality_preference()
            url = option.get('url')
            if url:
                data['video_url'] = url
                data['quality_label'] = option.get('label', '')
                if option.get('audio_url'):
                    data['audio_url'] = option['audio_url']
                if option.get('backup_urls') is not None:
                    data['backup_urls'] = list(option.get('backup_urls') or [])
                if option.get('audio_backup_urls') is not None:
                    data['audio_backup_urls'] = list(option.get('audio_backup_urls') or [])

    @staticmethod
    def _safe_int(value):
        return safe_int(value)

    @staticmethod
    def _resolve_url_strict(platform, url):
        return resolve_url_strict(platform, url)

    def _selected_audio_format(self):
        return 'mp3'

    def _save_caption_enabled(self):
        return False

    def _convert_webp_enabled(self):
        return False

    def _add_item(self, info, platform):
        spec = build_queue_item_spec(
            info,
            self._download_dir_from_settings(),
            self._selected_media_type(),
            self._selected_audio_format(),
            self._video_quality_options,
            self._select_quality_option,
        )
        iid = str(uuid.uuid4())
        self.download_list.add_item(
            iid=iid,
            filename=spec['display_filename'],
            platform_name=platform.name,
            video_id=info.video_id,
            video_url=spec['video_url'],
            title=info.title,
            filepath=spec['filepath'],
            quality_options=spec['quality_options'],
        )
        item = self.download_list.item_data[iid]
        extra = spec['extra']
        selected_quality = spec['selected_quality']
        item['media_type'] = spec['media_type']
        item['subdir'] = spec['subdir']
        item['preserve_filename'] = spec['preserve_filename']
        item['audio_format'] = spec['audio_format']
        item['quality_preference'] = self._selected_quality_preference()
        item['audio_url'] = selected_quality.get('audio_url') or info.audio_url or ''
        item['backup_urls'] = list(selected_quality.get('backup_urls') or [])
        item['audio_backup_urls'] = list(
            selected_quality.get('audio_backup_urls') or extra.get('audio_backup_urls') or []
        )
        extra_keys = getattr(platform, 'queue_item_extra_keys', ('lazy_resolve', 'caption_text'))
        for key in extra_keys:
            if key in extra:
                item[key] = extra[key]
        item['save_caption'] = self._save_caption_enabled()
        item['convert_webp'] = self._convert_webp_enabled()
        if spec['images']:
            item['images'] = spec['images']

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
        self._set_download_buttons_enabled(False)
        headers_by_platform = self._batch.begin_batch(
            iids, batch_label, self.download_list.item_data, self.platforms,
            renumber=renumber, cookies_loader=load_cookies,
        )
        for iid in iids:
            data = self.download_list.item_data[iid]
            self._batch.submit(self._download_one, iid, data, headers_by_platform.get(data.get('platform')))
        self.status_message.emit(
            f'[*] {batch_label}已加入下载队列 {len(iids)} 个，最多同时下载 {self._batch.max_workers} 个'
        )

    def _set_download_buttons_enabled(self, enabled):
        self.dl_all_btn.setEnabled(enabled)
        self.clear_list_btn.setEnabled(enabled)
        self.retry_failed_btn.setEnabled(enabled)

    def _sync_executor_workers(self):
        self._batch.sync_workers(self.settings_getter())

    def _download_one(self, iid, data, headers):
        run_single_download_task(
            iid,
            data,
            headers,
            self.platforms,
            default_quality=self._selected_quality_preference(),
            download_video_fn=download_video,
            on_started=self.download_started.emit,
            on_progress=self.download_progress.emit,
            on_done=self.download_done.emit,
            on_failed=self.download_failed.emit,
            download_success_callback=self.download_success_callback,
            cookies_loader=load_cookies,
        )

    def _on_dl_started(self, iid):
        self.download_list.update_status(iid, STATUS_DOWNLOADING)

    def _on_dl_progress(self, iid, downloaded, total, title_trunc):
        item_pct = self._batch.record_progress(iid, downloaded, total)
        self.download_list.update_status(iid, STATUS_DOWNLOADING, item_pct)

    def _on_dl_done(self, iid, title_trunc, filepath):
        self.download_list.update_status(iid, STATUS_DONE, '100%')
        self.status_message.emit(f'[OK] 下载完成: {title_trunc}')
        finished, pct, status = self._batch.record_done(filepath)
        if finished:
            self._finish_download_batch(status)
        else:
            self.progress_panel.set_progress(pct, status)

    def _on_dl_failed(self, iid, title_trunc, error):
        diagnosis = diagnose_download_error(error, title=title_trunc)
        self.download_list.update_status(iid, STATUS_FAILED)
        self.download_list.set_item_error(iid, diagnosis)
        self.status_message.emit(f'[!] 下载失败: {title_trunc}（{diagnosis.title}）')
        if error:
            self.status_message.emit(f'[!] 下载失败详情: {error}')
        finished, pct, status = self._batch.record_failed(diagnosis)
        if finished:
            self._finish_download_batch(status)
        else:
            self.progress_panel.set_progress(pct, status)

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
            self._navigate_to(self._login_navigation_target())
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
        return self._batch.resolve_open_target(self._download_dir_from_settings())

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
        return show_download_summary_dialog(
            self.window(),
            total,
            success,
            failed,
            display_dir=display_dir,
            failed_diagnoses=self._batch_failed_diagnoses,
        )

    def _clear_completed(self):
        self.download_list.remove_completed(STATUS_DONE)

    def _clear_download_list(self):
        self.download_list.clear_all()
        self._batch.clear_progress()
        self.progress_panel.set_progress(0, '就绪')

    def shutdown(self):
        self._batch.shutdown()

    def _open_folder(self, path):
        open_path_in_explorer(path)

    def _show_error(self, title, content):
        show_toast(self.window(), 'error', title, content)

    def _show_warning(self, title, content):
        show_toast(self.window(), 'warning', title, content)

    def _show_info(self, title, content):
        show_toast(self.window(), 'info', title, content)
