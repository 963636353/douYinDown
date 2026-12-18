"""Kuaishou platform adapter implementing BasePlatform."""

from typing import Callable, List, Optional

from core.base_platform import BasePlatform, CollectionInfo, VideoInfo
from platforms.kuaishou.api import (
    KUAISHOU_HOME_URL,
    KUAISHOU_USER_AGENT,
    KuaishouApiError,
    fetch_collection_photos,
    fetch_page_html,
    fetch_profile_photos,
    fetch_video_detail,
)
from platforms.kuaishou.photo_parser import (
    parse_apollo_video_info,
    parse_photo_to_video_info,
)
from platforms.kuaishou.url_parser import (
    extract_collection_id,
    extract_profile_id,
    extract_video_id,
    resolve_short_url,
    sanitize_filename,
)

_SESSION_COOKIE_NAMES = ['kuaishou.server.web_st', 'kuaishou.server.web_ph', 'passToken']
_MAX_PROFILE_PAGES = 120
_MAX_COLLECTION_PAGES = 60


def _is_cancelled(cancel_event) -> bool:
    return bool(cancel_event is not None and cancel_event.is_set())


class KuaishouPlatform(BasePlatform):
    """Kuaishou video, atlas photo, collection & creator profile downloader."""

    @property
    def name(self) -> str:
        return 'kuaishou'

    @property
    def display_name(self) -> str:
        return '快手'

    @property
    def cookie_domain(self) -> str:
        return '.kuaishou.com'

    @property
    def login_url(self) -> str:
        return KUAISHOU_HOME_URL

    @property
    def session_cookie_names(self) -> list:
        return list(_SESSION_COOKIE_NAMES)

    def is_browser_logged_in(self, page, cookies: list, initial_cookies: dict) -> bool:
        """Ignore guest did/didv cookies and confirm real authenticated session tokens."""
        cookie_map = {
            c.get('name', ''): str(c.get('value') or '').strip()
            for c in (cookies or [])
            if isinstance(c, dict)
        }
        has_token = any(cookie_map.get(name) for name in _SESSION_COOKIE_NAMES)
        if not has_token:
            return False

        # Ensure at least one auth token was newly issued or paired with a non-empty userId.
        if cookie_map.get('userId') and cookie_map.get('userId') != '0':
            return True
        for name in _SESSION_COOKIE_NAMES:
            val = cookie_map.get(name)
            if val and val != str((initial_cookies or {}).get(name) or '').strip():
                return True
        return False


    def extract_video_id(self, url: str) -> Optional[str]:
        return extract_video_id(url)

    def extract_profile_id(self, url: str) -> Optional[str]:
        return extract_profile_id(url)

    def extract_collection_id(self, url: str) -> Optional[str]:
        return extract_collection_id(url)

    def sanitize_filename(self, title: str) -> str:
        return sanitize_filename(title)

    def build_download_headers(self, cookies: dict) -> dict:
        return {
            'User-Agent': KUAISHOU_USER_AGENT,
            'Referer': KUAISHOU_HOME_URL,
            'Accept': '*/*',
        }

    def resolve_short_url(self, url: str, raise_on_error: bool = False) -> Optional[str]:
        return resolve_short_url(url, raise_on_error=raise_on_error)

    def get_video_info(self, video_id: str, cookies: dict) -> VideoInfo:
        detail = None
        last_error = None
        try:
            detail = fetch_video_detail(video_id, cookies)
        except KuaishouApiError as exc:
            last_error = exc

        if isinstance(detail, dict):
            photo = detail.get('photo')
            if isinstance(photo, dict):
                info = parse_photo_to_video_info(
                    photo,
                    author=detail.get('author'),
                    detail=detail,
                    fallback_id=video_id,
                )
                if info is not None:
                    return info

        # SSR fallback when GraphQL omits stream fields or hits transient GraphQL limits.
        try:
            html = fetch_page_html(f'https://www.kuaishou.com/short-video/{video_id}', cookies)
            fallback = parse_apollo_video_info(html, video_id)
            if fallback is not None:
                return fallback
        except Exception:
            if last_error is not None:
                raise last_error
            raise

        if last_error is not None:
            raise last_error
        raise KuaishouApiError('未获取到快手作品播放地址，可能已删除、设为私密或登录状态已失效')


    def get_profile_videos(
        self,
        profile_id: str,
        cookies: dict,
        progress_callback: Optional[Callable[[int, int, bool], None]] = None,
        *,
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
        cancel_event=None,
    ) -> List[VideoInfo]:
        results: List[VideoInfo] = []
        seen_ids = set()
        pcursor = ''

        for page in range(1, _MAX_PROFILE_PAGES + 1):
            if _is_cancelled(cancel_event):
                break
            data = fetch_profile_photos(profile_id, cookies, pcursor=pcursor)
            feeds = data.get('feeds') or []
            if not isinstance(feeds, list) or not feeds:
                if progress_callback:
                    progress_callback(len(results), page, False)
                break

            reached_before_start = False
            for feed in feeds:
                if not isinstance(feed, dict):
                    continue
                photo = feed.get('photo') if isinstance(feed.get('photo'), dict) else feed
                info = parse_photo_to_video_info(photo, author=feed.get('author'))
                if info is None or info.video_id in seen_ids:
                    continue
                seen_ids.add(info.video_id)

                is_top = bool((info.extra or {}).get('is_top'))
                pub_ts = info.publish_time
                if end_time is not None and pub_ts is not None and pub_ts > end_time:
                    continue
                if start_time is not None and pub_ts is not None and pub_ts < start_time:
                    if not is_top:
                        reached_before_start = True
                    continue
                results.append(info)

            next_cursor = str(data.get('pcursor') or '').strip()
            has_more = bool(next_cursor and next_cursor != 'no_more' and not reached_before_start)
            if progress_callback:
                progress_callback(len(results), page, has_more)
            if not has_more:
                break
            pcursor = next_cursor
        return results

    def get_collection_videos(
        self,
        collection_id: str,
        cookies: dict,
        progress_callback: Optional[Callable[[int, int, bool], None]] = None,
        *,
        cancel_event=None,
    ) -> CollectionInfo:
        videos: List[VideoInfo] = []
        seen_ids = set()
        collection_title = f'快手合集_{collection_id}'
        total_count = None
        pcursor = ''

        for page in range(1, _MAX_COLLECTION_PAGES + 1):
            if _is_cancelled(cancel_event):
                break
            data = fetch_collection_photos(collection_id, cookies, pcursor=pcursor)
            col_meta = data.get('collection') or {}
            if isinstance(col_meta, dict):
                if col_meta.get('name'):
                    collection_title = str(col_meta['name']).strip()
                if col_meta.get('totalCount') is not None:
                    try:
                        total_count = int(col_meta['totalCount'])
                    except (TypeError, ValueError):
                        pass

            feeds = data.get('feeds') or []
            if not isinstance(feeds, list) or not feeds:
                if progress_callback:
                    progress_callback(len(videos), page, False)
                break

            for feed in feeds:
                if not isinstance(feed, dict):
                    continue
                photo = feed.get('photo') if isinstance(feed.get('photo'), dict) else feed
                info = parse_photo_to_video_info(photo, author=feed.get('author'))
                if info is None or info.video_id in seen_ids:
                    continue
                seen_ids.add(info.video_id)
                videos.append(info)

            next_cursor = str(data.get('pcursor') or '').strip()
            has_more = bool(next_cursor and next_cursor != 'no_more')
            if progress_callback:
                progress_callback(len(videos), page, has_more)
            if not has_more:
                break
            pcursor = next_cursor

        return CollectionInfo(
            collection_id=collection_id,
            title=collection_title,
            videos=videos,
            total_count=total_count or len(videos),
        )
