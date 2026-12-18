"""Centralized GUI registry describing each platform's icon, tab, and login UX."""

from dataclasses import dataclass
from typing import Any, Optional, Type

from gui.bilibili_download_tab import BilibiliDownloadTab
from gui.bilibili_qr_dialog import BilibiliQrLoginDialog
from gui.download_tab import DownloadTab
from gui.kuaishou_download_tab import KuaishouDownloadTab
from gui.platform_icons import (
    BILIBILI_ICON,
    DOUYIN_ICON,
    KUAISHOU_ICON,
    XIAOHONGSHU_ICON,
)
from gui.xiaohongshu_download_tab import XiaohongshuDownloadTab


@dataclass(frozen=True)
class PlatformUiSpec:
    name: str
    nav_title: str
    attr_name: str
    icon: Any
    tab_cls: Type[DownloadTab]
    login_hint: str
    in_app_qr_dialog_cls: Optional[type] = None
    has_login_badge: bool = False


PLATFORM_UI_REGISTRY = {
    'douyin': PlatformUiSpec(
        name='douyin',
        nav_title='抖音下载',
        attr_name='download_tab',
        icon=DOUYIN_ICON,
        tab_cls=DownloadTab,
        login_hint=(
            '1. 点击“浏览器扫码登录”按钮\n'
            '2. 软件会用本机 Edge 或 Chrome 打开抖音登录页\n'
            '3. 使用抖音 App 扫描二维码\n'
            '4. 登录成功后 Cookie 将自动保存，窗口自动关闭'
        ),
    ),
    'bilibili': PlatformUiSpec(
        name='bilibili',
        nav_title='B站下载',
        attr_name='bilibili_download_tab',
        icon=BILIBILI_ICON,
        tab_cls=BilibiliDownloadTab,
        login_hint=(
            '1. 点击“软件内扫码登录”按钮，软件内将直接弹出 B 站登录二维码\n'
            '2. 使用手机「哔哩哔哩」App 扫描二维码并在手机上确认登录\n'
            '3. 无需打开外部浏览器，登录成功后 Cookie 将自动保存\n'
            '4. 登录后可解析下载 1080P / 4K 高清视频、多P分集、合集、UP主主页及番剧'
        ),
        in_app_qr_dialog_cls=BilibiliQrLoginDialog,
        has_login_badge=True,
    ),
    'xiaohongshu': PlatformUiSpec(
        name='xiaohongshu',
        nav_title='小红书下载',
        attr_name='xiaohongshu_download_tab',
        icon=XIAOHONGSHU_ICON,
        tab_cls=XiaohongshuDownloadTab,
        login_hint=(
            '1. 点击“浏览器扫码登录”按钮\n'
            '2. 软件会用本机 Edge 或 Chrome 打开小红书网页版\n'
            '3. 使用手机「小红书」App 扫描二维码并确认登录\n'
            '4. 登录成功后 Cookie 将自动保存，窗口自动关闭；登录后可解析笔记与博主主页全部作品'
        ),
        has_login_badge=True,
    ),
    'kuaishou': PlatformUiSpec(
        name='kuaishou',
        nav_title='快手下载',
        attr_name='kuaishou_download_tab',
        icon=KUAISHOU_ICON,
        tab_cls=KuaishouDownloadTab,
        login_hint=(
            '1. 点击“浏览器扫码登录”按钮\n'
            '2. 软件会用本机 Edge 或 Chrome 打开快手网页版\n'
            '3. 使用手机「快手」App 扫描二维码并确认登录\n'
            '4. 登录成功后 Cookie 将自动保存，窗口自动关闭；登录后可解析单作品、图文、合集与博主主页'
        ),
        has_login_badge=True,
    ),
}


def get_platform_ui_spec(platform_name: str) -> Optional[PlatformUiSpec]:
    return PLATFORM_UI_REGISTRY.get(platform_name)
