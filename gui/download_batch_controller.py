"""Download batch state, thread-pool management, and single-task execution helpers."""

import logging
import os
from concurrent.futures import ThreadPoolExecutor

from core.cookie_manager import load_cookies
from core.download_runner import (
    build_platform_headers,
    execute_media_download,
    is_video_download,
    make_throttled_progress_cb,
    renumber_download_items,
    resolve_open_target,
)

logger = logging.getLogger(__name__)


def clamp_max_concurrent(settings: dict) -> int:
    """Extract and clamp max_concurrent setting into [1, 10]."""
    try:
        value = int((settings or {}).get('max_concurrent', 2))
    except (TypeError, ValueError):
        value = 2
    return max(1, min(value, 10))


class DownloadBatchController:
    """Encapsulates concurrent executor lifecycle and per-batch progress/result state."""

    def __init__(self, initial_settings: dict):
        self.max_workers = clamp_max_concurrent(initial_settings)
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers)
        self.done_count = 0
        self.total_count = 0
        self.success_count = 0
        self.failed_count = 0
        self.summary_shown = False
        self.dl_progress = {}
        self.success_dirs = []
        self.success_paths = []
        self.batch_label = '全部下载'
        self.failed_diagnoses = []

    def sync_workers(self, settings: dict) -> int:
        max_workers = clamp_max_concurrent(settings)
        if max_workers != self.max_workers:
            old_executor = self.executor
            self.max_workers = max_workers
            self.executor = ThreadPoolExecutor(max_workers=self.max_workers)
            old_executor.shutdown(wait=False, cancel_futures=False)
        return self.max_workers

    def begin_batch(self, iids, batch_label, item_data_map, platforms, *, renumber=True, cookies_loader=load_cookies):
        self.total_count = len(iids)
        self.done_count = 0
        self.success_count = 0
        self.failed_count = 0
        self.summary_shown = False
        self.dl_progress = {iid: {'down': 0, 'total': 0} for iid in iids}
        self.success_dirs = []
        self.success_paths = []
        self.batch_label = batch_label
        self.failed_diagnoses = []

        if renumber:
            renumber_download_items(item_data_map, iids)
        return build_platform_headers(item_data_map, iids, platforms, cookies_loader)

    def submit(self, fn, *args, **kwargs):
        return self.executor.submit(fn, *args, **kwargs)

    def record_progress(self, iid: str, downloaded, total) -> str:
        self.dl_progress[iid] = {'down': downloaded, 'total': total}
        return f'{int(downloaded * 100 / total)}%' if total else ''

    def record_done(self, filepath: str) -> tuple:
        self.done_count += 1
        self.success_count += 1
        if filepath:
            self.success_paths.append(filepath)
        download_dir = filepath if os.path.isdir(filepath) else os.path.dirname(filepath)
        if download_dir and download_dir not in self.success_dirs:
            self.success_dirs.append(download_dir)
        return self._batch_progress_state(all_succeeded_label=True)

    def record_failed(self, diagnosis) -> tuple:
        self.failed_diagnoses.append(diagnosis)
        self.done_count += 1
        self.failed_count += 1
        return self._batch_progress_state(all_succeeded_label=False)

    def _batch_progress_state(self, *, all_succeeded_label: bool) -> tuple:
        done = self.done_count
        pct = int(done * 100 / self.total_count) if self.total_count else 100
        if done >= self.total_count:
            if self.batch_label == '失败重试':
                status = f'失败重试完成 ({done} 个)'
            elif all_succeeded_label:
                status = f'全部下载完成 ({done} 个)'
            else:
                status = f'下载完成 ({done} 个)'
            return True, 100, status
        return False, pct, f'完成 {done}/{self.total_count} 个'

    def resolve_open_target(self, default_dir: str) -> tuple:
        return resolve_open_target(self.success_dirs, self.success_paths, default_dir)

    def clear_progress(self) -> None:
        self.dl_progress = {}

    def shutdown(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=False)


def run_single_download_task(
    iid: str,
    data: dict,
    headers,
    platforms: dict,
    *,
    default_quality: str,
    download_video_fn,
    on_started,
    on_progress,
    on_done,
    on_failed,
    download_success_callback=None,
    cookies_loader=load_cookies,
) -> None:
    """Execute one download task inside a worker thread and report via callbacks."""
    title_trunc = data['title'][:30]
    on_started(iid)
    progress_cb = make_throttled_progress_cb(
        lambda downloaded, total: on_progress(iid, downloaded, total, title_trunc)
    )
    try:
        platform = platforms.get(data['platform'])
        cookies = cookies_loader(platform.name) if platform else {}
        if not headers and platform:
            headers = platform.build_download_headers(cookies or {})
        execute_media_download(
            data, platform, cookies or {}, headers or {}, progress_cb,
            default_quality=default_quality, download_video_fn=download_video_fn,
        )
        if is_video_download(data) and download_success_callback is not None:
            try:
                download_success_callback()
            except Exception:
                logger.warning('视频下载已完成，但本机统计记录暂未保存')
        on_done(iid, title_trunc, data['filepath'])
    except Exception as exc:
        logger.error(
            '下载任务失败: platform=%s, title=%s, filepath=%s, exc_type=%s, detail=%s',
            data.get('platform', ''), title_trunc, data.get('filepath', ''),
            type(exc).__name__, exc, exc_info=True,
        )
        on_failed(iid, title_trunc, str(exc))
