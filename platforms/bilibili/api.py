"""Bilibili HTTP & WBI API client helpers."""

from typing import Dict, Optional
import requests

from platforms.bilibili.wbi import fetch_wbi_keys, sign_wbi_params

DEFAULT_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
)

VIDEO_VIEW_URL = 'https://api.bilibili.com/x/web-interface/view'
VIDEO_PLAYURL_URL = 'https://api.bilibili.com/x/player/wbi/playurl'
BANGUMI_SEASON_URL = 'https://api.bilibili.com/pgc/view/web/season'
BANGUMI_PLAYURL_URL = 'https://api.bilibili.com/pgc/player/web/playurl'
SPACE_SEARCH_URL = 'https://api.bilibili.com/x/space/wbi/arc/search'
SEASON_ARCHIVES_URL = 'https://api.bilibili.com/x/polymer/web-space/seasons_archives_list'
SERIES_ARCHIVES_URL = 'https://api.bilibili.com/x/series/archives'
FAVLIST_URL = 'https://api.bilibili.com/x/v3/fav/resource/list'


def build_headers(cookies: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    headers = {
        'User-Agent': DEFAULT_USER_AGENT,
        'Referer': 'https://www.bilibili.com/',
        'Origin': 'https://www.bilibili.com',
    }
    if cookies:
        headers['Cookie'] = '; '.join(f'{k}={v}' for k, v in cookies.items() if v)
    return headers


def create_session(cookies: Optional[Dict[str, str]] = None) -> requests.Session:
    session = requests.Session()
    session.headers.update({
        'User-Agent': DEFAULT_USER_AGENT,
        'Referer': 'https://www.bilibili.com/',
        'Origin': 'https://www.bilibili.com',
    })
    for name, value in (cookies or {}).items():
        if value:
            session.cookies.set(name, str(value), domain='.bilibili.com', path='/')
    return session


def _raise_for_bili_code(code: int, message: str, context: str) -> None:
    if code == 0:
        return
    if code == -101:
        raise RuntimeError(f'{context}失败：B站登录可能已失效（-101），请重新扫码登录')
    if code in (-404, 62002, 62004, 62012):
        raise RuntimeError(f'{context}失败：视频不存在、已删除或仅作者可见（{code}: {message}）')
    if code == -403:
        raise RuntimeError(f'{context}失败：无权访问该内容，可能需要大会员或登录对应账号（-403）')
    if code in (-352, -412, -799):
        raise RuntimeError(f'{context}失败：触发B站风控或请求过于频繁（{code}），请稍后重试或重新登录')
    raise RuntimeError(f'{context}失败（{code}）: {message or "未知错误"}')


def _get_json(session: requests.Session, url: str, params: dict, context: str) -> dict:
    resp = session.get(url, params=params, timeout=20)
    if resp.status_code == 412:
        raise RuntimeError(f'{context}失败：412 风控拦截，请重新扫码登录或稍后再试')
    resp.raise_for_status()
    payload = resp.json()
    _raise_for_bili_code(payload.get('code', -1), payload.get('message', ''), context)
    return payload.get('data') or payload.get('result') or {}


def _get_wbi_json(session: requests.Session, url: str, params: dict, context: str) -> dict:
    img_key, sub_key = fetch_wbi_keys(session)
    signed = sign_wbi_params(params, img_key, sub_key)
    return _get_json(session, url, signed, context)


def fetch_video_view(session: requests.Session, video_id: str) -> dict:
    """Fetch video metadata (title, pages, ugc_season) by BV or av ID."""
    token = (video_id or '').strip()
    if token.lower().startswith('av'):
        params = {'aid': token[2:]}
    else:
        params = {'bvid': token}
    return _get_json(session, VIDEO_VIEW_URL, params, '获取视频详情')


def fetch_video_playurl(
    session: requests.Session,
    *,
    bvid: str = '',
    aid: str = '',
    cid: int,
    qn: int = 120,
    dash: bool = True,
) -> dict:
    """Fetch playable DASH (or fallback MP4) stream URLs for a UGC video."""
    params = {
        'cid': int(cid),
        'qn': qn,
        'fnver': 0,
        'fnval': 4048 if dash else 1,
        'fourk': 1,
    }
    if bvid:
        params['bvid'] = bvid
    elif aid:
        params['avid'] = aid
    return _get_wbi_json(session, VIDEO_PLAYURL_URL, params, '获取视频播放地址')


def fetch_bangumi_season(session: requests.Session, *, ep_id: str = '', season_id: str = '') -> dict:
    """Fetch bangumi/movie/documentary season metadata and episode list."""
    params = {}
    if ep_id:
        params['ep_id'] = ep_id.lower().lstrip('ep')
    elif season_id:
        params['season_id'] = season_id.lower().lstrip('ss')
    return _get_json(session, BANGUMI_SEASON_URL, params, '获取番剧详情')


def fetch_bangumi_playurl(
    session: requests.Session,
    *,
    ep_id: int,
    cid: int,
    qn: int = 120,
    dash: bool = True,
) -> dict:
    """Fetch playable DASH/MP4 stream URLs for a bangumi episode."""
    params = {
        'ep_id': int(ep_id),
        'cid': int(cid),
        'qn': qn,
        'fnver': 0,
        'fnval': 4048 if dash else 1,
        'fourk': 1,
    }
    return _get_json(session, BANGUMI_PLAYURL_URL, params, '获取番剧播放地址')


def fetch_space_videos_page(session: requests.Session, mid: str, page: int = 1, page_size: int = 30) -> dict:
    """Fetch one page of uploaded videos from a creator's space (WBI-signed)."""
    params = {
        'mid': str(mid),
        'ps': page_size,
        'pn': page,
        'tid': 0,
        'order': 'pubdate',
    }
    return _get_wbi_json(session, SPACE_SEARCH_URL, params, '获取UP主投稿列表')


def fetch_season_archives(session: requests.Session, mid: str, season_id: str, page: int = 1, page_size: int = 30) -> dict:
    params = {
        'mid': str(mid),
        'season_id': str(season_id),
        'sort_reverse': 'false',
        'page_num': page,
        'page_size': page_size,
    }
    return _get_json(session, SEASON_ARCHIVES_URL, params, '获取合集视频列表')


def fetch_series_archives(session: requests.Session, mid: str, series_id: str, page: int = 1, page_size: int = 30) -> dict:
    params = {
        'mid': str(mid),
        'series_id': str(series_id),
        'only_normal': 'true',
        'sort': 'asc',
        'pn': page,
        'ps': page_size,
    }
    return _get_json(session, SERIES_ARCHIVES_URL, params, '获取系列视频列表')


def fetch_favlist_page(session: requests.Session, media_id: str, page: int = 1, page_size: int = 20) -> dict:
    params = {
        'media_id': str(media_id),
        'pn': page,
        'ps': page_size,
        'platform': 'web',
    }
    return _get_json(session, FAVLIST_URL, params, '获取收藏夹列表')
