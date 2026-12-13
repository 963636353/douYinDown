import os
import time
import requests
from typing import Callable, Optional

from core.media_postprocess import convert_non_standard_image_to_jpg, save_caption_file  # noqa: F401

ProgressCallback = Callable[[int, int], None]


def download_video(
    video_url: str,
    filepath: str,
    headers: dict,
    progress_callback: Optional[ProgressCallback] = None,
) -> int:
    """Stream-download a video file with optional progress reporting.

    Args:
        video_url: Direct download URL.
        filepath: Local path to save to.
        headers: HTTP headers for the request.
        progress_callback: Called as cb(downloaded_bytes, total_bytes).

    Returns:
        Total bytes downloaded.
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    start = time.time()
    r = requests.get(video_url, headers=headers, stream=True, timeout=60)
    if r.status_code != 200:
        raise Exception(f'下载失败: HTTP {r.status_code}')

    total = int(r.headers.get('Content-Length', 0))
    downloaded = 0

    with open(filepath, 'wb') as f:
        for chunk in r.iter_content(chunk_size=65536):
            if chunk:
                f.write(chunk)
                downloaded += len(chunk)
                if progress_callback:
                    progress_callback(downloaded, total)

    elapsed = time.time() - start
    speed = downloaded / elapsed / 1024 / 1024 if elapsed > 0 else 0
    print(f'   完成 (速度: {speed:.1f} MB/s)')
    return downloaded


_IMAGE_CONTENT_TYPES = {
    'image/jpeg': '.jpg',
    'image/jpg': '.jpg',
    'image/png': '.png',
    'image/webp': '.webp',
    'image/gif': '.gif',
    'image/heic': '.heic',
    'image/avif': '.avif',
}


def _ext_from_response(response, fallback: str) -> str:
    content_type = (response.headers.get('Content-Type') or '').split(';', 1)[0].strip().lower()
    return _IMAGE_CONTENT_TYPES.get(content_type, fallback)


def _download_with_fallback(urls, dest_base: str, default_ext: str, headers: dict, detect_ext: bool = False) -> str:
    candidates = [u for u in urls if u]
    if not candidates:
        raise Exception('缺少有效下载地址')

    last_error = None
    for attempt in range(2):
        for url in candidates:
            part_path = f'{dest_base}{default_ext}.part'
            try:
                with requests.get(url, headers=headers, stream=True, timeout=30) as resp:
                    if resp.status_code != 200:
                        raise Exception(f'HTTP {resp.status_code}')
                    ext = _ext_from_response(resp, default_ext) if detect_ext else default_ext
                    final_path = f'{dest_base}{ext}'
                    with open(part_path, 'wb') as out:
                        for chunk in resp.iter_content(chunk_size=65536):
                            if chunk:
                                out.write(chunk)
                os.replace(part_path, final_path)
                return final_path
            except Exception as exc:
                last_error = exc
                if os.path.exists(part_path):
                    try:
                        os.remove(part_path)
                    except OSError:
                        pass
        if attempt == 0:
            time.sleep(0.5)

    raise Exception(f'文件下载失败: {last_error}')


def download_images(
    image_items,
    target_dir: str,
    headers: dict,
    progress_callback: Optional[ProgressCallback] = None,
    *,
    convert_non_standard: bool = False,
) -> list:
    """Download all images (and optional Live Photo videos) into target_dir."""
    if not image_items:
        raise Exception('没有可下载的图片')

    os.makedirs(target_dir, exist_ok=True)
    total_files = sum(1 + (1 if getattr(item, 'live_video_url', None) else 0) for item in image_items)
    pad_width = max(2, len(str(len(image_items))))
    completed = 0
    saved_paths = []

    for index, item in enumerate(image_items, start=1):
        prefix = f'{index:0{pad_width}d}'
        img_urls = [item.url, *(getattr(item, 'backup_urls', None) or [])]
        img_path = _download_with_fallback(
            img_urls,
            os.path.join(target_dir, prefix),
            getattr(item, 'ext', '.jpg') or '.jpg',
            headers,
            detect_ext=True,
        )
        if convert_non_standard:
            img_path = convert_non_standard_image_to_jpg(img_path)
        saved_paths.append(img_path)
        completed += 1
        if progress_callback:
            progress_callback(completed, total_files)

        live_url = getattr(item, 'live_video_url', None)
        if live_url:
            live_urls = [live_url, *(getattr(item, 'live_video_backup_urls', None) or [])]
            live_path = _download_with_fallback(
                live_urls,
                os.path.join(target_dir, f'{prefix}_live'),
                '.mp4',
                headers,
                detect_ext=False,
            )
            saved_paths.append(live_path)
            completed += 1
            if progress_callback:
                progress_callback(completed, total_files)

    return saved_paths


def _stream_to_file_with_fallback(
    urls,
    dest_path: str,
    headers: dict,
    progress_callback: Optional[ProgressCallback] = None,
    timeout: int = 60,
) -> int:
    candidates = [u for u in (urls or []) if u]
    if not candidates:
        raise Exception('缺少有效下载地址')

    parent = os.path.dirname(dest_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    last_error = None
    for attempt in range(2):
        for url in candidates:
            part_path = f'{dest_path}.part'
            try:
                with requests.get(url, headers=headers, stream=True, timeout=timeout) as resp:
                    if resp.status_code not in (200, 206):
                        raise Exception(f'下载失败: HTTP {resp.status_code}')
                    total = int(resp.headers.get('Content-Length', 0))
                    downloaded = 0
                    with open(part_path, 'wb') as out:
                        for chunk in resp.iter_content(chunk_size=65536):
                            if chunk:
                                out.write(chunk)
                                downloaded += len(chunk)
                                if progress_callback:
                                    progress_callback(downloaded, total)
                os.replace(part_path, dest_path)
                return downloaded
            except Exception as exc:
                last_error = exc
                if os.path.exists(part_path):
                    try:
                        os.remove(part_path)
                    except OSError:
                        pass
        if attempt == 0:
            time.sleep(0.5)

    raise Exception(f'下载失败: {last_error}')


def _safe_remove(path: str) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def download_dash_video(
    video_urls,
    audio_urls,
    filepath: str,
    headers: dict,
    progress_callback: Optional[ProgressCallback] = None,
) -> int:
    """Download separate DASH video & audio tracks and mux losslessly via FFmpeg."""
    from core.ffmpeg_util import merge_audio_video, require_ffmpeg

    require_ffmpeg()
    video_tmp = f'{filepath}.video.m4s'
    audio_tmp = f'{filepath}.audio.m4s'

    def _video_cb(done, total):
        if progress_callback and total:
            progress_callback(int(done * 82 / total), 100)

    def _audio_cb(done, total):
        if progress_callback and total:
            progress_callback(82 + int(done * 14 / total), 100)

    try:
        v_bytes = _stream_to_file_with_fallback(video_urls, video_tmp, headers, _video_cb)
        a_bytes = _stream_to_file_with_fallback(audio_urls, audio_tmp, headers, _audio_cb)
        merge_audio_video(video_tmp, audio_tmp, filepath)
        if progress_callback:
            progress_callback(100, 100)
        return v_bytes + a_bytes
    finally:
        _safe_remove(video_tmp)
        _safe_remove(audio_tmp)


def download_audio_stream(
    audio_urls,
    filepath: str,
    headers: dict,
    target_format: str = 'm4a',
    progress_callback: Optional[ProgressCallback] = None,
) -> int:
    """Download an audio stream as original .m4a or transcode to .mp3 via FFmpeg."""
    fmt = (target_format or 'm4a').lower().lstrip('.')
    if fmt != 'mp3':
        return _stream_to_file_with_fallback(audio_urls, filepath, headers, progress_callback)

    from core.ffmpeg_util import convert_audio_to_mp3, require_ffmpeg

    require_ffmpeg()
    raw_tmp = f'{filepath}.raw.m4a'

    def _dl_cb(done, total):
        if progress_callback and total:
            progress_callback(int(done * 90 / total), 100)

    try:
        size = _stream_to_file_with_fallback(audio_urls, raw_tmp, headers, _dl_cb)
        convert_audio_to_mp3(raw_tmp, filepath)
        if progress_callback:
            progress_callback(100, 100)
        return size
    finally:
        _safe_remove(raw_tmp)
