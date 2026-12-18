import tempfile
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call, patch

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from core import browser_login, cookie_manager


class BrowserLoginTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.platform = SimpleNamespace(
            name='douyin', display_name='抖音',
            login_url='https://www.douyin.com/', cookie_domain='.douyin.com',
            session_cookie_names=['sessionid', 'sid_tt'],
        )
        self.playwright = MagicMock()
        self.launch = self.playwright.__enter__.return_value.chromium.launch
        self.browser = self.launch.return_value
        self.context = self.browser.new_context.return_value
        self.page = self.context.new_page.return_value
        self.page.url = self.platform.login_url
        self.page.is_closed.return_value = False
        stack.enter_context(patch.object(browser_login, 'sync_playwright', return_value=self.playwright))
        cookie_dir = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.object(cookie_manager, 'COOKIE_DIR', cookie_dir))
        self.messages = []
        self.scan_ready = Mock()
        self.session_cookie = {'name': 'sessionid', 'value': 'test-session', 'domain': 'www.douyin.com', 'expires': -1}
        self.context.cookies.return_value = [self.session_cookie]

    def login(self):
        return browser_login.perform_browser_login(self.platform, self.messages.append, on_scan_ready=self.scan_ready)

    def test_opens_edge_and_can_reload_saved_session_cookie(self):
        other_site_cookie = dict(self.session_cookie, value='other', domain='douyin.com.example.test')
        self.context.cookies.side_effect = [[other_site_cookie], [self.session_cookie, other_site_cookie]]
        self.page.locator.return_value.inner_text.return_value = ''

        self.assertEqual({'sessionid': 'test-session'}, self.login())
        self.assertEqual({'sessionid': 'test-session'}, cookie_manager.load_cookies('douyin'))
        self.launch.assert_called_once_with(channel='msedge', headless=False, timeout=10_000)
        self.scan_ready.assert_called_once_with('请在浏览器中扫码')
        self.browser.close.assert_called_once_with()
        self.assertIn('登录信息已保存', self.messages[-1])

    def test_falls_back_to_chrome_if_edge_cannot_start(self):
        self.launch.side_effect = [PlaywrightError('Edge not installed'), self.browser]

        self.assertEqual({'sessionid': 'test-session'}, self.login())
        self.assertEqual([
            call(channel='msedge', headless=False, timeout=10_000),
            call(channel='chrome', headless=False, timeout=10_000),
        ], self.launch.call_args_list)
        self.scan_ready.assert_called_once_with('请在浏览器中扫码')

    def test_reports_missing_browsers_without_trying_downloads(self):
        self.launch.side_effect = PlaywrightError('Browser not installed')

        self.assertIsNone(self.login())
        self.assertEqual(['msedge', 'chrome'], [item.kwargs['channel'] for item in self.launch.call_args_list])
        self.assertIn('无法打开浏览器', self.messages[-1])
        self.assertIsNone(cookie_manager.load_cookies('douyin'))
        self.scan_ready.assert_not_called()

    def test_prompts_for_manual_click_if_home_login_button_is_unavailable(self):
        click = self.page.get_by_text.return_value.filter.return_value.first.click
        click.side_effect = PlaywrightTimeoutError('Login button not found')

        self.assertEqual({'sessionid': 'test-session'}, self.login())
        self.page.goto.assert_called_once_with(self.platform.login_url, wait_until='domcontentloaded')
        self.scan_ready.assert_called_once_with('请在浏览器中点击登录后扫码')

    def test_closing_browser_ends_attempt_without_opening_chrome(self):
        self.page.is_closed.return_value = True

        self.assertIsNone(self.login())
        self.launch.assert_called_once()
        self.assertIn('浏览器窗口已关闭', self.messages[-1])
        self.assertIsNone(cookie_manager.load_cookies('douyin'))

    def test_times_out_without_overwriting_existing_session(self):
        cookie_manager.save_cookies([self.session_cookie], 'douyin')
        self.context.cookies.return_value = []
        self.page.locator.return_value.inner_text.return_value = ''
        with patch.object(browser_login, 'monotonic', side_effect=[0, 0, 121]):
            self.assertIsNone(self.login())

        self.assertIn('扫码登录超时', self.messages[-1])
        self.assertEqual({'sessionid': 'test-session'}, cookie_manager.load_cookies('douyin'))
        self.browser.close.assert_called_once_with()

    def test_auto_login_prompt_captures_initial_cookies_early_without_blocking_click(self):
        guest_cookie = {'name': 'web_session', 'value': 'guest-1', 'domain': '.xiaohongshu.com', 'expires': -1}
        real_cookie = {'name': 'web_session', 'value': 'user-2', 'domain': '.xiaohongshu.com', 'expires': -1}
        id_token = {'name': 'id_token', 'value': 'tok-1', 'domain': '.xiaohongshu.com', 'expires': -1}
        captured_initials = []

        def custom_check(_page, cookies, initial_cookies):
            captured_initials.append(dict(initial_cookies))
            return any(c['name'] == 'id_token' for c in cookies)

        self.platform = SimpleNamespace(
            name='xiaohongshu',
            display_name='小红书',
            login_url='https://www.xiaohongshu.com/explore',
            cookie_domain='.xiaohongshu.com',
            session_cookie_names=['web_session', 'id_token'],
            auto_shows_login_prompt=True,
            has_login_prompt=lambda _page: True,
            is_browser_logged_in=custom_check,
        )
        self.page.url = self.platform.login_url
        # 1st call: initial_cookies capture before click; 2nd: poll loop; 3rd: settle wait
        self.context.cookies.side_effect = [
            [guest_cookie],
            [real_cookie, id_token],
            [real_cookie, id_token],
        ]

        result = self.login()
        self.assertEqual({'web_session': 'user-2', 'id_token': 'tok-1'}, result)
        self.assertEqual([{'web_session': 'guest-1'}], captured_initials)
        self.page.get_by_text.assert_not_called()
        self.scan_ready.assert_called_once_with('请在浏览器中扫码')
