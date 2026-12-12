"""Structured recent software changelog entries for UI display."""

from html import escape
from typing import Sequence, Tuple

ChangelogEntry = Tuple[str, Tuple[str, ...]]

RECENT_CHANGELOG: Tuple[ChangelogEntry, ...] = (
    (
        '2026年12月12日',
        (
            '1、增加B站平台视频下载功能，支持单条视频、合集、博主主页所有作品。',
        ),
    ),
    (
        '2026年12月2日',
        (
            '1、支持合集选集、无水印图文与实况图下载、错误诊断并模块化整理代码。',
        ),
    ),
    (
        '2026年11月15日',
        (
            '1、通过 Playwright 优先启动 Edge，失败时切换到 Chrome，移除桌面端扫码时的 ChromeDriver 下载。更新登录提示、会话 Cookie 保存、打包依赖及回归测试。',
        ),
    ),
    (
        '2026年11月9日',
        (
            '1、修复登录过期导致主页分页提前结束及浏览器驱动版本匹配。',
        ),
    ),
    (
        '2026年10月20日',
        (
            '1、修复勾选下载完成打开所在文件夹选项时如果是批量下载每个视频下载完成都会打开一次的错误。',
            '2、增加清除下载列表的按钮。',
            '3、修复保存目录设置后需要重启一次电脑才生效的问题。',
        ),
    ),
)


def render_changelog_html(
    entries: Sequence[ChangelogEntry] = RECENT_CHANGELOG,
    *,
    dark: bool = False,
) -> str:
    """Format structured changelog entries into clean HTML for QTextBrowser."""
    date_color = '#4CC2FF' if dark else '#0078D4'
    body_color = '#E5E7EB' if dark else '#374151'
    blocks = []
    for idx, (date_text, lines) in enumerate(entries):
        pad_top = '0px' if idx == 0 else '8px'
        pad_bottom = '6px' if idx == len(entries) - 1 else '0px'
        items_html = '<br/>'.join(escape(line) for line in lines)
        blocks.append(
            f'<tr><td style="padding: {pad_top} 0 {pad_bottom} 0;">'
            f'<span style="color: {date_color}; font-weight: 600;">{escape(date_text)}</span><br/>'
            f'{items_html}'
            f'</td></tr>'
        )
    return (
        f'<table cellspacing="0" cellpadding="0" width="100%" '
        f'style="font-family: \'Microsoft YaHei UI\', sans-serif; '
        f'font-size: 12px; line-height: 1.5; color: {body_color};">'
        + ''.join(blocks)
        + '</table>'
    )
