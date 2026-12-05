import re
import requests
from urllib.parse import parse_qs, unquote, urlparse

from core.url_extractor import extract_urls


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
            r = requests.get(url, allow_redirects=True, timeout=10,
                             headers={'User-Agent': 'Mozilla/5.0'})
            return r.url
        except Exception as exc:
            if raise_on_error:
                raise ConnectionError(f'短链展开失败: {exc}') from exc
    return url


_COLLECTION_PATH_RE = re.compile(
    r'(?:douyin|iesdouyin)\.com/(?:collection|(?:share/)?(?:mix|playlet|series)/detail)/(\d+)'
)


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
    """Extract numeric video/note ID from a Douyin share URL."""
    url = _resolve_short_url(url)
    if _COLLECTION_PATH_RE.search(url):
        return None
    m = re.search(r'douyin\.com/(?:video|note)/(\d+)', url)
    if m:
        return m.group(1)
    # modal_id query param (/jingxuan?modal_id=xxx, /user/self?...&modal_id=xxx, /user/<id>?modal_id=xxx)
    m = re.search(r'[?&]modal_id=(\d+)', url)
    if m:
        return m.group(1)
    if re.search(r'(?:douyin|iesdouyin)\.com/(?:share/)?user/', url):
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

    m = re.search(r'(?:douyin|iesdouyin)\.com/(?:share/)?user/([^/?#]+)', url)
    if m:
        sec_user_id = unquote(m.group(1))
        return sec_user_id if sec_user_id != 'self' else None

    return None


def sanitize_filename(name: str) -> str:
    """Strip filesystem-unsafe characters and truncate."""
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name[:80] or 'untitled'


def resolve_short_url(url: str, raise_on_error: bool = False):
    """Follow short URL redirect to get canonical URL. Public alias."""
    return _resolve_short_url(url, raise_on_error=raise_on_error)
