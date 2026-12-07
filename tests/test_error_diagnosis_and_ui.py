import os
import unittest
from unittest.mock import patch

import requests

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QApplication

from core.error_diagnosis import (
    ACTION_GO_LOGIN,
    ACTION_GO_SETTINGS,
    ACTION_RETRY_DOWNLOAD,
    ACTION_RETRY_PARSE,
    ParseBatchResult,
    ParseFailureItem,
    diagnose_auth_missing,
    diagnose_download_error,
    diagnose_empty_result,
    diagnose_parse_error,
    diagnose_unrecognized_url,
    summarize_failures,
)
from gui.download_tab import DownloadTab, STATUS_FAILED
from gui.error_widgets import DownloadErrorDialog, ParseFailureDialog
from platforms.douyin import url_parser
from platforms.douyin.platform import DouyinPlatform


class ErrorDiagnosisTests(unittest.TestCase):
    def test_unrecognized_url_distinguishes_other_platform_live_and_self_page(self):
        bili = diagnose_unrecognized_url('https://www.bilibili.com/video/BV1xx411c7mD')
        self.assertEqual(bili.category, 'unsupported_platform')
        self.assertIn('B站', bili.title)

        xhs = diagnose_unrecognized_url('https://www.xiaohongshu.com/explore/12345')
        self.assertEqual(xhs.category, 'unsupported_platform')
        self.assertIn('小红书', xhs.title)

        live = diagnose_unrecognized_url('https://live.douyin.com/123456')
        self.assertEqual(live.category, 'unsupported_live')
        self.assertIn('直播间', live.title)

        self_page = diagnose_unrecognized_url('https://www.douyin.com/user/self?showTab=like')
        self.assertEqual(self_page.category, 'invalid_url_format')
        self.assertIn('未选中具体作品', self_page.title)

    def test_parse_error_classification(self):
        net = diagnose_parse_error(
            requests.exceptions.ReadTimeout('HTTPSConnectionPool timed out'),
            url='https://v.douyin.com/abc/',
        )
        self.assertEqual(net.category, 'network')
        self.assertEqual(net.action_type, ACTION_GO_SETTINGS)

        blocked = diagnose_parse_error(RuntimeError('403 Forbidden ArgusSecurityPlugin'))
        self.assertEqual(blocked.category, 'rate_limited')
        self.assertEqual(blocked.action_type, ACTION_GO_LOGIN)

        expired = diagnose_parse_error(RuntimeError('接口返回为空，登录可能已失效'))
        self.assertEqual(expired.category, 'auth_expired')
        self.assertEqual(expired.action_type, ACTION_GO_LOGIN)

        private = diagnose_parse_error(Exception('Video unavailable: private'))
        self.assertEqual(private.category, 'video_unavailable')
        self.assertEqual(private.action_type, ACTION_RETRY_PARSE)

    def test_download_error_classification_and_summary(self):
        expired = diagnose_download_error('下载失败: HTTP 403')
        self.assertEqual(expired.category, 'link_expired')

        perm = diagnose_download_error(PermissionError('Permission denied'))
        self.assertEqual(perm.category, 'disk_or_permission')
        self.assertEqual(perm.action_type, ACTION_GO_SETTINGS)

        timeout = diagnose_download_error('Read timed out')
        self.assertEqual(timeout.category, 'network')
        self.assertEqual(timeout.action_type, ACTION_RETRY_DOWNLOAD)

        headline, detail, action, _label = summarize_failures([
            diagnose_parse_error(Exception('Video unavailable: delete')),
            diagnose_auth_missing('抖音'),
        ])
        self.assertEqual(action, ACTION_GO_LOGIN)
        self.assertIn('登录', headline)
        self.assertIn('主要原因', detail)

    def test_resolve_short_url_raise_on_error_preserves_default_compat(self):
        with patch('platforms.douyin.url_parser.requests.get', side_effect=requests.exceptions.ReadTimeout('timeout')):
            self.assertEqual(
                url_parser.resolve_short_url('https://v.douyin.com/abc/'),
                'https://v.douyin.com/abc/',
            )
            with self.assertRaises(ConnectionError) as ctx:
                url_parser.resolve_short_url('https://v.douyin.com/abc/', raise_on_error=True)
            self.assertIn('短链展开失败', str(ctx.exception))


class ErrorFeedbackGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _make_tab(self, nav_hits=None, status_logs=None):
        nav_hits = nav_hits if nav_hits is not None else []
        status_logs = status_logs if status_logs is not None else []
        tab = DownloadTab(
            parent=None,
            platforms=[DouyinPlatform()],
            status_callback=status_logs.append,
            settings_getter=lambda: {'download_dir': 'downloads', 'max_concurrent': 2},
            navigate_callback=nav_hits.append,
        )
        return tab, nav_hits, status_logs

    def test_banner_shows_auth_missing_and_navigates_to_login(self):
        tab, nav_hits, _logs = self._make_tab()
        try:
            diag = diagnose_auth_missing('抖音')
            result = ParseBatchResult(
                total_urls=1,
                failures=[ParseFailureItem(0, 'https://v.douyin.com/abc/', diag)],
                auth_blocked=True,
            )
            tab._on_parse_finished(result)
            self.assertFalse(tab.parse_notice_banner.isHidden())
            self.assertEqual(tab.parse_notice_banner.primary_btn.text(), '去登录')
            self.assertTrue(tab.parse_notice_banner.detail_btn.isHidden())

            tab.parse_notice_banner.primary_btn.click()
            self.assertEqual(nav_hits, ['login'])
        finally:
            tab.close()

    def test_partial_failure_banner_retry_and_keep_failed_urls(self):
        tab, _nav_hits, _logs = self._make_tab()
        try:
            result = ParseBatchResult(
                total_urls=2,
                success_items=1,
                failures=[
                    ParseFailureItem(
                        1,
                        'https://www.douyin.com/video/999',
                        diagnose_parse_error(Exception('Video unavailable: private')),
                    ),
                ],
            )
            tab._on_parse_finished(result)
            self.assertFalse(tab.parse_notice_banner.isHidden())
            self.assertIn('部分解析失败', tab.parse_notice_banner.title_label.text())
            self.assertFalse(tab.parse_notice_banner.detail_btn.isHidden())

            with patch.object(tab, '_start_parse_urls') as start_mock:
                tab.parse_notice_banner.primary_btn.click()
                start_mock.assert_called_once_with(['https://www.douyin.com/video/999'])

            tab._keep_failed_urls_in_input()
            self.assertEqual(tab.url_text.toPlainText(), 'https://www.douyin.com/video/999')
        finally:
            tab.close()

    def test_download_failed_sets_tooltip_and_dialogs_build_cleanly(self):
        tab, _nav_hits, logs = self._make_tab()
        try:
            tab.download_list.add_item(
                iid='id-1',
                filename='demo.mp4',
                platform_name='douyin',
                video_id='123',
                video_url='https://example.com/1.mp4',
                title='测试视频',
                filepath='downloads/demo.mp4',
            )
            tab._total_count = 2
            tab._done_count = 0
            tab._failed_count = 0
            tab._batch_failed_diagnoses = []
            tab._on_dl_failed('id-1', '测试视频', '下载失败: HTTP 403')

            self.assertEqual(tab.download_list.status('id-1'), STATUS_FAILED)
            diag = tab.download_list.item_data['id-1']['error_diagnosis']
            self.assertEqual(diag.category, 'link_expired')
            tooltip = tab.download_list.item(0, tab.download_list.COLUMN_STATUS).toolTip()
            self.assertIn('直链已失效', tooltip)
            self.assertTrue(any('文件直链已失效' in line for line in logs))

            dl_dlg = DownloadErrorDialog('demo.mp4', diag, tab)
            self.assertIn('下载失败', dl_dlg.title_label.text())
            dl_dlg.deleteLater()

            empty_diag = diagnose_empty_result('profile_date_filtered', '2026-01-01 至 2026-01-07')
            pf_dlg = ParseFailureDialog(
                ParseBatchResult(total_urls=1, failures=[ParseFailureItem(0, 'https://www.douyin.com/user/x', empty_diag)]),
                tab,
            )
            self.assertIn('所选日期范围内没有作品', pf_dlg.report_view.toPlainText())
            pf_dlg.deleteLater()
        finally:
            tab.close()

    def test_download_summary_dialog_open_folder_and_failure_states(self):
        import tempfile
        from core import update_checker
        from gui.about_tab import AboutTab

        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = os.path.join(tmpdir, 'demo.mp4')
            with open(video_path, 'wb') as handle:
                handle.write(b'ok')

            settings = {'download_dir': tmpdir, 'open_folder_after': True}
            tab = DownloadTab(None, [], lambda _m: None, lambda: dict(settings))
            opened_targets = []
            tab.open_folder_requested.disconnect()
            tab.open_folder_requested.connect(opened_targets.append)
            try:
                captured = {}

                def fake_exec_accept(dialog_self):
                    captured['title'] = dialog_self.titleLabel.text()
                    captured['content'] = dialog_self.contentLabel.text()
                    captured['yes'] = dialog_self.yesButton.text()
                    captured['cancel'] = dialog_self.cancelButton.text()
                    captured['cancel_hidden'] = dialog_self.cancelButton.isHidden()
                    return True

                with patch('gui.download_tab.MessageBox.exec', fake_exec_accept):
                    tab._total_count = 1
                    tab._success_count = 1
                    tab._failed_count = 0
                    tab._download_success_dirs = [tmpdir]
                    tab._download_success_paths = [video_path]
                    tab._summary_shown = False
                    tab._finish_download_batch('全部下载完成 (1 个)')

                self.assertEqual(captured['title'], '下载完成')
                self.assertIn(f'保存位置：{os.path.normpath(tmpdir)}', captured['content'])
                self.assertEqual(captured['yes'], '打开所在文件夹')
                self.assertEqual(captured['cancel'], '确定')
                self.assertFalse(captured['cancel_hidden'])
                self.assertEqual(opened_targets, [os.path.normpath(video_path)])

                opened_targets.clear()
                captured.clear()
                with patch('gui.download_tab.MessageBox.exec', fake_exec_accept):
                    tab._total_count = 1
                    tab._success_count = 0
                    tab._failed_count = 1
                    tab._download_success_dirs = []
                    tab._download_success_paths = []
                    tab._batch_failed_diagnoses = [diagnose_download_error('HTTP 403')]
                    tab._summary_shown = False
                    tab._finish_download_batch('下载完成 (1 个)')

                self.assertEqual(captured['title'], '下载失败')
                self.assertNotIn('保存位置：', captured['content'])
                self.assertEqual(captured['yes'], '确定')
                self.assertTrue(captured['cancel_hidden'])
                self.assertEqual(opened_targets, [])
            finally:
                tab.close()

        with patch.object(update_checker, 'APP_VERSION', '20990101'):
            about = AboutTab(None)
            try:
                self.assertEqual(about.version_label.text(), '版本号：20990101')
            finally:
                about.close()


if __name__ == '__main__':
    unittest.main()
