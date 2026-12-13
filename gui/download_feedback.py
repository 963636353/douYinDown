"""Download queue item builder, summary dialog, and toast helpers."""

import os

from qfluentwidgets import InfoBar, InfoBarPosition, MessageBox

from core.error_diagnosis import summarize_failures
from gui.compact_style import apply_compact_style


def build_queue_item_spec(
    info,
    dl_dir: str,
    media_type: str,
    audio_format: str,
    quality_options_fn,
    select_quality_fn,
) -> dict:
    """Convert a parsed VideoInfo into normalized display, filepath & queue metadata."""
    images = list(getattr(info, 'images', None) or [])
    extra = info.extra or {}
    subdir = (extra.get('subdir') or '').strip()
    target_dir = os.path.join(dl_dir, subdir) if subdir else dl_dir
    lazy_resolve = bool(extra.get('lazy_resolve'))
    selected_quality = {}

    if media_type == 'audio' and (info.audio_url or lazy_resolve):
        url = info.audio_url or ''
        ext = f'.{audio_format}'
        quality_options = [{'label': '音频', 'url': url}]
        filename = extra.get('filename', f'{info.video_id}{ext}')
        base = os.path.splitext(filename)[0]
        filepath = os.path.join(target_dir, base + ext)
        display_filename = f'[{subdir}] {base + ext}' if subdir else base + ext
        item_media_type = 'audio'
        preserve_filename = bool(extra.get('preserve_filename'))
        item_images = []
    elif images or (lazy_resolve and extra.get('media_type') == 'image'):
        folder_name = extra.get('image_folder') or os.path.splitext(
            extra.get('filename', info.video_id)
        )[0]
        filepath = os.path.join(target_dir, folder_name)
        if images:
            live_count = sum(1 for item in images if getattr(item, 'live_video_url', None))
            tag = f'实况图 {len(images)}张/{live_count}动图' if live_count else f'图文 {len(images)}张'
            url = images[0].url
        else:
            tag = '图文'
            url = ''
        display_filename = f'[{subdir}] [{tag}] {folder_name}' if subdir else f'[{tag}] {folder_name}'
        quality_options = [{'label': tag, 'url': url}]
        item_media_type = 'image'
        preserve_filename = True
        item_images = images
    else:
        quality_options = quality_options_fn(info)
        selected_quality = select_quality_fn(quality_options)
        url = selected_quality.get('url', '')
        ext = '.mp4'
        filename = extra.get('filename', f'{info.video_id}{ext}')
        base = os.path.splitext(filename)[0]
        filepath = os.path.join(target_dir, base + ext)
        display_filename = f'[{subdir}] {base + ext}' if subdir else filename
        item_media_type = extra.get('media_type', 'video')
        preserve_filename = bool(extra.get('preserve_filename'))
        item_images = []

    return {
        'display_filename': display_filename,
        'video_url': url,
        'filepath': filepath,
        'quality_options': quality_options,
        'media_type': item_media_type,
        'subdir': subdir,
        'preserve_filename': preserve_filename,
        'audio_format': audio_format,
        'selected_quality': selected_quality,
        'images': item_images,
        'extra': extra,
    }


def show_download_summary_dialog(
    parent,
    total: int,
    success: int,
    failed: int,
    *,
    display_dir: str = '',
    failed_diagnoses: list = None,
) -> bool:
    """Display batch download summary with an optional 'Open Folder' primary action."""
    if success == 0 and failed > 0:
        title = '下载失败'
    elif success > 0 and failed > 0:
        title = '下载完成（部分失败）'
    else:
        title = '下载完成'

    lines = [f'此次下载任务 {total} 个', f'成功 {success} 个', f'失败 {failed} 个']
    if success > 0 and display_dir:
        lines.append(f'保存位置：{display_dir}')
    if failed > 0 and failed_diagnoses:
        _headline, detail, _act, _lbl = summarize_failures(failed_diagnoses)
        lines.append('')
        lines.append(detail)
        lines.append('提示：双击或右键列表中的“失败”项可查看单条详细原因。')

    dialog = MessageBox(title, '\n'.join(lines), parent)
    can_open = bool(success > 0 and display_dir)
    try:
        if can_open:
            dialog.yesButton.setText('打开所在文件夹')
            dialog.cancelButton.setText('确定')
        else:
            dialog.hideCancelButton()
            dialog.yesButton.setText('确定')
        apply_compact_style(dialog)
        accepted = bool(dialog.exec())
    finally:
        dialog.deleteLater()
    return bool(can_open and accepted)


def show_toast(parent, level: str, title: str, content: str) -> None:
    """Show a top-right Fluent InfoBar toast ('error', 'warning', or 'info')."""
    if level == 'error':
        InfoBar.error(
            title=title, content=content, parent=parent,
            position=InfoBarPosition.TOP_RIGHT, duration=3000,
        )
    elif level == 'warning':
        InfoBar.warning(
            title=title, content=content, parent=parent,
            position=InfoBarPosition.TOP_RIGHT, duration=2500,
        )
    else:
        InfoBar.info(
            title=title, content=content, parent=parent,
            position=InfoBarPosition.TOP_RIGHT, duration=2200,
        )
