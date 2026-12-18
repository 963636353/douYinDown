import time
from typing import Callable, List, Optional
from urllib.parse import parse_qs, urlsplit, urlunsplit

import requests

from core.base_platform import BasePlatform, CollectionInfo, VideoInfo
from platforms.douyin import api, aweme_parser, url_parser


class DouyinPlatform(BasePlatform):

    @property
    def name(self) -> str:
        return 'douyin'

    @property
    def display_name(self) -> str:
        return '抖音'

    @property
    def cookie_domain(self) -> str:
        return '.douyin.com'

    @property
    def login_url(self) -> str:
        return 'https://www.douyin.com/'

    @property
    def session_cookie_names(self) -> list:
        return ['sessionid', 'sid_tt']

    def extract_video_id(self, url: str) -> Optional[str]:
        return url_parser.extract_aweme_id(url)

    def extract_profile_id(self, url: str) -> Optional[str]:
        return url_parser.extract_sec_user_id(url)

    def extract_collection_id(self, url: str) -> Optional[str]:
        return url_parser.extract_mix_id(url)

    def sanitize_filename(self, title: str) -> str:
        return url_parser.sanitize_filename(title)

    def resolve_short_url(self, url: str, raise_on_error: bool = False) -> Optional[str]:
        return url_parser.resolve_short_url(url, raise_on_error=raise_on_error)

    def build_download_headers(self, cookies: dict) -> dict:
        return api.build_headers(cookies)

    def normalize_login_page_url(self, url: str) -> str:
        parts = urlsplit(url)
        if not parts.scheme or not parts.netloc:
            return url
        path = parts.path
        while '//' in path:
            path = path.replace('//', '/')
        return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))

    def inspect_login_recovery(self, url: str, page_text: str) -> Optional[str]:
        is_sso = 'passport/sso/login/callback' in (url or '')
        if is_sso:
            tickets = parse_qs(urlsplit(url).query, keep_blank_values=True).get('ticket', [])
            if any(ticket.strip() for ticket in tickets):
                return 'ticket_wait'
        compact_text = (page_text or '').replace(' ', '')
        if (
            is_sso
            or 'error_code=3' in (url or '')
            or '"error_code":3' in compact_text
            or "'error_code':3" in compact_text
            or '缺少参数' in (page_text or '')
        ):
            return 'reopen'
        return None

    def get_video_info(self, video_id: str, cookies: dict) -> VideoInfo:
        params = api.build_params(video_id)
        for attempt in range(3):
            try:
                # 每次重试重新生成请求签名，两种链接提取编号后走同一流程。
                data = self._signed_get_json(api.API_DETAIL, params, cookies)
                break
            except requests.HTTPError as exc:
                response = exc.response
                if response is None or response.status_code != 403:
                    raise
                if 'ArgusSecurityPlugin' in response.text:
                    raise RuntimeError(
                        '链接已识别，但抖音拒绝了视频详情请求（403）。'
                        '接口身份信息或签名未通过校验；请检查是否使用最新客户端。'
                        '若仍失败，可重新扫码登录更新本地凭据。'
                    ) from exc
                if attempt == 2:
                    raise RuntimeError(
                        '链接已识别，但抖音拒绝了视频详情请求（403）。'
                        '该错误不能单凭本地 Cookie 判断原因，请稍后重试。'
                    ) from exc
                time.sleep(0.5 * (attempt + 1))

        if data.get('status_code') != 0:
            raise Exception(f'API error: status_code={data.get("status_code")}')

        detail = data.get('aweme_detail')
        if not detail:
            reason = data.get('filter_detail', {}).get('filter_reason', 'unknown')
            raise Exception(f'Video unavailable: {reason}')

        return self._video_info_from_aweme(detail, video_id)

    def _resolve_aweme_info(self, aweme: dict, aweme_id: str, cookies: dict) -> Optional[VideoInfo]:
        try:
            return self._video_info_from_aweme(aweme, aweme_id)
        except Exception:
            try:
                return self.get_video_info(aweme_id, cookies)
            except Exception:
                return None

    def _next_page_cursor(self, label: str, page: int, raw_cursor, seen_cursors: set, found: int) -> int:
        next_cursor = self._to_int(raw_cursor)
        if next_cursor is None or next_cursor < 0:
            raise RuntimeError(f'{label}第 {page} 页返回无效分页游标，解析未完成（已找到 {found} 个视频）')
        if next_cursor in seen_cursors:
            if label == '合集':
                raise RuntimeError(f'{label}第 {page} 页返回无效分页游标，解析未完成（已找到 {found} 个视频）')
            raise RuntimeError(f'{label}第 {page} 页返回重复分页游标，解析未完成（已找到 {found} 个视频）')
        return next_cursor

    def _apply_collection_episode_metadata(
        self,
        videos: List[VideoInfo],
        episodes: List[Optional[int]],
        collection_id: str,
        collection_title: str,
    ) -> None:
        subdir = self.sanitize_filename(collection_title)
        used_episodes = set()
        resolved_episodes: List[int] = []
        for idx, ep in enumerate(episodes, start=1):
            final_ep = ep if (ep and ep not in used_episodes) else idx
            used_episodes.add(final_ep)
            resolved_episodes.append(final_ep)

        pad_width = max(2, len(str(max(resolved_episodes, default=len(videos)))))
        for info, ep in zip(videos, resolved_episodes):
            base_name = info.extra.get('filename') or f'{info.video_id}.mp4'
            prefix = f'{ep:0{pad_width}d}_'
            info.extra.update({
                'collection_id': collection_id,
                'collection_title': collection_title,
                'subdir': subdir,
                'episode': ep,
                'episode_prefix': prefix,
                'filename': f'{prefix}{base_name}',
                'preserve_filename': True,
            })
            if info.extra.get('image_folder'):
                info.extra['image_folder'] = f'{prefix}{info.extra["image_folder"]}'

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
        videos = []
        seen_video_ids = set()
        seen_cursors = set()
        date_filter_enabled = start_time is not None or end_time is not None
        max_cursor = 0
        page = 0

        while page < 1000:
            if cancel_event is not None and cancel_event.is_set():
                break
            if max_cursor in seen_cursors:
                raise RuntimeError(f'主页分页游标重复，解析未完成（已找到 {len(videos)} 个视频）')
            seen_cursors.add(max_cursor)
            page += 1

            params = api.build_user_post_params(profile_id, max_cursor=max_cursor, count=20)
            data = self._get_profile_page(params, cookies, page, len(videos))

            should_stop_after_page = False
            for aweme in data.get('aweme_list') or []:
                aweme_id = str(aweme.get('aweme_id') or '')
                if not aweme_id or aweme_id in seen_video_ids:
                    continue

                info = None
                publish_time = self._extract_publish_time(aweme)
                if date_filter_enabled and publish_time is None:
                    try:
                        info = self.get_video_info(aweme_id, cookies)
                        publish_time = info.publish_time
                    except Exception:
                        seen_video_ids.add(aweme_id)
                        continue

                    if publish_time is None:
                        seen_video_ids.add(aweme_id)
                        continue

                if end_time is not None and publish_time is not None and publish_time > end_time:
                    seen_video_ids.add(aweme_id)
                    continue

                if start_time is not None and publish_time is not None and publish_time < start_time:
                    seen_video_ids.add(aweme_id)
                    if not self._is_top_aweme(aweme):
                        should_stop_after_page = True
                    continue

                if info is None:
                    info = self._resolve_aweme_info(aweme, aweme_id, cookies)
                    if info is None:
                        continue

                if info.publish_time is None and publish_time is not None:
                    info.publish_time = publish_time
                if date_filter_enabled and info.publish_time is None:
                    seen_video_ids.add(aweme_id)
                    continue

                seen_video_ids.add(info.video_id)
                videos.append(info)

            has_more = data['has_more'] in (1, '1') and not should_stop_after_page
            if progress_callback:
                progress_callback(len(videos), page, has_more)
            if should_stop_after_page or not has_more or (cancel_event is not None and cancel_event.is_set()):
                break

            max_cursor = self._next_page_cursor('主页', page, data.get('max_cursor'), seen_cursors, len(videos))
            time.sleep(0.25)
        else:
            raise RuntimeError(f'主页达到分页上限，解析未完成（已找到 {len(videos)} 个视频）')

        return videos

    def get_collection_videos(
        self,
        collection_id: str,
        cookies: dict,
        progress_callback: Optional[Callable[[int, int, bool], None]] = None,
        *,
        cancel_event=None,
    ) -> CollectionInfo:
        videos: List[VideoInfo] = []
        episodes: List[Optional[int]] = []
        seen_video_ids = set()
        seen_cursors = set()
        collection_title = ''
        cursor = 0
        page = 0

        while page < 1000:
            if cancel_event is not None and cancel_event.is_set():
                break
            if cursor in seen_cursors:
                raise RuntimeError(f'合集分页游标重复，解析未完成（已找到 {len(videos)} 个视频）')
            seen_cursors.add(cursor)
            page += 1

            params = api.build_mix_aweme_params(collection_id, cursor=cursor, count=20)
            data = self._get_collection_page(params, cookies, page, len(videos))

            for aweme in data.get('aweme_list') or []:
                aweme_id = str(aweme.get('aweme_id') or '')
                if not aweme_id or aweme_id in seen_video_ids:
                    continue

                mix_name, episode = self._extract_mix_meta(aweme)
                if mix_name and not collection_title:
                    collection_title = mix_name

                info = self._resolve_aweme_info(aweme, aweme_id, cookies)
                if info is None:
                    continue

                seen_video_ids.add(info.video_id)
                videos.append(info)
                episodes.append(episode)

            has_more = data.get('has_more') in (1, '1', True)
            if progress_callback:
                progress_callback(len(videos), page, has_more)
            if not has_more or (cancel_event is not None and cancel_event.is_set()):
                break

            cursor = self._next_page_cursor('合集', page, data.get('cursor'), seen_cursors, len(videos))
            time.sleep(0.25)
        else:
            raise RuntimeError(f'合集达到分页上限，解析未完成（已找到 {len(videos)} 个视频）')

        if not collection_title:
            collection_title = self._fetch_mix_title(collection_id, cookies) or f'合集_{collection_id}'
        self._apply_collection_episode_metadata(videos, episodes, collection_id, collection_title)

        return CollectionInfo(
            collection_id=collection_id,
            title=collection_title,
            videos=videos,
            total_count=len(videos),
        )

    def _get_profile_page(self, params: dict, cookies: dict, page: int, found: int) -> dict:
        # A status_code-only response is not an empty final page. It can occur
        # with an expired login or a temporary server restriction.
        for attempt in range(3):
            data = self._signed_get_json(api.API_USER_POST, params, cookies)
            if isinstance(data, dict):
                status_code = data.get('status_code')
                if status_code not in (0, None):
                    status_msg = data.get('status_msg') or data.get('msg') or 'unknown'
                    raise RuntimeError(f'Profile API error: status_code={status_code}, {status_msg}')
                if (
                    'aweme_list' in data
                    and (data['aweme_list'] is None or isinstance(data['aweme_list'], list))
                    and data.get('has_more') in (0, 1, '0', '1')
                ):
                    return data
            if attempt < 2:
                time.sleep(attempt + 1)

        raise RuntimeError(
            f'主页第 {page} 页接口返回不完整，解析未完成（已找到 {found} 个视频）。'
            '登录可能已失效或接口暂时受限，请重新扫码登录后重试。'
        )

    def _get_collection_page(self, params: dict, cookies: dict, page: int, found: int) -> dict:
        for attempt in range(3):
            data = self._signed_get_json(api.API_MIX_AWEME, params, cookies)
            if isinstance(data, dict):
                status_code = data.get('status_code')
                if status_code not in (0, None):
                    status_msg = data.get('status_msg') or data.get('msg') or 'unknown'
                    raise RuntimeError(f'合集接口错误: status_code={status_code}, {status_msg}')
                if (
                    'aweme_list' in data
                    and (data['aweme_list'] is None or isinstance(data['aweme_list'], list))
                    and data.get('has_more') in (0, 1, '0', '1', False, True)
                ):
                    return data
            if attempt < 2:
                time.sleep(attempt + 1)

        raise RuntimeError(
            f'合集第 {page} 页接口返回不完整，解析未完成（已找到 {found} 个视频）。'
            '登录可能已失效或接口暂时受限，请重新扫码登录后重试。'
        )

    def _fetch_mix_title(self, collection_id: str, cookies: dict) -> str:
        try:
            data = self._signed_get_json(
                api.API_MIX_DETAIL,
                api.build_mix_detail_params(collection_id),
                cookies,
            )
            mix_info = (data or {}).get('mix_info') or {}
            name = str(mix_info.get('mix_name') or '').strip()
            if name:
                return name
        except Exception:
            pass
        return ''

    @staticmethod
    def _extract_mix_meta(aweme: dict) -> tuple[str, Optional[int]]:
        return aweme_parser.extract_mix_meta(aweme)

    def _signed_get_json(self, endpoint: str, params: dict, cookies: dict) -> dict:
        signed_params, headers = api.build_signed_request(params, cookies)

        response = requests.get(
            f'{endpoint}?{signed_params}',
            headers=headers,
            cookies=cookies,
            timeout=15,
        )
        response.raise_for_status()
        try:
            return response.json()
        except ValueError as exc:
            text = (getattr(response, 'text', '') or '').strip()
            if not text:
                raise RuntimeError('接口返回为空，登录可能已失效或接口暂时受限') from exc
            raise RuntimeError(
                '接口返回非 JSON 内容，登录可能已失效或触发风控校验'
            ) from exc

    def _video_info_from_aweme(self, detail: dict, fallback_video_id: str = '') -> VideoInfo:
        return aweme_parser.video_info_from_aweme(
            detail,
            fallback_video_id=fallback_video_id,
            sanitize_filename=self.sanitize_filename,
        )

    @staticmethod
    def _to_int(value) -> Optional[int]:
        return aweme_parser.to_int(value)

    @staticmethod
    def _extract_publish_time(detail: dict) -> Optional[int]:
        return aweme_parser.extract_publish_time(detail)

    @staticmethod
    def _is_top_aweme(detail: dict) -> bool:
        return aweme_parser.is_top_aweme(detail)
