from typing import Callable, List, Optional

from core.base_platform import ImageItem, VideoInfo, VideoVariant
from platforms.douyin import url_parser


def to_int(value) -> Optional[int]:
    try:
        if value is None or value == '':
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def first_url(urls) -> Optional[str]:
    if isinstance(urls, list) and urls:
        return urls[0]
    if isinstance(urls, str) and urls:
        return urls
    return None


def is_top_aweme(detail: dict) -> bool:
    try:
        return int((detail or {}).get('is_top') or 0) == 1
    except (TypeError, ValueError):
        return False


def extract_publish_time(detail: dict) -> Optional[int]:
    for key in ('create_time', 'createTime', 'publish_time', 'publishTime'):
        timestamp = to_int((detail or {}).get(key))
        if timestamp is None:
            continue
        if timestamp > 10_000_000_000:
            timestamp = timestamp // 1000
        return timestamp
    return None


def extract_mix_meta(aweme: dict) -> tuple[str, Optional[int]]:
    mix_info = (aweme or {}).get('mix_info') or {}
    series_info = (aweme or {}).get('series_info') or {}
    mix_name = str(
        mix_info.get('mix_name')
        or series_info.get('real_name')
        or series_info.get('series_name')
        or ''
    ).strip()
    statis = mix_info.get('statis') or {}
    series_stats = series_info.get('stats') or {}
    episode = to_int(
        statis.get('current_episode')
        or series_stats.get('current_episode')
        or mix_info.get('current_episode')
    )
    if episode is not None and episode <= 0:
        episode = None
    return mix_name, episode


def guess_image_ext(url: str) -> str:
    path = (url or '').split('?', 1)[0].lower()
    for suffix, ext in (
        ('.jpeg', '.jpg'),
        ('.jpg', '.jpg'),
        ('.png', '.png'),
        ('.webp', '.webp'),
        ('.gif', '.gif'),
    ):
        if path.endswith(suffix):
            return ext
    return '.jpg'


def rank_image_urls(urls) -> List[str]:
    valid = []
    seen = set()
    for url in urls or []:
        if isinstance(url, str) and url and url not in seen:
            seen.add(url)
            valid.append(url)

    def _priority(url: str) -> int:
        path = url.split('?', 1)[0].lower()
        if path.endswith(('.jpeg', '.jpg')):
            return 0
        if path.endswith('.png'):
            return 1
        if path.endswith('.webp'):
            return 2
        return 3

    return sorted(valid, key=_priority)


def build_variant_label(
    width: Optional[int],
    height: Optional[int],
    bitrate: Optional[int],
    quality: str,
    size: Optional[int],
) -> str:
    parts = []
    if height:
        parts.append(f'{height}p')
    elif width:
        parts.append(f'{width}px')
    elif quality:
        parts.append(quality)
    else:
        parts.append('default')

    if bitrate:
        parts.append(f'{round(bitrate / 1000)} kbps')
    if size:
        parts.append(f'{size / 1024 / 1024:.1f} MB')
    if quality and quality not in parts:
        parts.append(quality)

    return ' / '.join(parts)


def append_video_variant(
    variants: List[VideoVariant],
    seen_urls: set,
    play_addr: dict,
    item: dict,
) -> None:
    url = first_url((play_addr or {}).get('url_list', []))
    if not url or url in seen_urls:
        return

    width = to_int((play_addr or {}).get('width') or item.get('width'))
    height = to_int((play_addr or {}).get('height') or item.get('height'))
    bitrate = to_int(
        item.get('bit_rate')
        or item.get('bitrate')
        or (play_addr or {}).get('bit_rate')
        or (play_addr or {}).get('bitrate')
    )
    size = to_int((play_addr or {}).get('data_size') or item.get('data_size'))
    quality = str(
        item.get('gear_name')
        or item.get('quality_type')
        or item.get('video_quality')
        or ''
    )

    variants.append(
        VideoVariant(
            label=build_variant_label(width, height, bitrate, quality, size),
            url=url,
            width=width,
            height=height,
            bitrate=bitrate,
            quality=quality or None,
            size=size,
        )
    )
    seen_urls.add(url)


def extract_video_variants(video_info: dict) -> List[VideoVariant]:
    variants: List[VideoVariant] = []
    seen_urls = set()

    for item in video_info.get('bit_rate', []) or []:
        item = item or {}
        play_addr = (item or {}).get('play_addr', {}) or {}
        append_video_variant(variants, seen_urls, play_addr, item)

    for key, label_hint in (
        ('play_addr_h264', 'H.264'),
        ('play_addr_bytevc1', 'H.265'),
        ('play_addr', 'default'),
    ):
        play_addr = video_info.get(key, {}) or {}
        append_video_variant(
            variants,
            seen_urls,
            play_addr,
            {'gear_name': label_hint},
        )

    variants.sort(
        key=lambda item: (
            item.height or 0,
            item.bitrate or 0,
            item.width or 0,
            item.size or 0,
        ),
        reverse=True,
    )
    return variants


def extract_image_items(detail: dict) -> List[ImageItem]:
    raw_images = (detail or {}).get('images') or []
    if not isinstance(raw_images, list):
        return []
    items: List[ImageItem] = []
    for entry in raw_images:
        if not isinstance(entry, dict):
            continue
        # 优先使用无水印 url_list；仅当 url_list 为空时才回退 download_url_list
        candidates = rank_image_urls(
            entry.get('url_list') or entry.get('download_url_list') or []
        )
        if not candidates:
            continue
        primary = candidates[0]
        ext = guess_image_ext(primary)

        live_url = None
        live_backups: List[str] = []
        live_video = entry.get('video')
        if isinstance(live_video, dict) and live_video:
            live_variants = extract_video_variants(live_video)
            if live_variants:
                live_url = live_variants[0].url
                live_backups = [v.url for v in live_variants[1:]]

        items.append(
            ImageItem(
                url=primary,
                backup_urls=candidates[1:],
                live_video_url=live_url,
                live_video_backup_urls=live_backups,
                width=to_int(entry.get('width')),
                height=to_int(entry.get('height')),
                ext=ext,
            )
        )
    return items


def video_info_from_aweme(
    detail: dict,
    fallback_video_id: str = '',
    sanitize_filename: Optional[Callable[[str], str]] = None,
) -> VideoInfo:
    video_id = str(detail.get('aweme_id') or fallback_video_id)
    if not video_id:
        raise Exception('Missing video ID')

    desc = detail.get('desc') or 'untitled'
    images = extract_image_items(detail)
    video_info = detail.get('video', {}) or {}
    video_variants = extract_video_variants(video_info)
    video_url = video_variants[0].url if video_variants else ''
    if not images and not video_url:
        raise Exception('No video download URL found')

    music_info = detail.get('music', {}) or {}
    audio_play = music_info.get('play_url', {}) or {}
    audio_url = first_url(audio_play.get('url_list', []))

    cover = video_info.get('cover') or video_info.get('origin_cover') or {}
    cover_url = first_url(cover.get('url_list', [])) or (images[0].url if images else None)

    sanitizer = sanitize_filename or url_parser.sanitize_filename
    safe_base = f'{sanitizer(desc)}_{video_id}'
    filename = f'{safe_base}.mp4'
    publish_time = extract_publish_time(detail)
    extra = {'filename': filename}
    if images:
        live_count = sum(1 for item in images if item.live_video_url)
        extra.update({
            'media_type': 'image',
            'image_count': len(images),
            'live_photo_count': live_count,
            'image_folder': safe_base,
        })
    mix_info = detail.get('mix_info') or {}
    series_info = detail.get('series_info') or {}
    collection_id = str(mix_info.get('mix_id') or series_info.get('series_id') or '').strip()
    if collection_id.isdigit():
        mix_name, _ = extract_mix_meta(detail)
        extra['collection_id'] = collection_id
        if mix_name:
            extra['collection_title'] = mix_name

    return VideoInfo(
        video_id=video_id,
        title=desc,
        video_url=video_url,
        audio_url=audio_url,
        cover_url=cover_url,
        duration=video_info.get('duration'),
        video_variants=video_variants,
        images=images,
        extra=extra,
        publish_time=publish_time,
    )
