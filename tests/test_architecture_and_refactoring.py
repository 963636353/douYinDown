"""Architecture guardrails and regression tests for modular refactoring."""

import ast
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtWidgets import QApplication, QWidget

import douyin_downloader
from core.config_manager import DEFAULT_CONFIG, load_config, save_config
from core.error_diagnosis import (
    ACTION_SWITCH_KUAISHOU,
    ParseBatchResult,
    ParseFailureItem,
    diagnose_empty_result,
    diagnose_parse_error,
    diagnose_unrecognized_url,
    is_switch_platform_action,
    platform_for_switch_action,
)
from core.filename_util import sanitize_filename
from gui.download_batch_controller import DownloadBatchController, clamp_max_concurrent
from gui.error_widgets import ParseFailureDialog
from gui.platform_registry import PLATFORM_UI_REGISTRY, get_platform_ui_spec
from platforms.bilibili.platform import BilibiliPlatform
from platforms.douyin.platform import DouyinPlatform
from platforms.kuaishou.platform import KuaishouPlatform
from platforms.xiaohongshu.platform import XiaohongshuPlatform

ROOT = Path(__file__).resolve().parents[1]


class ArchitectureLayeringTests(unittest.TestCase):
    def _imports_in_file(self, path: Path) -> set:
        tree = ast.parse(path.read_text(encoding='utf-8'))
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.add(node.module)
        return mods

    def test_core_has_no_reverse_dependency_on_platforms_or_gui(self):
        for py_file in (ROOT / 'core').glob('*.py'):
            mods = self._imports_in_file(py_file)
            forbidden = [m for m in mods if m.startswith(('platforms', 'gui', 'PyQt', 'qfluent'))]
            self.assertEqual(forbidden, [], f'{py_file.name} 不应依赖上层模块: {forbidden}')

    def test_platforms_are_isolated_from_each_other_and_gui(self):
        for pkg_dir in (ROOT / 'platforms').iterdir():
            if not pkg_dir.is_dir() or pkg_dir.name.startswith('_'):
                continue
            for py_file in pkg_dir.glob('*.py'):
                mods = self._imports_in_file(py_file)
                for mod in mods:
                    self.assertFalse(mod.startswith(('gui', 'PyQt', 'qfluent')), f'{py_file} 依赖 GUI: {mod}')
                    if mod.startswith('platforms.'):
                        self.assertTrue(
                            mod.startswith(f'platforms.{pkg_dir.name}'),
                            f'{py_file} 跨平台耦合: {mod}',
                        )

    def test_download_tabs_do_not_import_platform_implementations(self):
        for name in ('download_tab.py', 'bilibili_download_tab.py', 'xiaohongshu_download_tab.py', 'kuaishou_download_tab.py'):
            mods = self._imports_in_file(ROOT / 'gui' / name)
            bad = [m for m in mods if m.startswith('platforms')]
            self.assertEqual(bad, [], f'gui/{name} 不应直接导入平台包: {bad}')


class RefactoringBehaviorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_config_manager_roundtrip_and_unknown_key_filtering(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, 'config.json')
            self.assertEqual(load_config(cfg_path), DEFAULT_CONFIG)
            saved = save_config({'download_dir': tmp, 'max_concurrent': 5, 'unknown': 'x'}, cfg_path)
            self.assertNotIn('unknown', saved)
            reloaded = load_config(cfg_path)
            self.assertEqual(reloaded['download_dir'], tmp)
            self.assertEqual(reloaded['max_concurrent'], 5)

    def test_shared_filename_sanitizer_and_platform_delegation(self):
        self.assertEqual(sanitize_filename('a/b:c*d?'), 'a_b_c_d')
        self.assertEqual(sanitize_filename('   ', default='fallback'), 'fallback')
        self.assertEqual(DouyinPlatform().sanitize_filename('测试/标题'), '测试_标题')
        self.assertEqual(BilibiliPlatform().sanitize_filename(''), 'bilibili_video')
        self.assertEqual(XiaohongshuPlatform().sanitize_filename(''), 'xiaohongshu_note')
        self.assertEqual(KuaishouPlatform().sanitize_filename(''), 'kuaishou_work')

    def test_kuaishou_failure_dialog_passes_through_switch_action_and_hints(self):
        diag = diagnose_unrecognized_url('https://v.kuaishou.com/abc', platform_display='抖音')
        self.assertEqual(diag.action_type, ACTION_SWITCH_KUAISHOU)
        self.assertTrue(is_switch_platform_action(ACTION_SWITCH_KUAISHOU))
        self.assertEqual(platform_for_switch_action(ACTION_SWITCH_KUAISHOU), 'kuaishou')

        batch = ParseBatchResult(total_urls=1, failures=[ParseFailureItem(0, 'https://v.kuaishou.com/abc', diag)])
        host = QWidget()
        dlg = ParseFailureDialog(batch, host)
        try:
            self.assertEqual(dlg.yesButton.text(), '转到快手下载')
            dlg.yesButton.click()
            self.assertEqual(dlg.selected_action, ACTION_SWITCH_KUAISHOU)
        finally:
            dlg.deleteLater()
            host.close()
            host.deleteLater()

        ks_short_net = diagnose_parse_error(
            requests.exceptions.ReadTimeout('timed out'), url='https://v.kuaishou.com/abc', platform_display='快手',
        )
        self.assertIn('短链展开失败', ks_short_net.title)

        bili_unavail = diagnose_parse_error(Exception('Video unavailable'), platform_display='B站')
        self.assertIn('B 站', bili_unavail.suggestion)
        self.assertNotIn('抖音', bili_unavail.suggestion)

        empty_col = diagnose_empty_result('collection')
        self.assertNotIn('抖音', empty_col.suggestion)

    def test_batch_controller_registry_and_legacy_cli_wrapper(self):
        self.assertEqual(clamp_max_concurrent({'max_concurrent': 99}), 10)
        self.assertEqual(clamp_max_concurrent({'max_concurrent': 0}), 1)
        ctrl = DownloadBatchController({'max_concurrent': 2})
        try:
            ctrl.total_count = 2
            done, pct, _ = ctrl.record_done('downloads/a.mp4')
            self.assertFalse(done)
            self.assertEqual(pct, 50)
            done2, pct2, status = ctrl.record_done('downloads/b.mp4')
            self.assertTrue(done2)
            self.assertEqual(pct2, 100)
            self.assertIn('2 个', status)
        finally:
            ctrl.shutdown()

        self.assertEqual(set(PLATFORM_UI_REGISTRY.keys()), {'douyin', 'bilibili', 'xiaohongshu', 'kuaishou'})
        self.assertIsNotNone(get_platform_ui_spec('bilibili').in_app_qr_dialog_cls)
        self.assertEqual(douyin_downloader.sanitize_filename('a:b'), 'a_b')
        with patch.object(douyin_downloader._PLATFORM, 'resolve_short_url', return_value='https://www.douyin.com/video/7123456789012345678'):
            self.assertEqual(douyin_downloader.extract_aweme_id('https://v.douyin.com/x/'), '7123456789012345678')

    def test_download_error_login_target_window_shutdown_and_non_douyin_fallback(self):
        from core.error_diagnosis import ACTION_GO_LOGIN, ErrorDiagnosis
        from gui.app import MainWindow
        from gui.bilibili_download_tab import BilibiliDownloadTab
        from gui.error_widgets import DownloadErrorDialog

        nav_hits = []
        tab = BilibiliDownloadTab(
            None,
            BilibiliPlatform(),
            lambda _m: None,
            lambda: {'download_dir': 'downloads'},
            navigate_callback=nav_hits.append,
        )
        try:
            tab.download_list.add_item(
                iid='b1', filename='demo.mp4', platform_name='bilibili',
                video_id='BV1xx411c7mD', video_url='https://example.com/1.mp4',
                title='测试', filepath='downloads/demo.mp4',
            )
            tab.download_list.set_item_error(
                'b1', ErrorDiagnosis('auth_expired', '登录失效', '原因', '建议', ACTION_GO_LOGIN, '去登录')
            )

            def _pick_login(dlg):
                dlg.selected_action = ACTION_GO_LOGIN
                return True

            with patch.object(DownloadErrorDialog, 'exec', _pick_login):
                tab._inspect_download_error('b1')
            self.assertEqual(nav_hits, ['login:bilibili'])
        finally:
            tab.shutdown()
            tab.close()
            tab.deleteLater()

        with patch.object(MainWindow, '_start_update_check'), patch('gui.app.AuthorizationTab.refresh_license'):
            win = MainWindow([BilibiliPlatform()])
            try:
                self.assertIsInstance(win.bilibili_download_tab, BilibiliDownloadTab)
                self.assertIs(win.download_tab, win.bilibili_download_tab)
                executor = win.bilibili_download_tab._executor
            finally:
                win.authorization_tab._on_quit()
                win.close()
                win.deleteLater()
                self.app.processEvents()
            self.assertTrue(executor._shutdown)


if __name__ == '__main__':
    unittest.main()
