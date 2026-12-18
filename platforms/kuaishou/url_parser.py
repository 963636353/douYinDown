"""Kuaishou URL recognition, short-link resolution, and filename sanitization."""

import re
from typing import Optional
from urllib.parse import parse_qs, urlparse

import requests

from core.filename_util import sanitize_filename as _sanitize_filename

_DEFAULT_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/128.0.0.0 Safari/537.36'
)

_KUAISHOU_DOMAINS = (
    'kuaishou.com',
    'chenzhongtech.com',
    'kuaishouapp.com',
    'gifshow.com',
)

_SHORT_HOST_PREFIXES = (
    'v.kuaishou.com',
    'v.m.chenzhongtech.com',
    'c.kuaishou.com',
)

_SHORT_PATH_RE = re.compile(r'^/f/[A-Za-z0-9_-]+', re.IGNORECASE)
_COLLECTION_PATH_RE = re.compile(
    r'/(?:collection|serial|profile/[^/?#]+/collection)/([A-Za-z0-9_-]+)',
    re.IGNORECASE,
)
_VIDEO_PATH_RE = re.compile(
    r'/(?:short-video|fw/photo|video)/([A-Za-z0-9_-]+)',
    re.IGNORECASE,
)
_USER_PHOTO_PATH_RE = re.compile(
    r'/photo/[^/?#]+/([A-Za-z0-9_-]+)',
    re.IGNORECASE,
)
_PROFILE_PATH_RE = re.compile(
    r'/(?:profile|fw/user|u)/([A-Za-z0-9_-]+)',
    re.IGNORECASE,
)


def is_kuaishou_url(url: str) -> bool:
    """Return True when the URL belongs to any known Kuaishou host."""
    host = (urlparse((url or '').strip()).netloc or '').lower()
    return any(host == d or host.endswith('.' + d) for d in _KUAISHOU_DOMAINS)


def is_short_url(url: str) -> bool:
    """Return True for Kuaishou share short URLs that need redirect resolution."""
    parsed = urlparse((url or '').strip())
    host = (parsed.netloc or '').lower()
    if any(host == h or host.endswith('.' + h) for h in _SHORT_HOST_PREFIXES):
        return True
    if is_kuaishou_url(url) and _SHORT_PATH_RE.match(parsed.path or ''):
        return True
    return False


def resolve_short_url(url: str, *, raise_on_error: bool = False) -> Optional[str]:
    """Resolve Kuaishou share short links by following HTTP redirects."""
    raw = (url or '').strip()
    if not raw:
        return None
    if not is_short_url(raw):
        return raw

    headers = {'User-Agent': _DEFAULT_USER_AGENT}
    try:
        resp = requests.get(raw, headers=headers, allow_redirects=True, timeout=12)
        final_url = (resp.url or '').strip()
        return final_url or raw
    except Exception as exc:
        if raise_on_error:
            raise RuntimeError(f'短链展开失败: {exc}') from exc
        return raw


def _query_param(url: str, *keys: str) -> Optional[str]:
    query = parse_qs(urlparse(url).query)
    for key in keys:
        values = query.get(key)
        if values and values[0].strip():
            return values[0].strip()
    return None


def extract_collection_id(url: str) -> Optional[str]:
    """Extract a Kuaishou collection/serial ID from a supported URL."""
    target = (url or '').strip()
    if not is_kuaishou_url(target):
        return None
    if is_short_url(target):
        return None

    parsed = urlparse(target)
    match = _COLLECTION_PATH_RE.search(parsed.path or '')
    if match:
        return match.group(1)
    cid = _query_param(target, 'collectionId', 'serialId', 'collection_id')
    if cid:
        return cid
    return None


def extract_video_id(url: str) -> Optional[str]:
    """Extract a Kuaishou photoId (video or atlas note) from a supported URL."""
    target = (url or '').strip()
    if not is_kuaishou_url(target):
        return None
    if is_short_url(target):
        return None

    parsed = urlparse(target)
    path = parsed.path or ''
    for pattern in (_VIDEO_PATH_RE, _USER_PHOTO_PATH_RE):
        match = pattern.search(path)
        if match:
            return match.group(1)

    photo_id = _query_param(target, 'photoId', 'photo_id', 'fid')
    if photo_id:
        return photo_id
    return None


def extract_profile_id(url: str) -> Optional[str]:
    """Extract a Kuaishou creator userId from a homepage URL."""
    target = (url or '').strip()
    if not is_kuaishou_url(target):
        return None
    if is_short_url(target):
        return None
    if extract_collection_id(target) or extract_video_id(target):
        return None

    parsed = urlparse(target)
    match = _PROFILE_PATH_RE.search(parsed.path or '')
    if match:
        return match.group(1)
    uid = _query_param(target, 'userId', 'principalId', 'user_id')
    if uid:
        return uid
    return None


def sanitize_filename(title: str) -> str:
    """Clean filesystem-unsafe characters from a Kuaishou work title."""
    return _sanitize_filename(
        title,
        max_len=80,
        replace_with='_',
        strip_chars=' ._',
        default='kuaishou_work',
        trim_truncated=False,
    )
