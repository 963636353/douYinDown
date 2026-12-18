import logging
import os
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

import core.logger as app_logger
from core.parse_service import run_batch_parse


def _cleanup_app_handlers():
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, app_logger._HANDLER_TAG, False):
            root.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass


class LoggerModuleTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.log_path = os.path.join(self._tmpdir.name, 'app.log')
        self._orig_sys_hook = sys.excepthook
        self._orig_thread_hook = getattr(threading, 'excepthook', None)
        self._orig_hooks_installed = app_logger._HOOKS_INSTALLED
        _cleanup_app_handlers()

    def tearDown(self):
        _cleanup_app_handlers()
        sys.excepthook = self._orig_sys_hook
        if hasattr(threading, 'excepthook') and self._orig_thread_hook is not None:
            threading.excepthook = self._orig_thread_hook
        app_logger._HOOKS_INSTALLED = self._orig_hooks_installed
        self._tmpdir.cleanup()

    def test_setup_logging_idempotent_and_rotates(self):
        app_logger.setup_logging(log_path=self.log_path, max_bytes=300, backup_count=2)
        app_logger.setup_logging(log_path=self.log_path, max_bytes=300, backup_count=2)

        tagged = [
            h for h in logging.getLogger().handlers
            if getattr(h, app_logger._HANDLER_TAG, False)
        ]
        self.assertEqual(len(tagged), 1)

        test_logger = logging.getLogger('test.rotate')
        for i in range(15):
            test_logger.info('line-%02d %s', i, 'x' * 50)
        for h in tagged:
            h.flush()

        self.assertTrue(os.path.isfile(self.log_path))
        self.assertTrue(os.path.isfile(self.log_path + '.1'))

    def test_status_message_routes_levels(self):
        app_logger.setup_logging(log_path=self.log_path)
        app_logger.log_status_message('[OK] 解析完成')
        app_logger.log_status_message('[!] 登录状态失效')
        app_logger.log_status_message('[ERROR] 严重错误')

        with open(self.log_path, encoding='utf-8') as f:
            content = f.read()
        self.assertIn('[INFO] [app.status] [OK] 解析完成', content)
        self.assertIn('[WARNING] [app.status] [!] 登录状态失效', content)
        self.assertIn('[ERROR] [app.status] [ERROR] 严重错误', content)

    def test_startup_summary_and_device_identity(self):
        app_logger.setup_logging(log_path=self.log_path)
        fake_platforms = [
            SimpleNamespace(name='douyin', session_cookie_names=['sessionid']),
            SimpleNamespace(name='bilibili', session_cookie_names=['SESSDATA']),
        ]
        cookie_map = {
            'douyin': {'sessionid': 'abc', 'ttwid': '123'},
            'bilibili': None,
        }
        with mock.patch('core.logger.load_cookies', side_effect=lambda n: cookie_map.get(n)), \
             mock.patch('core.logger.find_ffmpeg', return_value='C:/ffmpeg/bin/ffmpeg.exe'):
            snap = app_logger.log_startup_summary(
                platforms=fake_platforms,
                config={'proxy_enabled': True, 'proxy_url': 'http://127.0.0.1:7890', 'max_concurrent': 3},
            )
        app_logger.log_device_identity('3290337ada7653eca9cfd6790e09841a')

        self.assertEqual(snap['ffmpeg'], 'C:/ffmpeg/bin/ffmpeg.exe')
        self.assertTrue(snap['proxy_enabled'])
        with open(self.log_path, encoding='utf-8') as f:
            content = f.read()
        self.assertIn('=== 应用启动 | version=', content)
        self.assertIn('douyin=ok(keys=2,session=sessionid)', content)
        self.assertIn('bilibili=missing', content)
        self.assertIn('http://127.0.0.1:7890', content)
        self.assertIn('computer_uuid=3290337ada7653eca9cfd6790e09841a', content)

    def test_exception_hooks_capture_main_and_thread_crashes(self):
        app_logger.setup_logging(log_path=self.log_path)
        app_logger._HOOKS_INSTALLED = False
        sys.excepthook = lambda *_args: None
        if hasattr(threading, 'excepthook'):
            threading.excepthook = lambda *_args: None
        app_logger.install_exception_hooks()

        try:
            raise RuntimeError('main boom')
        except RuntimeError:
            exc_type, exc_val, exc_tb = sys.exc_info()
            sys.excepthook(exc_type, exc_val, exc_tb)

        def _bad_worker():
            raise ValueError('thread boom')

        worker = threading.Thread(target=_bad_worker, name='CrashWorker')
        worker.start()
        worker.join(timeout=3)

        with open(self.log_path, encoding='utf-8') as f:
            content = f.read()
        self.assertIn('未捕获的主线程异常: RuntimeError: main boom', content)
        self.assertIn('未捕获的子线程异常 [thread=CrashWorker]: ValueError: thread boom', content)
        self.assertIn('Traceback (most recent call last):', content)

    def test_parse_service_logs_full_url_and_traceback_on_error(self):
        app_logger.setup_logging(log_path=self.log_path)

        class _BoomPlatform:
            name = 'douyin'
            display_name = '抖音'
            session_cookie_names = ['sessionid']

            def resolve_short_url(self, url, raise_on_error=True):
                return 'https://www.douyin.com/video/7400000000000000001?xsec_token=raw-token-123'

            def extract_collection_id(self, url):
                return None

            def extract_video_id(self, url):
                return '7400000000000000001'

            def get_video_info(self, video_id, cookies):
                err = RuntimeError('api status 403 forbidden')
                err.status_code = 403
                raise err

        run_batch_parse(
            _BoomPlatform(),
            ['https://v.douyin.com/shortABC/'],
            cookies_loader=lambda _name: {'sessionid': 's1'},
            on_status=lambda _msg: None,
            on_item=lambda *_args: None,
            on_collection=lambda *_args: None,
        )

        with open(self.log_path, encoding='utf-8') as f:
            content = f.read()
        self.assertIn('短链展开 (1/1): platform=douyin, raw=https://v.douyin.com/shortABC/', content)
        self.assertIn('xsec_token=raw-token-123', content)
        self.assertIn('exc_type=RuntimeError, status_code=403', content)
        self.assertIn('Traceback (most recent call last):', content)


if __name__ == '__main__':
    unittest.main()
