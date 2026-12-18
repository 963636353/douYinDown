"""Mixin encapsulating URL parsing, collection selection, and parse-error recovery UI."""

import threading

from core.cookie_manager import load_cookies
from core.error_diagnosis import (
    ACTION_GO_LOGIN,
    ACTION_GO_SETTINGS,
    ACTION_RETRY_PARSE,
    platform_for_switch_action,
)
from core.parse_service import run_batch_parse
from core.url_extractor import extract_urls
from gui.collection_dialog import CollectionSelectDialog
from gui.error_widgets import ParseFailureDialog


class DownloadParseMixin:
    """Handles link extraction, background parse lifecycle, collections, and parse notices."""

    def _extract_input_urls(self, raw: str) -> list:
        platform = self._get_current_platform()
        extract_fn = getattr(platform, 'extract_inputs', None) if platform else None
        return extract_fn(raw) if callable(extract_fn) else extract_urls(raw)

    def _parse_url(self):
        raw = self.url_text.toPlainText().strip()
        if not raw:
            self._show_warning('提示', '请先粘贴视频、合集或主页链接')
            return
        urls = self._extract_input_urls(raw)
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
        expand_video_collection = self._expand_collection_enabled()

        self._last_parse_result = None
        self._parse_cancel_event = threading.Event()
        cancel_event = self._parse_cancel_event
        self.parse_notice_banner.hide()
        self.parse_btn.setEnabled(False)
        self.parse_btn.setText('解析中...')
        self.url_text.setEnabled(False)
        start_msg = f'[*] 已提取 {len(urls)} 个去重链接，正在解析...'
        self.parse_progress_banner.start(start_msg)
        self.status_message.emit(start_msg)

        def _emit_parse_status(message):
            self.status_message.emit(message)
            self.parse_progress_updated.emit(message)

        def _do_batch_parse():
            batch_result = run_batch_parse(
                platform, urls, cookies_loader=load_cookies,
                on_status=_emit_parse_status, on_item=self.add_item_requested.emit,
                on_collection=self.collection_parsed.emit,
                start_time=start_time, end_time=end_time, date_range_label=date_range_label,
                expand_video_collection=expand_video_collection, cancel_event=cancel_event,
            )
            self.parse_finished.emit(batch_result)
            self.parse_done_requested.emit()
            if not batch_result.failures and not batch_result.auth_blocked and not batch_result.cancelled:
                self.clear_url_requested.emit()

        threading.Thread(target=_do_batch_parse, daemon=True).start()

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

    def _on_parse_progress_updated(self, message):
        if self._parse_cancel_event is not None and not self._parse_cancel_event.is_set():
            self.parse_progress_banner.update_status(message)

    def _cancel_parse(self):
        if self._parse_cancel_event is None or self._parse_cancel_event.is_set():
            return
        self._parse_cancel_event.set()
        self.parse_progress_banner.mark_stopping()
        self.status_message.emit('[*] 正在停止解析，已解析的作品将保留...')

    def _all_parse_done(self):
        self._parse_cancel_event = None
        self.parse_progress_banner.finish()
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

    def _login_navigation_target(self):
        return 'login'

    def _switch_to_other_platform(self, target_platform):
        failed_urls = self._last_parse_result.failed_urls if self._last_parse_result else []
        self.parse_notice_banner.hide()
        if self.switch_platform_callback is not None:
            self.switch_platform_callback(target_platform, failed_urls)
        else:
            self._navigate_to(target_platform)

    def _dispatch_error_action(self, action_type):
        if action_type == ACTION_GO_LOGIN:
            self._navigate_to(self._login_navigation_target())
            return True
        if action_type == ACTION_GO_SETTINGS:
            self._navigate_to('settings')
            return True
        target_platform = platform_for_switch_action(action_type)
        if target_platform:
            self._switch_to_other_platform(target_platform)
            return True
        return False

    def _handle_notice_action(self, action_type):
        if self._dispatch_error_action(action_type):
            return
        if action_type == ACTION_RETRY_PARSE:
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
        if self._dispatch_error_action(action):
            return
        if action == 'retry_failed':
            self._retry_failed_parse_urls()
        elif action == 'keep_failed':
            self._keep_failed_urls_in_input()

    def url_text_clear(self):
        self.url_text.clear()
