#!/usr/bin/env python3
"""
抖音视频下载器 CLI 入口（复用 core 与 platforms.douyin 公共实现）。

使用方法:
  python douyin_downloader.py
"""

import os
import sys

from core.browser_login import perform_browser_login as _perform_browser_login
from core.chromedriver_util import ensure_chromedriver  # noqa: F401 - re-exported for legacy CLI compatibility
from core.cookie_manager import (
    load_cookies as _load_platform_cookies,
    save_cookies as _save_platform_cookies,
)
from core.downloader import download_video as _core_download_video
from core.paths import runtime_path
from platforms.douyin import api as douyin_api
from platforms.douyin import url_parser as douyin_url_parser
from platforms.douyin.platform import DouyinPlatform

COOKIES_FILE = runtime_path('cookies', 'douyin_cookies.txt')
DOWNLOAD_DIR = runtime_path('downloads')

_PLATFORM = DouyinPlatform()


def load_cookies(_filepath=None):
    """加载已保存的抖音 Cookie。"""
    return _load_platform_cookies(_PLATFORM.name)


def save_cookies_to_file(cookies, _filepath=None):
    """将 Cookie 列表持久化到 Netscape 文件。"""
    path = _save_platform_cookies(cookies, _PLATFORM.name)
    print(f'[OK] Cookie 已保存到 {path}')
    return path


def perform_browser_login():
    """打开浏览器扫码登录并保存抖音 Cookie。"""
    return _perform_browser_login(_PLATFORM, status_callback=print)


def try_load_or_login():
    """优先复用本地 Cookie，失效或缺失时引导扫码登录。"""
    cookies = load_cookies()
    if cookies and any(cookies.get(name) for name in _PLATFORM.session_cookie_names):
        print(f'[OK] 已加载 {len(cookies)} 个 cookie')
        return cookies

    print('[*] 未找到有效 Cookie，需要登录抖音账号')
    for attempt in range(3):
        cookies = perform_browser_login()
        if cookies:
            print(f'[OK] 登录成功，已获取 {len(cookies)} 个 cookie')
            return cookies
        if attempt < 2:
            print('[*] 重试前请确保已在浏览器中完成扫码登录')
    print('[!] 多次登录失败，请确认已安装 Edge 或 Chrome 后重试')
    sys.exit(1)


def extract_aweme_id(url):
    """从抖音链接或分享文案中提取作品 ID。"""
    resolved = _PLATFORM.resolve_short_url(url) or url
    return douyin_url_parser.extract_aweme_id(resolved)


def generate_abogus(params_str, user_agent):
    """生成抖音 a_bogus 签名参数串。"""
    return douyin_api.generate_abogus(params_str, user_agent)


def build_params(aweme_id):
    """构建抖音详情 API 请求参数。"""
    return douyin_api.build_params(aweme_id)


def sanitize_filename(name):
    """清理文件名中的非法字符。"""
    return douyin_url_parser.sanitize_filename(name)


def download_video(video_url, filepath, headers):
    """流式下载视频并在终端输出进度。"""
    def _cli_progress(downloaded, total):
        if total:
            pct = downloaded * 100 // total
            print(f'\r  下载进度: {pct}% ({downloaded // 1024 ** 2}MB/{total // 1024 ** 2}MB)', end='')

    size = _core_download_video(video_url, filepath, headers, progress_callback=_cli_progress)
    print()
    return size


def main():
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    print('=' * 50)
    print('  抖音视频下载器')
    print('=' * 50)
    print()

    cookies = try_load_or_login()
    headers = _PLATFORM.build_download_headers(cookies)
    print()

    while True:
        raw = input('>> 粘贴抖音分享链接 (q 退出) > ').strip()
        if raw.lower() in ('q', 'quit', 'exit', ''):
            print('再见!')
            break

        aweme_id = extract_aweme_id(raw)
        if not aweme_id:
            print('[!] 无法识别链接，请粘贴抖音分享链接（例如 https://v.douyin.com/xxxx/）')
            continue

        print(f'[*] 视频 ID: {aweme_id}，正在解析...')
        try:
            info = _PLATFORM.get_video_info(aweme_id, cookies)
        except Exception as exc:
            print(f'[!] 解析失败: {exc}')
            continue

        if not info.video_url:
            print('[!] 未找到视频下载链接')
            continue

        filename = f'{sanitize_filename(info.title)}_{aweme_id}.mp4'
        filepath = os.path.join(DOWNLOAD_DIR, filename)
        print(f'[*] 标题: {info.title[:60]}')
        try:
            size = download_video(info.video_url, filepath, headers)
            print(f'[OK] 下载完成: {filepath} ({size / 1024 / 1024:.1f} MB)')
        except Exception as exc:
            print(f'[!] 下载失败: {exc}')
        print()


if __name__ == '__main__':
    main()
