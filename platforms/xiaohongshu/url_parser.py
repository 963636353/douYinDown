"""Xiaohongshu URL parsing, short-link expansion, and filename sanitization."""

import re
from typing import Optional, Tuple
from urllib.parse import parse_qs, quote, unquote, urlparse

import requests

from core.filename_util import sanitize_filename as _sanitize_filename

DEFAULT_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/128.0.0.0 Safari/537.36'
)

_NOTE_PATTERNS = (
    re.compile(r'/explore/([0-9a-fA-F]{24})(?:[/?#]|$)'),
    re.compile(r'/discovery/item/([0-9a-fA-F]{24})(?:[/?#]|$)'),
    re.compile(r'/user/profile/[0-9a-fA-F]{24}/([0-9a-fA-F]{24})(?:[/?#]|$)'),
)
_PROFILE_PATTERN = re.compile(r'/user/profile/([0-9a-fA-F]{24})(?:[/?#]|$)')
_XHS_HOST_SUFFIXES = ('xiaohongshu.com', 'xhslink.com')


def is_xhs_url(url: str) -> bool:
    host = (urlparse(url or '').netloc or '').lower()
    return any(host == suffix or host.endswith('.' + suffix) for suffix in _XHS_HOST_SUFFIXES)


def sanitize_filename(title: str, max_len: int = 80) -> str:
    """Strip filesystem-unsafe characters and normalize whitespace."""
    return _sanitize_filename(
        title,
        max_len=max_len,
        replace_with=' ',
        strip_chars=' .',
        default='xiaohongshu_note',
        trim_truncated=True,
    )


def encode_ref(item_id: str, xsec_token: str = '', xsec_source: str = '') -> str:
    """Pack a note/profile ID together with optional xsec_token & xsec_source."""
    if not item_id:
        return ''
    parts = [item_id]
    if xsec_token:
        parts.append(f'xsec_token={quote(xsec_token, safe="")}')
    if xsec_source:
        parts.append(f'xsec_source={quote(xsec_source, safe="")}')
    return '|'.join(parts)


def decode_ref(ref: str) -> Tuple[str, str, str]:
    """Unpack encode_ref() string back into (item_id, xsec_token, xsec_source)."""
    raw = (ref or '').strip()
    if not raw:
        return '', '', ''
    parts = raw.split('|')
    item_id = parts[0].strip()
    xsec_token = ''
    xsec_source = ''
    for seg in parts[1:]:
        if seg.startswith('xsec_token='):
            xsec_token = unquote(seg.split('=', 1)[1])
        elif seg.startswith('xsec_source='):
            xsec_source = unquote(seg.split('=', 1)[1])
    return item_id, xsec_token, xsec_source


def _extract_xsec_params(url: str) -> Tuple[str, str]:
    qs = parse_qs(urlparse(url or '').query)
    token = (qs.get('xsec_token') or [''])[0].strip()
    source = (qs.get('xsec_source') or [''])[0].strip()
    return token, source


def extract_note_ref(url: str) -> Optional[str]:
    """Extract note ID (plus xsec_token/xsec_source if present) from a Xiaohongshu URL."""
    if not url or not is_xhs_url(url):
        return None
    parsed = urlparse(url)
    path = parsed.path or ''
    for pattern in _NOTE_PATTERNS:
        match = pattern.search(path)
        if match:
            note_id = match.group(1)
            token, source = _extract_xsec_params(url)
            return encode_ref(note_id, token, source)
    return None


def extract_profile_ref(url: str) -> Optional[str]:
    """Extract creator profile ID (excluding single-note profile URLs)."""
    if not url or not is_xhs_url(url):
        return None
    if extract_note_ref(url):
        return None
    parsed = urlparse(url)
    match = _PROFILE_PATTERN.search(parsed.path or '')
    if not match:
        return None
    uid = match.group(1)
    token, source = _extract_xsec_params(url)
    return encode_ref(uid, token, source)


def build_note_url(note_id: str, xsec_token: str = '', xsec_source: str = '') -> str:
    base = f'https://www.xiaohongshu.com/explore/{note_id}'
    params = []
    if xsec_token:
        params.append(f'xsec_token={quote(xsec_token, safe="")}')
        params.append(f'xsec_source={quote(xsec_source or "pc_feed", safe="")}')
    return f'{base}?{"&".join(params)}' if params else base


def build_profile_url(user_id: str, xsec_token: str = '', xsec_source: str = '') -> str:
    base = f'https://www.xiaohongshu.com/user/profile/{user_id}'
    params = []
    if xsec_token:
        params.append(f'xsec_token={quote(xsec_token, safe="")}')
        if xsec_source:
            params.append(f'xsec_source={quote(xsec_source, safe="")}')
    return f'{base}?{"&".join(params)}' if params else base


def resolve_short_url(url: str, raise_on_error: bool = False) -> Optional[str]:
    """Expand xhslink.com short links while preserving redirect query parameters."""
    if not url:
        return url
    host = (urlparse(url).netloc or '').lower()
    if 'xhslink.com' not in host:
        return url
    headers = {
        'User-Agent': DEFAULT_USER_AGENT,
        'Accept-Language': 'zh-CN,zh;q=0.9',
    }
    try:
        resp = requests.get(url, headers=headers, allow_redirects=True, timeout=15)
        return resp.url or url
    except Exception as exc:
        if raise_on_error:
            raise RuntimeError(f'小红书短链展开失败: {exc}') from exc
        return url
