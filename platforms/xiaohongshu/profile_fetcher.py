"""Full Xiaohongshu creator profile fetcher (SSR fast path + Playwright scroll interception)."""

from contextlib import suppress
from typing import Callable, Dict, List, Optional, Tuple

from platforms.xiaohongshu.api import fetch_profile_ssr
from platforms.xiaohongshu.note_parser import extract_profile_ssr_data
from platforms.xiaohongshu.url_parser import DEFAULT_USER_AGENT, build_profile_url, decode_ref

try:
    from playwright.sync_api import Error as PlaywrightError, sync_playwright
except ImportError:
    PlaywrightError = Exception
    sync_playwright = None

_BROWSER_CHANNELS = ('msedge', 'chrome')
_MAX_SCROLL_ROUNDS = 120
_MAX_IDLE_ROUNDS = 4


def _card_note_id(card: dict) -> str:
    return str(card.get('note_id') or card.get('noteId') or card.get('id') or '').strip()


def _merge_cards(target: List[dict], seen: set, incoming: List[dict]) -> int:
    added = 0
    for card in incoming or []:
        if not isinstance(card, dict):
            continue
        nid = _card_note_id(card)
        if not nid or nid in seen:
            continue
        seen.add(nid)
        target.append(card)
        added += 1
    return added


def _build_playwright_cookies(cookies: dict) -> List[dict]:
    items = []
    for name, value in (cookies or {}).items():
        if not name or value is None:
            continue
        items.append({
            'name': str(name),
            'value': str(value),
            'domain': '.xiaohongshu.com',
            'path': '/',
        })
    return items


def fetch_all_profile_notes(
    profile_ref: str,
    cookies: dict,
    progress_callback: Optional[Callable[[int, int, bool], None]] = None,
    *,
    cancel_event=None,
) -> Tuple[str, List[dict]]:
    """Fetch all posted note cards for a Xiaohongshu creator profile.

    Strategy:
    1. Try lightweight SSR HTML first; if SSR explicitly confirms no more pages, return directly.
    2. Otherwise use headless Playwright (Edge -> Chrome) with saved cookies to scroll and
       intercept `/api/sns/web/v1/user_posted` API pages until exhausted.
    """
    ssr_author = ''
    ssr_cards: List[dict] = []
    ssr_has_more: Optional[bool] = None

    if cancel_event is not None and cancel_event.is_set():
        return '', []

    with suppress(Exception):
        ssr_author, ssr_cards, ssr_has_more = fetch_profile_ssr(profile_ref, cookies)

    if cancel_event is not None and cancel_event.is_set():
        return ssr_author, ssr_cards

    if ssr_cards and ssr_has_more is False:
        if progress_callback:
            progress_callback(len(ssr_cards), 1, False)
        return ssr_author, ssr_cards

    if sync_playwright is None:
        if ssr_cards:
            if progress_callback:
                progress_callback(len(ssr_cards), 1, False)
            return ssr_author, ssr_cards
        raise RuntimeError('缺少 Playwright 组件，无法翻页抓取小红书博主全部作品')

    author, cards = _scroll_profile_with_playwright(
        profile_ref, cookies, ssr_author, ssr_cards, progress_callback, cancel_event=cancel_event,
    )
    return author, cards


def _launch_headless_browser(playwright):
    last_err = None
    for channel in _BROWSER_CHANNELS:
        try:
            return playwright.chromium.launch(
                channel=channel,
                headless=True,
                timeout=12_000,
                args=['--disable-blink-features=AutomationControlled'],
            )
        except PlaywrightError as exc:
            last_err = exc
    raise RuntimeError(f'无法启动 Edge/Chrome 抓取小红书主页：{last_err}')


def _make_posted_response_handler(
    all_cards: List[dict],
    seen: set,
    state: Dict[str, object],
    progress_callback: Optional[Callable[[int, int, bool], None]],
):
    """Build a Playwright response listener for `/api/sns/web/v1/user_posted`."""
    def _on_response(response):
        if '/api/sns/web/v1/user_posted' not in (response.url or ''):
            return
        if response.status in (401, 403, 461, 471):
            state['auth_error'] = f'小红书安全校验拦截（HTTP {response.status}），触发风控或登录已失效'
            state['has_more'] = False
            return
        try:
            payload = response.json()
        except Exception:
            return
        if not isinstance(payload, dict):
            return
        if payload.get('code') in (-100, -101, 401):
            state['auth_error'] = '小红书登录可能已失效，请重新扫码登录'
            state['has_more'] = False
            return
        data = payload.get('data') or {}
        _merge_cards(all_cards, seen, data.get('notes') or [])
        state['page'] = int(state['page']) + 1
        state['has_more'] = bool(data.get('has_more', False))
        if progress_callback:
            progress_callback(len(all_cards), int(state['page']), bool(state['has_more']))

    return _on_response


def _seed_page_ssr_notes(
    page,
    all_cards: List[dict],
    seen: set,
    state: Dict[str, object],
    progress_callback: Optional[Callable[[int, int, bool], None]],
) -> None:
    """Read initial notes & author nickname from window.__INITIAL_STATE__ if present."""
    with suppress(Exception):
        initial_state = page.evaluate('() => window.__INITIAL_STATE__ || {}')
        if not isinstance(initial_state, dict):
            return
        nick, ssr_list, ssr_more = extract_profile_ssr_data(initial_state)
        if nick and not state['author']:
            state['author'] = nick
        if _merge_cards(all_cards, seen, ssr_list) > 0 and progress_callback:
            progress_callback(len(all_cards), max(1, int(state['page'])), bool(state['has_more']))
        if ssr_more is False and int(state['page']) <= 1:
            state['has_more'] = False


def _scroll_until_exhausted(
    page,
    all_cards: List[dict],
    state: Dict[str, object],
    cancel_event=None,
) -> None:
    """Scroll down smoothly until has_more becomes False, cancelled, or consecutive scrolls yield nothing."""
    idle_rounds = 0
    for _ in range(_MAX_SCROLL_ROUNDS):
        if state['auth_error'] or not state['has_more']:
            break
        if cancel_event is not None and cancel_event.is_set():
            break
        before = len(all_cards)
        page.evaluate('() => window.scrollTo(0, document.body.scrollHeight)')
        for _slice in range(6):
            if cancel_event is not None and cancel_event.is_set():
                return
            page.wait_for_timeout(200)
        if len(all_cards) > before:
            idle_rounds = 0
        else:
            idle_rounds += 1
            if idle_rounds >= _MAX_IDLE_ROUNDS:
                break


def _scroll_profile_with_playwright(
    profile_ref: str,
    cookies: dict,
    seed_author: str,
    seed_cards: List[dict],
    progress_callback: Optional[Callable[[int, int, bool], None]],
    *,
    cancel_event=None,
) -> Tuple[str, List[dict]]:
    user_id, xsec_token, xsec_source = decode_ref(profile_ref)
    profile_url = build_profile_url(user_id, xsec_token, xsec_source)
    all_cards: List[dict] = []
    seen = set()
    _merge_cards(all_cards, seen, seed_cards)
    state: Dict[str, object] = {
        'author': seed_author,
        'page': 1 if all_cards else 0,
        'has_more': True,
        'auth_error': '',
    }

    with sync_playwright() as playwright:
        browser = _launch_headless_browser(playwright)
        try:
            context = browser.new_context(
                viewport={'width': 1280, 'height': 900},
                locale='zh-CN',
                user_agent=DEFAULT_USER_AGENT,
            )
            pw_cookies = _build_playwright_cookies(cookies)
            if pw_cookies:
                context.add_cookies(pw_cookies)
            page = context.new_page()
            page.set_default_navigation_timeout(20_000)
            page.on('response', _make_posted_response_handler(all_cards, seen, state, progress_callback))
            page.goto(profile_url, wait_until='domcontentloaded')
            for _slice in range(9):
                if cancel_event is not None and cancel_event.is_set():
                    break
                page.wait_for_timeout(200)

            if '/login' in (page.url or '').lower() or 'captcha' in (page.url or '').lower():
                raise RuntimeError('小红书登录可能已失效或触发安全验证，请重新扫码登录')

            _seed_page_ssr_notes(page, all_cards, seen, state, progress_callback)
            _scroll_until_exhausted(page, all_cards, state, cancel_event=cancel_event)
        finally:
            with suppress(Exception):
                browser.close()

    if state['auth_error'] and not all_cards:
        raise RuntimeError(str(state['auth_error']))
    if progress_callback and all_cards:
        progress_callback(len(all_cards), max(1, int(state['page'])), False)
    return str(state['author'] or ''), all_cards
