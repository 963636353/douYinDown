"""Platform-agnostic download batch preparation, media dispatch & file opening helpers."""

import logging
import os
import re
import subprocess
import time

from core.downloader import (
    download_audio_stream,
    download_dash_video,
    download_images,
    download_video,
)
from core.media_postprocess import save_caption_file

logger = logging.getLogger(__name__)


def renumber_download_items(item_data_map: dict, iids: list) -> None:
    """Prefix pending filenames with zero-padded sequence numbers unless preserved."""
    pad_width = len(str(len(iids)))
    for index, iid in enumerate(iids, start=1):
        data = item_data_map[iid]
        if data.get('preserve_filename'):
            continue
        prefix = f'{index:0{pad_width}d}_'
        current_name = os.path.basename(data['filepath'])
        if not re.match(r'^\d+_', current_name):
            dir_name = os.path.dirname(data['filepath'])
            data['filepath'] = os.path.join(dir_name, prefix + current_name)


def build_platform_headers(item_data_map: dict, iids: list, platforms: dict, cookies_loader) -> dict:
    """Build per-platform HTTP headers once for every platform referenced in iids."""
    headers_by_platform = {}
    for iid in iids:
        pname = item_data_map[iid].get('platform')
        if pname in headers_by_platform:
            continue
        platform = platforms.get(pname)
        if platform:
            cookies = cookies_loader(platform.name)
            headers_by_platform[pname] = platform.build_download_headers(cookies or {})
        else:
            headers_by_platform[pname] = None
    return headers_by_platform


def make_throttled_progress_cb(emit_fn, interval: float = 0.5):
    """Return a progress callback that throttles UI updates to at most once per interval."""
    last_emit_time = 0.0
    last_percent = -1

    def progress_cb(downloaded, total):
        nonlocal last_emit_time, last_percent
        downloaded = int(downloaded)
        total = int(total or 0)
        now = time.monotonic()
        percent = int(downloaded * 100 / total) if total else None

        is_done = bool(total and downloaded >= total)
        percent_changed = percent is not None and percent != last_percent
        interval_elapsed = now - last_emit_time >= interval
        unknown_total_interval = percent is None and interval_elapsed

        if not (is_done or (percent_changed and interval_elapsed) or unknown_total_interval):
            return

        last_emit_time = now
        if percent is not None:
            last_percent = percent
        emit_fn(downloaded, total)

    return progress_cb


def execute_media_download(
    data: dict,
    platform,
    cookies: dict,
    headers: dict,
    progress_cb,
    default_quality: str = 'highest',
    *,
    download_video_fn=download_video,
) -> None:
    """Dispatch an item download to image/Live Photo, audio stream, DASH mux, or direct video."""
    images = list(data.get('images') or [])
    caption_text = data.get('caption_text') or ''
    convert_webp = bool(data.get('convert_webp'))
    video_urls = [u for u in (data.get('video_url') or '', *(data.get('backup_urls') or [])) if u]
    audio_urls = [u for u in (data.get('audio_url') or '', *(data.get('audio_backup_urls') or [])) if u]

    try:
        if data.get('lazy_resolve') and platform and hasattr(platform, 'resolve_download_media'):
            resolved = platform.resolve_download_media(
                data,
                cookies,
                quality_preference=data.get('quality_preference') or default_quality,
            )
            video_urls = [u for u in (resolved.get('video_urls') or []) if u]
            audio_urls = [u for u in (resolved.get('audio_urls') or []) if u]
            if resolved.get('images'):
                images = list(resolved['images'])
                data['images'] = images
                data['media_type'] = 'image'
                if str(data.get('filepath', '')).lower().endswith('.mp4'):
                    data['filepath'] = os.path.splitext(data['filepath'])[0]
            if resolved.get('caption_text'):
                caption_text = resolved['caption_text']
                data['caption_text'] = caption_text

        if data.get('media_type') == 'image' and images:
            if convert_webp:
                download_images(images, data['filepath'], headers, progress_cb, convert_non_standard=True)
            else:
                download_images(images, data['filepath'], headers, progress_cb)
            if data.get('save_caption') and caption_text:
                save_caption_file(caption_text, data['filepath'], is_folder=True)
            return

        if data.get('media_type') == 'audio':
            urls = audio_urls or video_urls
            prefer_audio_stream = bool(getattr(platform, 'prefer_audio_stream_downloader', False))
            if prefer_audio_stream or data.get('audio_format') == 'm4a' or len(urls) > 1:
                download_audio_stream(
                    urls,
                    data['filepath'],
                    headers,
                    target_format=data.get('audio_format') or 'mp3',
                    progress_callback=progress_cb,
                )
            else:
                download_video_fn(urls[0] if urls else data['video_url'], data['filepath'], headers, progress_cb)
            return

        if video_urls and audio_urls:
            download_dash_video(video_urls, audio_urls, data['filepath'], headers, progress_cb)
        else:
            download_video_fn(video_urls[0] if video_urls else data['video_url'], data['filepath'], headers, progress_cb)

        if data.get('save_caption') and caption_text:
            save_caption_file(caption_text, data['filepath'], is_folder=False)
    except Exception as exc:
        status_code = getattr(exc, 'status_code', None)
        if status_code is None and getattr(exc, 'response', None) is not None:
            status_code = getattr(exc.response, 'status_code', None)
        logger.error(
            '媒体下载执行异常: platform=%s, media_type=%s, filepath=%s, '
            'video_url=%s, audio_url=%s, images=%d, exc_type=%s, status_code=%s, detail=%s',
            data.get('platform') or getattr(platform, 'name', ''),
            data.get('media_type') or 'video',
            data.get('filepath', ''),
            video_urls[0] if video_urls else data.get('video_url', ''),
            audio_urls[0] if audio_urls else data.get('audio_url', ''),
            len(images),
            type(exc).__name__,
            status_code,
            exc,
            exc_info=True,
        )
        raise


def is_video_download(data: dict) -> bool:
    """Return True when the completed item counts as a video download."""
    media_type = data.get('media_type')
    return media_type == 'video' or (media_type is None and str(data.get('filepath', '')).lower().endswith('.mp4'))


def resolve_open_target(success_dirs: list, success_paths: list, default_dir: str) -> tuple:
    """Determine (display_dir, open_target) for opening the downloaded location."""
    if not success_dirs:
        return '', ''
    display_dir = success_dirs[0] if len(success_dirs) == 1 else default_dir
    display_dir = os.path.normpath(display_dir) if display_dir else ''
    if len(success_paths) == 1:
        single_path = os.path.normpath(success_paths[0])
        if os.path.isfile(single_path):
            return display_dir, single_path
    return display_dir, display_dir


def open_path_in_explorer(path: str) -> None:
    """Open a file (selected) or folder in Windows Explorer."""
    if not path:
        return
    norm_path = os.path.normpath(path)
    if os.path.isfile(norm_path):
        subprocess.Popen(['explorer', '/select,', norm_path])
    elif os.path.exists(norm_path):
        subprocess.Popen(['explorer', norm_path])
    else:
        parent = os.path.dirname(norm_path)
        if parent and os.path.exists(parent):
            subprocess.Popen(['explorer', parent])
