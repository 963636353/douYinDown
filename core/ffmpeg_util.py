"""FFmpeg discovery, lossless DASH muxing, and audio transcoding helpers."""

import os
import shutil
import subprocess
import sys
from typing import Optional

from core.paths import runtime_path

_CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def find_ffmpeg() -> Optional[str]:
    """Locate a usable ffmpeg binary in priority order."""
    exe_name = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    meipass = getattr(sys, '_MEIPASS', '')
    candidates = [
        runtime_path('bin', exe_name),
        os.path.join(meipass, 'bin', exe_name) if meipass else '',
        runtime_path(exe_name),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path

    try:
        import imageio_ffmpeg
        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and os.path.isfile(bundled):
            return bundled
    except Exception:
        pass

    return shutil.which('ffmpeg')


def require_ffmpeg() -> str:
    """Return path to ffmpeg or raise a user-friendly RuntimeError."""
    exe = find_ffmpeg()
    if not exe:
        raise RuntimeError(
            '未找到 FFmpeg 组件，无法合并高清音视频或转换 MP3。'
            '请重新解压完整发布包，或安装 FFmpeg 后重试。'
        )
    return exe


def _run_ffmpeg(args: list, timeout: int = 300) -> None:
    exe = require_ffmpeg()
    cmd = [exe, '-y', '-hide_banner', '-loglevel', 'error', *args]
    kwargs = {
        'stdout': subprocess.PIPE,
        'stderr': subprocess.PIPE,
        'timeout': timeout,
    }
    if sys.platform == 'win32' and _CREATE_NO_WINDOW:
        kwargs['creationflags'] = _CREATE_NO_WINDOW

    result = subprocess.run(cmd, **kwargs)
    if result.returncode != 0:
        err = (result.stderr or b'').decode('utf-8', errors='ignore').strip()
        raise RuntimeError(f'FFmpeg 处理失败: {err or f"退出码 {result.returncode}"}')


def merge_audio_video(video_path: str, audio_path: str, output_path: str) -> str:
    """Losslessly mux separate DASH video and audio tracks into an MP4 file."""
    parent = os.path.dirname(output_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_output = f'{output_path}.muxing.mp4'
    try:
        _run_ffmpeg([
            '-i', video_path,
            '-i', audio_path,
            '-c', 'copy',
            '-movflags', '+faststart',
            tmp_output,
        ])
        os.replace(tmp_output, output_path)
        return output_path
    finally:
        if os.path.exists(tmp_output):
            try:
                os.remove(tmp_output)
            except OSError:
                pass


def convert_audio_to_mp3(input_path: str, output_path: str) -> str:
    """Transcode a downloaded audio stream (e.g. .m4a) to high-quality .mp3."""
    parent = os.path.dirname(output_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_output = f'{output_path}.converting.mp3'
    try:
        _run_ffmpeg([
            '-i', input_path,
            '-vn',
            '-codec:a', 'libmp3lame',
            '-q:a', '2',
            tmp_output,
        ])
        os.replace(tmp_output, output_path)
        return output_path
    finally:
        if os.path.exists(tmp_output):
            try:
                os.remove(tmp_output)
            except OSError:
                pass
