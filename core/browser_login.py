from contextlib import suppress
from time import monotonic
from typing import Callable, Optional
from urllib.parse import parse_qs, urlsplit, urlunsplit

from core.base_platform import BasePlatform
from core.cookie_manager import save_cookies

try:
    from playwright.sync_api import Error as PlaywrightError, sync_playwright
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
except ImportError:
    sync_playwright = None


_BROWSER_CHANNELS = (('msedge', 'Microsoft Edge'), ('chrome', 'Google Chrome'))
_BROWSER_LAUNCH_TIMEOUT_MS = 10_000
_PAGE_TIMEOUT_MS = 15_000
_SCAN_TIMEOUT_SECONDS = 120


def perform_browser_login(
    platform: BasePlatform,
    status_callback: Optional[Callable[[str], None]] = None,
    *,
    on_scan_ready: Optional[Callable[[str], None]] = None,
) -> Optional[dict]:
    """Use a locally installed browser to scan the QR code and save login cookies."""
    status = status_callback or print
    if sync_playwright is None:
        status('[!] 缺少 Playwright 登录组件，请重新解压完整发布包。源码运行请安装 requirements.txt。')
        return None

    try:
        with sync_playwright() as playwright:
            for channel, name in _BROWSER_CHANNELS:
                status(f'[*] 正在打开 {name}…')
                try:
                    browser = playwright.chromium.launch(
                        channel=channel, headless=False, timeout=_BROWSER_LAUNCH_TIMEOUT_MS,
                    )
                except PlaywrightError as exc:
                    reason = str(exc).split('\n', 1)[0]
                    status(f'[!] {name} 启动失败：{reason}')
                    continue

                try:
                    return _login_in_browser(browser, platform, status, on_scan_ready)
                finally:
                    with suppress(PlaywrightError):
                        browser.close()

            status('[!] 无法打开浏览器，请确认已安装并能正常打开 Microsoft Edge 或 Google Chrome。')
    except PlaywrightTimeoutError:
        status(f'[!] {platform.display_name}登录页加载超时，请检查网络后重试。')
    except (PlaywrightError, OSError) as exc:
        reason = str(exc).split('\n', 1)[0].partition(' at http')[0]
        status(f'[!] 浏览器登录失败：{reason}')
    return None


def _login_in_browser(browser, platform, status, on_scan_ready):
    home_url = platform.login_url.rstrip('/') + '/'
    context = browser.new_context(viewport={'width': 1280, 'height': 720}, locale='zh-CN')
    page = context.new_page()
    page.set_default_navigation_timeout(_PAGE_TIMEOUT_MS)
    domain = platform.cookie_domain.lower().lstrip('.')

    def get_cookies():
        cookies = []
        for cookie in context.cookies():
            host = cookie['domain'].lower().lstrip('.')
            if host == domain or host.endswith('.' + domain):
                cookies.append(cookie)
        return cookies

    status(f'[*] 正在打开{platform.display_name}登录页…')
    _open_login_page(page, home_url, status, on_scan_ready)
    custom_login_check = getattr(platform, 'is_browser_logged_in', None)
    initial_cookies = (
        {c['name']: c['value'] for c in get_cookies()} if callable(custom_login_check) else {}
    )

    deadline = monotonic() + _SCAN_TIMEOUT_SECONDS
    recovered_url = None
    while monotonic() < deadline:
        if page.is_closed():
            status('[!] 浏览器窗口已关闭，请重新发起扫码登录。')
            return None

        cookies = get_cookies()
        is_logged_in = (
            bool(custom_login_check(page, cookies, initial_cookies))
            if callable(custom_login_check)
            else bool(_find_session_cookie(cookies, platform.session_cookie_names))
        )
        if is_logged_in:
            if callable(custom_login_check):
                page.wait_for_timeout(400)
                cookies = get_cookies()
            save_cookies(cookies, platform.name)
            status('[OK] 登录信息已保存')
            return {cookie['name']: cookie['value'] for cookie in cookies}

        page_url = page.url
        current_url = _normalize_platform_url(page_url)
        if current_url != page_url:
            page.goto(current_url, wait_until='domcontentloaded')
            continue

        if current_url != recovered_url:
            # Give the SSO callback time to set cookies before leaving the page.
            has_ticket = _sso_callback_has_ticket(current_url)
            if has_ticket or _is_missing_param_error(current_url, _playwright_page_text(page)):
                recovered_url = current_url
                for _ in range(15):
                    page.wait_for_timeout(200)
                    if _find_session_cookie(get_cookies(), platform.session_cookie_names):
                        break
                else:
                    if has_ticket:
                        page.goto(home_url, wait_until='domcontentloaded')
                    else:
                        status('[*] 登录回调缺少参数，正在重新打开登录入口…')
                        _open_login_page(page, home_url, status, on_scan_ready)
                continue

        page.wait_for_timeout(500)

    status('[!] 扫码登录超时，请重新发起登录并在手机上确认。')
    return None


def _open_login_page(page, home_url, status, on_scan_ready):
    page.goto(home_url, wait_until='domcontentloaded')
    try:
        page.get_by_text('登录', exact=True).filter(visible=True).first.click(timeout=8_000)
    except PlaywrightTimeoutError:
        prompt = '请在浏览器中点击登录后扫码'
    else:
        prompt = '请在浏览器中扫码'
    status(f'[*] {prompt}')
    if on_scan_ready:
        on_scan_ready(prompt)


def _normalize_platform_url(url: str) -> str:
    parts = urlsplit(url)
    if not parts.scheme or not parts.netloc:
        return url

    path = parts.path
    while '//' in path:
        path = path.replace('//', '/')
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))


def _is_sso_callback_url(url: str) -> bool:
    return 'passport/sso/login/callback' in url


def _sso_callback_has_ticket(url: str) -> bool:
    if not _is_sso_callback_url(url):
        return False
    tickets = parse_qs(urlsplit(url).query, keep_blank_values=True).get('ticket', [])
    return any(ticket.strip() for ticket in tickets)


def _is_missing_param_error(url: str, page_text: str) -> bool:
    compact_text = page_text.replace(' ', '')
    return (
        _is_sso_callback_url(url)
        or 'error_code=3' in url
        or '"error_code":3' in compact_text
        or "'error_code':3" in compact_text
        or '缺少参数' in page_text
    )


def _playwright_page_text(page) -> str:
    try:
        return page.locator('body').inner_text(timeout=500)
    except PlaywrightTimeoutError:
        return ''


def _find_session_cookie(cookies, session_names):
    return any(cookie['name'] in session_names and cookie.get('value') for cookie in cookies)
