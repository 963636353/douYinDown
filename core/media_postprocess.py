"""Media post-processing helpers: non-standard image conversion and note caption export."""

import os
from typing import Optional

_STANDARD_IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.gif'}


def _safe_remove(path: str) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def convert_non_standard_image_to_jpg(filepath: str) -> str:
    """Convert non-standard image formats (e.g. .webp) to high-quality .jpg; keep .jpg/.png untouched."""
    if not filepath or not os.path.isfile(filepath):
        return filepath
    root, ext = os.path.splitext(filepath)
    if ext.lower() in _STANDARD_IMAGE_EXTS:
        return filepath
    try:
        from PIL import Image
    except ImportError:
        return filepath

    jpg_path = f'{root}.jpg'
    try:
        with Image.open(filepath) as img:
            if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
                rgba = img.convert('RGBA')
                bg = Image.new('RGB', rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                rgb = bg
            else:
                rgb = img.convert('RGB')
            rgb.save(jpg_path, format='JPEG', quality=95, subsampling=0)
        if os.path.normcase(jpg_path) != os.path.normcase(filepath):
            _safe_remove(filepath)
        return jpg_path
    except Exception:
        return filepath


def save_caption_file(caption_text: str, media_filepath: str, is_folder: bool = False) -> Optional[str]:
    """Save note caption text as a UTF-8 .txt file beside a video or inside an image folder."""
    text = (caption_text or '').strip()
    if not text or not media_filepath:
        return None
    if is_folder:
        os.makedirs(media_filepath, exist_ok=True)
        txt_path = os.path.join(media_filepath, '笔记文案.txt')
    else:
        parent = os.path.dirname(media_filepath)
        if parent:
            os.makedirs(parent, exist_ok=True)
        txt_path = os.path.splitext(media_filepath)[0] + '.txt'
    with open(txt_path, 'w', encoding='utf-8') as f:
        f.write(text + '\n')
    return txt_path
