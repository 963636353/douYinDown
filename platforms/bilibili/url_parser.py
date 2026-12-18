"""Bilibili URL recognition, short-link resolution, and filename sanitization."""

import re
from typing import Optional
from urllib.parse import parse_qs, urlparse

import requests

from core.filename_util import sanitize_filename as _sanitize_filename

_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
)

_BV_RE = re.compile(r'\b(BV[0-9A-Za-z]{10})\b')
_AV_RE = re.compile(r'(?:/video/|\b)(av\d+)\b', re.IGNORECASE)
_EP_RE = re.compile(r'/bangumi/play/(ep\d+)', re.IGNORECASE)
_SS_RE = re.compile(r'/bangumi/play/(ss\d+)', re.IGNORECASE)
_SPACE_RE = re.compile(r'space\.bilibili\.com/(\d+)', re.IGNORECASE)
_SHORT_HOSTS = ('b23.tv', 'bili2233.cn', 'acg.tv')


def normalize_input_url(text: str) -> str:
    """Convert bare BV/av IDs into canonical Bilibili video URLs if applicable."""
    cleaned = (text or '').strip()
    if not cleaned:
        return ''
    if re.fullmatch(r'BV[0-9A-Za-z]{10}', cleaned):
        return f'https://www.bilibili.com/video/{cleaned}'
    if re.fullmatch(r'av\d+', cleaned, re.IGNORECASE):
        return f'https://www.bilibili.com/video/{cleaned.lower()}'
    return cleaned


def resolve_short_url(url: str, *, raise_on_error: bool = False) -> str:
    """Expand b23.tv / bili2233.cn short URLs to canonical Bilibili URLs."""
    url = normalize_input_url(url)
    host = (urlparse(url).netloc or '').lower()
    if not any(h in host for h in _SHORT_HOSTS):
        return url

    try:
        resp = requests.get(
            url,
            headers={'User-Agent': _USER_AGENT},
            allow_redirects=True,
            timeout=15,
        )
        return resp.url or url
    except Exception as exc:
        if raise_on_error:
            raise ConnectionError(f'短链展开失败: {exc}') from exc
        return url


def extract_page_number(url: str) -> Optional[int]:
    """Extract explicit 1-based ?p=N parameter from a Bilibili video URL."""
    qs = parse_qs(urlparse(url or '').query)
    values = qs.get('p') or []
    for raw in values:
        if raw.isdigit() and int(raw) >= 1:
            return int(raw)
    return None


def extract_video_id(url: str) -> Optional[str]:
    """Extract video/episode token: 'BV...', 'av...', 'BV...#p=2', or 'ep...'."""
    if not url:
        return None
    normalized = normalize_input_url(url)
    parsed = urlparse(normalized)
    host = (parsed.netloc or '').lower()
    if host and 'bilibili.com' not in host:
        return None

    ep_match = _EP_RE.search(parsed.path or '')
    if ep_match:
        return ep_match.group(1).lower()

    bv_match = _BV_RE.search(normalized)
    if bv_match:
        page_num = extract_page_number(normalized)
        bvid = bv_match.group(1)
        return f'{bvid}#p={page_num}' if page_num else bvid

    av_match = _AV_RE.search(normalized)
    if av_match:
        page_num = extract_page_number(normalized)
        aid = av_match.group(1).lower()
        return f'{aid}#p={page_num}' if page_num else aid

    return None


def extract_collection_id(url: str) -> Optional[str]:
    """Extract Bilibili collection/season/series/favlist/bangumi-season token."""
    if not url:
        return None
    parsed = urlparse(url)
    host = (parsed.netloc or '').lower()
    if 'bilibili.com' not in host:
        return None

    path = parsed.path or ''
    qs = parse_qs(parsed.query)

    ss_match = _SS_RE.search(path)
    if ss_match:
        return f'bangumi:{ss_match.group(1).lower()}'

    ml_match = re.search(r'/(?:medialist/detail|list)/ml(\d+)', path, re.IGNORECASE)
    if ml_match:
        return f'favlist:{ml_match.group(1)}'

    if '/favlist' in path.lower():
        fids = qs.get('fid') or []
        if fids and fids[0].isdigit():
            return f'favlist:{fids[0]}'

    space_match = _SPACE_RE.search(url)
    mid = space_match.group(1) if space_match else ''

    lists_match = re.search(r'/lists/(\d+)', path, re.IGNORECASE)
    if lists_match and mid:
        kind = (qs.get('type') or ['season'])[0].lower()
        prefix = 'series' if kind == 'series' else 'season'
        return f'{prefix}:{mid}:{lists_match.group(1)}'

    if '/channel/collectiondetail' in path.lower() and mid:
        sids = qs.get('sid') or []
        if sids and sids[0].isdigit():
            return f'season:{mid}:{sids[0]}'

    if '/channel/seriesdetail' in path.lower() and mid:
        sids = qs.get('sid') or []
        if sids and sids[0].isdigit():
            return f'series:{mid}:{sids[0]}'

    list_page = re.search(r'/list/(\d+)', path, re.IGNORECASE)
    if list_page:
        sids = qs.get('sid') or []
        if sids and sids[0].isdigit():
            return f'season:{list_page.group(1)}:{sids[0]}'

    return None


def extract_profile_id(url: str) -> Optional[str]:
    """Extract UP creator mid from space.bilibili.com/<mid> homepage URLs."""
    if not url or extract_collection_id(url):
        return None
    match = _SPACE_RE.search(url)
    return match.group(1) if match else None


def sanitize_filename(title: str) -> str:
    """Strip filesystem-unsafe characters and limit filename length."""
    return _sanitize_filename(
        title,
        max_len=80,
        replace_with='_',
        strip_chars=' ._',
        default='bilibili_video',
        trim_truncated=True,
    )
