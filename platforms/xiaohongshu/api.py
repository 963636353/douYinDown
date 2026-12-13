"""HTTP client for Xiaohongshu note detail pages and SSR profile inspection."""

from typing import List, Optional, Tuple

import requests

from platforms.xiaohongshu.note_parser import (
    extract_initial_state,
    extract_note_dict,
    extract_profile_ssr_data,
)
from platforms.xiaohongshu.url_parser import (
    DEFAULT_USER_AGENT,
    build_note_url,
    build_profile_url,
    decode_ref,
)

_RISK_MARKERS = (
    '安全限制',
    '访问频次异常',
    '请完成安全验证',
    'captcha',
    'website-login/captcha',
)
_UNAVAILABLE_MARKERS = (
    '当前笔记暂时无法浏览',
    '你访问的页面不见了',
    '笔记不存在',
    '该笔记已删除',
)


def build_cookie_header(cookies: dict) -> str:
    if not cookies:
        return ''
    return '; '.join(f'{k}={v}' for k, v in cookies.items() if k and v is not None)


def build_request_headers(cookies: dict, referer: str = 'https://www.xiaohongshu.com/') -> dict:
    headers = {
        'User-Agent': DEFAULT_USER_AGENT,
        'Referer': referer,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    }
    cookie_str = build_cookie_header(cookies)
    if cookie_str:
        headers['Cookie'] = cookie_str
    return headers


def fetch_note_page_html(
    note_id: str,
    cookies: dict,
    xsec_token: str = '',
    xsec_source: str = '',
) -> str:
    """Fetch a Xiaohongshu note page HTML with user cookies."""
    url = build_note_url(note_id, xsec_token, xsec_source)
    headers = build_request_headers(cookies)
    resp = requests.get(url, headers=headers, timeout=20, allow_redirects=True)
    if resp.status_code in (401, 403, 461, 471):
        raise RuntimeError(f'小红书安全校验拦截（HTTP {resp.status_code}），触发风控或登录已失效')
    if resp.status_code != 200:
        raise RuntimeError(f'小红书笔记页面请求失败：HTTP {resp.status_code}')

    final_url = (resp.url or '').lower()
    html = resp.text or ''
    if '/login' in final_url or 'website-login/captcha' in final_url:
        raise RuntimeError('小红书登录可能已失效或触发安全验证，请重新扫码登录')
    if any(marker in html for marker in _RISK_MARKERS):
        raise RuntimeError('小红书触发安全验证风控，请重新扫码登录或稍后再试')
    if any(marker in html for marker in _UNAVAILABLE_MARKERS):
        if not xsec_token:
            raise RuntimeError(
                '作品不可访问：当前链接缺少 xsec_token 访问凭证，或笔记已删除/私密'
            )
        raise RuntimeError('作品不可访问：该笔记可能已删除、设为私密或链接凭证已过期')
    return html


def fetch_note_dict(note_ref: str, cookies: dict) -> dict:
    """Fetch and extract the full note dictionary from a note ref (note_id + optional xsec_token)."""
    note_id, xsec_token, xsec_source = decode_ref(note_ref)
    if not note_id:
        raise RuntimeError('无效的小红书笔记编号')
    html = fetch_note_page_html(note_id, cookies, xsec_token, xsec_source)
    state = extract_initial_state(html)
    note = extract_note_dict(state, note_id=note_id)
    if not note:
        if not xsec_token:
            raise RuntimeError(
                '作品不可访问：未提取到笔记内容，请从小红书 App 分享复制完整链接（包含 xsec_token）'
            )
        raise RuntimeError('小红书登录可能已失效或笔记内容返回为空，请重新扫码登录')
    return note


def fetch_profile_ssr(profile_ref: str, cookies: dict) -> Tuple[str, List[dict], Optional[bool]]:
    """Lightweight SSR fetch of a creator profile page."""
    user_id, xsec_token, xsec_source = decode_ref(profile_ref)
    if not user_id:
        raise RuntimeError('无效的小红书博主主页编号')
    url = build_profile_url(user_id, xsec_token, xsec_source)
    headers = build_request_headers(cookies)
    resp = requests.get(url, headers=headers, timeout=20, allow_redirects=True)
    if resp.status_code in (401, 403, 461, 471):
        raise RuntimeError(f'小红书安全校验拦截（HTTP {resp.status_code}），触发风控或登录已失效')
    if resp.status_code != 200:
        raise RuntimeError(f'小红书博主主页请求失败：HTTP {resp.status_code}')
    if '/login' in (resp.url or '').lower():
        raise RuntimeError('小红书登录可能已失效，请重新扫码登录')
    state = extract_initial_state(resp.text or '')
    return extract_profile_ssr_data(state)
