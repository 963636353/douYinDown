import re
import requests
from urllib.parse import parse_qs, unquote, urlparse

from core.filename_util import sanitize_filename as _sanitize_filename
from core.url_extractor import extract_urls


_DEFAULT_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/128.0.0.0 Safari/537.36'
)

_COLLECTION_PATH_RE = re.compile(
    r'(?:douyin|iesdouyin)\.com/(?:collection|(?:share/)?(?:mix|playlet|series)/detail)/(\d+)'
)
_AWEME_PATH_RE = re.compile(
    r'(?:douyin|iesdouyin)\.com/(?:share/)?(?:video|note|slides)/(\d+)'
)
_MODAL_ID_RE = re.compile(r'[?&]modal_id=(\d+)')
_PROFILE_PATH_RE = re.compile(r'(?:douyin|iesdouyin)\.com/(?:share/)?user/([^/?#]+)')


def _normalize_input_url(url: str) -> str:
    extracted = extract_urls(url)
    if extracted:
        return extracted[0]
    return (url or '').strip().strip('"\'')


def _resolve_short_url(url: str, raise_on_error: bool = False):
    """Resolve a v.douyin.com short URL to its canonical form."""
    url = _normalize_input_url(url)
    if 'v.douyin.com' in url:
        try:
            r = requests.get(
                url,
                allow_redirects=True,
                timeout=10,
                headers={'User-Agent': _DEFAULT_USER_AGENT},
            )
            return r.url
        except Exception as exc:
            if raise_on_error:
                raise ConnectionError(f'短链展开失败: {exc}') from exc
    return url


def extract_mix_id(url: str):
    """Extract numeric collection/mix/playlet ID from a Douyin collection URL."""
    url = _resolve_short_url(url)
    m = _COLLECTION_PATH_RE.search(url)
    if m:
        return m.group(1)

    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    for key in ('mix_id', 'collection_id', 'series_id', 'playlet_id'):
        values = query.get(key)
        if values and values[0].isdigit():
            return values[0]
    return None


def extract_aweme_id(url: str):
    """Extract numeric video/note/slides ID from a Douyin or iesdouyin share URL."""
    url = _resolve_short_url(url)
    if _COLLECTION_PATH_RE.search(url):
        return None
    m = _AWEME_PATH_RE.search(url)
    if m:
        return m.group(1)
    # modal_id query param (/jingxuan?modal_id=xxx, /user/self?...&modal_id=xxx, /user/<id>?modal_id=xxx)
    m = _MODAL_ID_RE.search(url)
    if m:
        return m.group(1)
    if _PROFILE_PATH_RE.search(url):
        return None
    return None


def extract_sec_user_id(url: str):
    """Extract sec_user_id from a Douyin creator homepage URL."""
    url = _resolve_short_url(url)
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    for key in ('sec_uid', 'sec_user_id'):
        values = query.get(key)
        if values and values[0]:
            return unquote(values[0])

    m = _PROFILE_PATH_RE.search(url)
    if m:
        sec_user_id = unquote(m.group(1))
        return sec_user_id if sec_user_id != 'self' else None

    return None


def sanitize_filename(name: str) -> str:
    """Strip filesystem-unsafe characters and truncate."""
    return _sanitize_filename(
        name,
        max_len=80,
        replace_with='_',
        strip_chars='',
        default='untitled',
        trim_truncated=False,
    )


def resolve_short_url(url: str, raise_on_error: bool = False):
    """Follow short URL redirect to get canonical URL. Public alias."""
    return _resolve_short_url(url, raise_on_error=raise_on_error)
