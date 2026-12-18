"""Bilibili platform adapter implementing BasePlatform."""

import re
from typing import Callable, List, Optional

from core.base_platform import BasePlatform, CollectionInfo, VideoInfo
from core.quality import build_video_quality_options, select_quality_option
from core.url_extractor import extract_urls
from platforms.bilibili import api, url_parser
from platforms.bilibili.collection_parser import (
    build_bangumi_collection,
    build_multip_collection,
    fetch_paginated_collection,
    fetch_space_profile_videos,
)
from platforms.bilibili.stream_parser import parse_playurl_streams


class BilibiliPlatform(BasePlatform):
    """Full-featured Bilibili downloader platform adapter."""

    @property
    def name(self) -> str:
        return 'bilibili'

    @property
    def display_name(self) -> str:
        return 'B站'

    @property
    def cookie_domain(self) -> str:
        return '.bilibili.com'

    @property
    def login_url(self) -> str:
        return 'https://www.bilibili.com'

    @property
    def session_cookie_names(self) -> list:
        return ['SESSDATA']

    @property
    def prefer_audio_stream_downloader(self) -> bool:
        return True

    @property
    def queue_item_extra_keys(self) -> tuple:
        return ('lazy_resolve', 'bili_kind', 'bvid', 'cid', 'ep_id', 'caption_text')

    def extract_inputs(self, raw_text: str) -> List[str]:
        """Extract Bilibili URLs plus standalone BV/av IDs from pasted text."""
        urls = extract_urls(raw_text)
        seen = set(urls)
        stripped = raw_text or ''
        for url in urls:
            stripped = stripped.replace(url, ' ')
        for match in re.finditer(r'\b(BV[0-9A-Za-z]{10}|av\d+)\b', stripped, re.IGNORECASE):
            normalized = url_parser.normalize_input_url(match.group(1))
            if normalized and normalized not in seen:
                seen.add(normalized)
                urls.append(normalized)
        return urls

    def extract_video_id(self, url: str) -> Optional[str]:
        return url_parser.extract_video_id(url)

    def extract_collection_id(self, url: str) -> Optional[str]:
        return url_parser.extract_collection_id(url)

    def extract_profile_id(self, url: str) -> Optional[str]:
        return url_parser.extract_profile_id(url)

    def sanitize_filename(self, title: str) -> str:
        return url_parser.sanitize_filename(title)

    def build_download_headers(self, cookies: dict) -> dict:
        return api.build_headers(cookies)

    def resolve_short_url(self, url: str, *, raise_on_error: bool = False) -> Optional[str]:
        return url_parser.resolve_short_url(url, raise_on_error=raise_on_error)

    def get_video_info(self, video_id: str, cookies: dict) -> VideoInfo:
        session = api.create_session(cookies)
        token = (video_id or '').strip()
        if token.lower().startswith('ep'):
            return self._get_bangumi_episode_info(session, token)
        return self._get_ugc_video_info(session, token)

    def _get_ugc_video_info(self, session, token: str) -> VideoInfo:
        base_id, page_num = token, None
        if '#p=' in token:
            base_id, p_str = token.split('#p=', 1)
            page_num = int(p_str) if p_str.isdigit() else None

        view = api.fetch_video_view(session, base_id)
        bvid = view.get('bvid') or base_id
        title = (view.get('title') or bvid).strip()
        pages = view.get('pages') or []

        # Multi-P video without explicit ?p= triggers interactive episode selection.
        if len(pages) > 1 and page_num is None:
            return VideoInfo(
                video_id=bvid,
                title=title,
                video_url='',
                cover_url=view.get('pic'),
                publish_time=view.get('pubdate'),
                extra={
                    'collection_id': f'multip:{bvid}',
                    'collection_title': title,
                    'auto_expand_collection': True,
                    'bvid': bvid,
                },
            )

        selected_page = pages[0] if pages else {}
        if page_num is not None and 1 <= page_num <= len(pages):
            selected_page = pages[page_num - 1]
        cid = int(selected_page.get('cid') or view.get('cid') or 0)
        if not cid:
            raise RuntimeError('未能获取视频分P cid，无法解析播放地址')

        part_name = (selected_page.get('part') or '').strip()
        final_title = f'{title} - P{page_num} {part_name}'.strip() if (page_num and len(pages) > 1 and part_name) else title

        play_data = api.fetch_video_playurl(session, bvid=bvid, cid=cid)
        variants, audio_url, audio_backups = parse_playurl_streams(play_data)
        if not variants:
            raise RuntimeError('B站接口未返回可用视频流，可能需要大会员或重新登录')

        extra = {
            'filename': f'{self.sanitize_filename(final_title)}.mp4',
            'bili_kind': 'ugc',
            'bvid': bvid,
            'cid': cid,
            'audio_backup_urls': audio_backups,
        }
        season = view.get('ugc_season') or {}
        season_mid = season.get('mid') or (view.get('owner') or {}).get('mid')
        if season.get('id') and season_mid:
            extra['collection_id'] = f"season:{season_mid}:{season['id']}"
            extra['collection_title'] = season.get('title') or '合集'
        elif len(pages) > 1:
            extra['collection_id'] = f'multip:{bvid}'
            extra['collection_title'] = title

        return VideoInfo(
            video_id=token,
            title=final_title,
            video_url=variants[0].url,
            audio_url=audio_url,
            cover_url=view.get('pic'),
            duration=int(selected_page.get('duration') or view.get('duration') or 0) or None,
            video_variants=variants,
            publish_time=view.get('pubdate'),
            extra=extra,
        )

    def _get_bangumi_episode_info(self, session, ep_token: str) -> VideoInfo:
        season = api.fetch_bangumi_season(session, ep_id=ep_token)
        target_id = int(ep_token.lower().lstrip('ep'))
        episodes = season.get('episodes') or []
        ep = next((item for item in episodes if int(item.get('id') or 0) == target_id), None)
        if ep is None:
            raise RuntimeError(f'未在番剧列表中找到剧集 {ep_token}')

        cid = int(ep.get('cid') or 0)
        ep_num = (ep.get('title') or '').strip()
        long_title = (ep.get('long_title') or '').strip()
        season_title = (season.get('season_title') or season.get('title') or '').strip()
        ep_label = f'{ep_num} {long_title}'.strip() if long_title else f'第{ep_num}话'
        final_title = f'{season_title} - {ep_label}'.strip(' -')

        play_data = api.fetch_bangumi_playurl(session, ep_id=target_id, cid=cid)
        variants, audio_url, audio_backups = parse_playurl_streams(play_data)
        if not variants:
            raise RuntimeError('未能获取番剧视频流，该剧集可能需要大会员或受地区限制')

        extra = {
            'filename': f'{self.sanitize_filename(final_title)}.mp4',
            'bili_kind': 'bangumi',
            'ep_id': target_id,
            'cid': cid,
            'audio_backup_urls': audio_backups,
        }
        season_id = season.get('season_id')
        if season_id:
            extra['collection_id'] = f'bangumi:ss{season_id}'
            extra['collection_title'] = season_title or f'ss{season_id}'

        return VideoInfo(
            video_id=ep_token,
            title=final_title,
            video_url=variants[0].url,
            audio_url=audio_url,
            cover_url=ep.get('cover') or season.get('cover'),
            duration=int((ep.get('duration') or 0) // 1000) or None,
            video_variants=variants,
            publish_time=ep.get('pub_time'),
            extra=extra,
        )

    def get_collection_videos(
        self,
        collection_id: str,
        cookies: dict,
        progress_callback: Optional[Callable[[int, int, bool], None]] = None,
        *,
        cancel_event=None,
    ) -> CollectionInfo:
        session = api.create_session(cookies)
        if collection_id.startswith('multip:'):
            bvid = collection_id.split(':', 1)[1]
            view = api.fetch_video_view(session, bvid)
            return build_multip_collection(view)

        if collection_id.startswith('bangumi:'):
            ss_token = collection_id.split(':', 1)[1]
            season = api.fetch_bangumi_season(session, season_id=ss_token)
            return build_bangumi_collection(season, ss_token)

        if collection_id.startswith('favlist:'):
            fid = collection_id.split(':', 1)[1]
            return fetch_paginated_collection(
                session, 'favlist', collection_id, '', fid, progress_callback, cancel_event=cancel_event
            )

        parts = collection_id.split(':')
        if len(parts) == 3 and parts[0] in ('season', 'series'):
            kind, mid, sid = parts
            return fetch_paginated_collection(
                session, kind, collection_id, mid, sid, progress_callback, cancel_event=cancel_event
            )

        raise RuntimeError(f'无法识别的 B站合集标识: {collection_id}')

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
        session = api.create_session(cookies)
        return fetch_space_profile_videos(
            session,
            profile_id,
            progress_callback,
            start_time=start_time,
            end_time=end_time,
            cancel_event=cancel_event,
        )

    def resolve_download_media(
        self,
        item_data: dict,
        cookies: dict,
        *,
        quality_preference: str = 'highest',
    ) -> dict:
        """Resolve fresh playurl stream URLs right before downloading a lazy/DASH item."""
        session = api.create_session(cookies)
        kind = item_data.get('bili_kind') or 'ugc'
        bvid = item_data.get('bvid') or ''
        cid = item_data.get('cid')
        ep_id = item_data.get('ep_id')

        if kind == 'bangumi' and ep_id:
            play_data = api.fetch_bangumi_playurl(session, ep_id=int(ep_id), cid=int(cid or 0))
        else:
            if not cid and bvid:
                view = api.fetch_video_view(session, bvid)
                pages = view.get('pages') or []
                cid = int((pages[0].get('cid') if pages else None) or view.get('cid') or 0)
            if not bvid or not cid:
                raise RuntimeError('缺少 B站视频标识 (bvid/cid)，无法拉取下载地址')
            play_data = api.fetch_video_playurl(session, bvid=bvid, cid=int(cid))

        variants, audio_url, audio_backups = parse_playurl_streams(play_data)
        if not variants:
            raise RuntimeError('未能获取可用视频流，可能需要大会员或重新登录')

        dummy = VideoInfo(
            video_id=item_data.get('video_id') or bvid,
            title=item_data.get('title') or '',
            video_url=variants[0].url,
            audio_url=audio_url,
            video_variants=variants,
        )
        options = build_video_quality_options(dummy)
        chosen = select_quality_option(options, quality_preference)
        return {
            'video_urls': [chosen.get('url', ''), *(chosen.get('backup_urls') or [])],
            'audio_urls': [chosen.get('audio_url') or audio_url or '', *(chosen.get('audio_backup_urls') or audio_backups)],
            'quality_label': chosen.get('label', ''),
        }
