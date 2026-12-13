"""Builders for Bilibili multi-P, ugc_season, series, favlist, bangumi & space VideoInfo items."""

from typing import Callable, List, Optional

from core.base_platform import CollectionInfo, VideoInfo
from platforms.bilibili import api
from platforms.bilibili.url_parser import sanitize_filename


def build_lazy_video_info(
    *,
    video_id: str,
    title: str,
    bvid: str = '',
    cid: Optional[int] = None,
    ep_id: Optional[int] = None,
    media_kind: str = 'ugc',
    cover_url: Optional[str] = None,
    duration: Optional[int] = None,
    publish_time: Optional[int] = None,
    subdir: str = '',
    filename_prefix: str = '',
    preserve_filename: bool = False,
) -> VideoInfo:
    """Create a lightweight VideoInfo whose playurl is resolved on download."""
    safe_title = sanitize_filename(title)
    filename = f'{filename_prefix}{safe_title}.mp4'
    return VideoInfo(
        video_id=video_id,
        title=title,
        video_url='',
        cover_url=cover_url,
        duration=duration,
        publish_time=publish_time,
        extra={
            'filename': filename,
            'subdir': subdir,
            'preserve_filename': preserve_filename,
            'lazy_resolve': True,
            'bili_kind': media_kind,
            'bvid': bvid,
            'cid': cid,
            'ep_id': ep_id,
        },
    )


def build_multip_collection(view_data: dict) -> CollectionInfo:
    """Build CollectionInfo from a multi-page (multi-P) Bilibili video."""
    bvid = view_data.get('bvid') or ''
    main_title = (view_data.get('title') or bvid or 'B站多P视频').strip()
    pages = view_data.get('pages') or []
    subdir = sanitize_filename(main_title)
    pad = max(2, len(str(len(pages))))
    videos: List[VideoInfo] = []

    for idx, page in enumerate(pages, start=1):
        part = (page.get('part') or f'P{idx}').strip()
        cid = int(page.get('cid') or 0)
        ep_title = f'P{idx} {part}' if part != main_title else f'P{idx} {main_title}'
        videos.append(build_lazy_video_info(
            video_id=f'{bvid}#p={idx}',
            title=ep_title,
            bvid=bvid,
            cid=cid or None,
            media_kind='ugc',
            cover_url=view_data.get('pic'),
            duration=int(page.get('duration') or 0) or None,
            publish_time=view_data.get('pubdate'),
            subdir=subdir,
            filename_prefix=f'{idx:0{pad}d}_',
            preserve_filename=True,
        ))

    return CollectionInfo(
        collection_id=f'multip:{bvid}',
        title=main_title,
        videos=videos,
        total_count=len(videos),
    )


def build_bangumi_collection(season_data: dict, season_token: str) -> CollectionInfo:
    """Build CollectionInfo from a Bilibili bangumi/movie/documentary season."""
    title = (season_data.get('season_title') or season_data.get('title') or season_token).strip()
    episodes = season_data.get('episodes') or []
    subdir = sanitize_filename(title)
    pad = max(2, len(str(len(episodes))))
    videos: List[VideoInfo] = []

    for idx, ep in enumerate(episodes, start=1):
        ep_id = int(ep.get('id') or 0)
        cid = int(ep.get('cid') or 0)
        ep_num = (ep.get('title') or str(idx)).strip()
        long_title = (ep.get('long_title') or '').strip()
        badge = (ep.get('badge') or '').strip()
        ep_title = f'{ep_num} {long_title}'.strip() if long_title else f'第{ep_num}话'
        if badge:
            ep_title = f'{ep_title} [{badge}]'
        videos.append(build_lazy_video_info(
            video_id=f'ep{ep_id}',
            title=ep_title,
            bvid=ep.get('bvid') or '',
            cid=cid or None,
            ep_id=ep_id or None,
            media_kind='bangumi',
            cover_url=ep.get('cover'),
            duration=int((ep.get('duration') or 0) // 1000) or None,
            publish_time=ep.get('pub_time'),
            subdir=subdir,
            filename_prefix=f'{idx:0{pad}d}_',
            preserve_filename=True,
        ))

    return CollectionInfo(
        collection_id=f'bangumi:{season_token}',
        title=title,
        videos=videos,
        total_count=len(videos),
    )


def _archive_to_video_info(item: dict, *, subdir: str = '', prefix: str = '', preserve: bool = False) -> Optional[VideoInfo]:
    bvid = item.get('bvid') or ''
    if not bvid:
        return None
    title = (item.get('title') or bvid).strip()
    pub = item.get('pubdate') or item.get('created')
    return build_lazy_video_info(
        video_id=bvid,
        title=title,
        bvid=bvid,
        cid=int(item.get('cid') or 0) or None,
        media_kind='ugc',
        cover_url=item.get('pic') or item.get('cover'),
        duration=int(item.get('duration') or 0) or None,
        publish_time=int(pub) if pub else None,
        subdir=subdir,
        filename_prefix=prefix,
        preserve_filename=preserve,
    )


def fetch_paginated_collection(
    session,
    kind: str,
    collection_id: str,
    mid: str,
    target_id: str,
    progress_callback: Optional[Callable[[int, int, bool], None]] = None,
    *,
    cancel_event=None,
) -> CollectionInfo:
    """Paginate Bilibili season, series, or favlist into a CollectionInfo."""
    raw_items: List[dict] = []
    title = collection_id
    page = 1

    while page <= 50:
        if cancel_event is not None and cancel_event.is_set():
            break
        if kind == 'season':
            data = api.fetch_season_archives(session, mid, target_id, page=page)
            if page == 1:
                title = ((data.get('meta') or {}).get('name') or title).strip()
            batch = data.get('archives') or []
            total = int((data.get('page') or {}).get('total') or (data.get('meta') or {}).get('total') or 0)
        elif kind == 'series':
            data = api.fetch_series_archives(session, mid, target_id, page=page)
            batch = data.get('archives') or []
            total = int((data.get('page') or {}).get('total') or (data.get('meta') or {}).get('total') or 0)
        else:
            data = api.fetch_favlist_page(session, target_id, page=page)
            if page == 1:
                title = ((data.get('info') or {}).get('title') or title).strip()
            batch = data.get('medias') or []
            total = int((data.get('info') or {}).get('media_count') or 0)

        if not batch:
            break
        raw_items.extend(batch)
        has_more = bool(total and len(raw_items) < total)
        if progress_callback:
            progress_callback(len(raw_items), page, has_more)
        if not has_more or (cancel_event is not None and cancel_event.is_set()):
            break
        page += 1

    subdir = sanitize_filename(title)
    pad = max(2, len(str(len(raw_items))))
    videos: List[VideoInfo] = []
    for idx, item in enumerate(raw_items, start=1):
        info = _archive_to_video_info(item, subdir=subdir, prefix=f'{idx:0{pad}d}_', preserve=True)
        if info is not None:
            videos.append(info)
    return CollectionInfo(collection_id=collection_id, title=title, videos=videos, total_count=len(videos))


def fetch_space_profile_videos(
    session,
    mid: str,
    progress_callback: Optional[Callable[[int, int, bool], None]] = None,
    *,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    cancel_event=None,
) -> List[VideoInfo]:
    """Paginate UP creator space uploads with optional publish-time filtering."""
    videos: List[VideoInfo] = []
    page = 1

    while page <= 50:
        if cancel_event is not None and cancel_event.is_set():
            break
        data = api.fetch_space_videos_page(session, mid, page=page)
        vlist = ((data.get('list') or {}).get('vlist')) or []
        page_info = data.get('page') or {}
        total = int(page_info.get('count') or 0)
        if not vlist:
            break

        reached_older = False
        for item in vlist:
            created = int(item.get('created') or 0)
            if end_time is not None and created and created > end_time:
                continue
            if start_time is not None and created and created < start_time:
                reached_older = True
                continue
            info = _archive_to_video_info(item)
            if info is not None:
                videos.append(info)

        has_more = (not reached_older) and (page * int(page_info.get('ps') or 30) < total)
        if progress_callback:
            progress_callback(len(videos), page, has_more)
        if not has_more or (cancel_event is not None and cancel_event.is_set()):
            break
        page += 1

    return videos
