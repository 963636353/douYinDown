"""Bilibili WBI request signing (img_key / sub_key -> w_rid + wts)."""

import hashlib
import threading
import time
from typing import Dict, Tuple
from urllib.parse import urlencode

_MIXIN_KEY_ENC_TAB = (
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
)
_FILTER_CHARS = "!'()*"
_CACHE_TTL_SECONDS = 3600

_cache_lock = threading.Lock()
_cached_keys: Tuple[str, str, float] = ('', '', 0.0)


def get_mixin_key(raw_key: str) -> str:
    """Apply Bilibili's 64-byte permutation table and keep the first 32 chars."""
    return ''.join(raw_key[i] for i in _MIXIN_KEY_ENC_TAB if i < len(raw_key))[:32]


def extract_key_from_url(url: str) -> str:
    """Extract stem key from wbi_img img_url or sub_url."""
    if not url:
        return ''
    filename = url.rsplit('/', 1)[-1]
    return filename.split('.', 1)[0]


def sign_wbi_params(params: Dict[str, object], img_key: str, sub_key: str, *, wts: int = None) -> Dict[str, str]:
    """Return a new dict containing sorted, sanitized params plus wts and w_rid."""
    mixin_key = get_mixin_key(img_key + sub_key)
    curr_time = int(time.time()) if wts is None else int(wts)
    clean_params = {k: v for k, v in params.items() if v is not None}
    clean_params['wts'] = curr_time

    sorted_items = {}
    for key in sorted(clean_params.keys()):
        val = ''.join(ch for ch in str(clean_params[key]) if ch not in _FILTER_CHARS)
        sorted_items[key] = val

    query = urlencode(sorted_items)
    w_rid = hashlib.md5((query + mixin_key).encode('utf-8')).hexdigest()
    sorted_items['w_rid'] = w_rid
    return sorted_items


def fetch_wbi_keys(session, *, force_refresh: bool = False) -> Tuple[str, str]:
    """Fetch and cache WBI img_key & sub_key from /x/web-interface/nav."""
    global _cached_keys
    now = time.monotonic()
    with _cache_lock:
        img_k, sub_k, fetched_at = _cached_keys
        if not force_refresh and img_k and sub_k and (now - fetched_at) < _CACHE_TTL_SECONDS:
            return img_k, sub_k

    resp = session.get('https://api.bilibili.com/x/web-interface/nav', timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    wbi_img = (payload.get('data') or {}).get('wbi_img') or {}
    img_key = extract_key_from_url(wbi_img.get('img_url', ''))
    sub_key = extract_key_from_url(wbi_img.get('sub_url', ''))
    if not img_key or not sub_key:
        raise RuntimeError('获取 B站 WBI 签名密钥失败，请检查网络或重新登录')

    with _cache_lock:
        _cached_keys = (img_key, sub_key, time.monotonic())
    return img_key, sub_key


def clear_wbi_cache() -> None:
    """Reset cached WBI keys (e.g. after re-login or in tests)."""
    global _cached_keys
    with _cache_lock:
        _cached_keys = ('', '', 0.0)
