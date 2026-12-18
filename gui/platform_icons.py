"""Inline SVG brand badge icons for supported platforms."""

from PyQt5.QtCore import QByteArray, QRectF, Qt
from PyQt5.QtGui import QIcon, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer
from qfluentwidgets import FluentIconBase, Theme

_DOUYIN_PATH = (
    'M19.321 5.562a5 5 0 0 1-.443-.258a6.2 6.2 0 0 1-1.137-.966'
    'c-.849-.971-1.166-1.956-1.282-2.645h.004c-.097-.573-.057-.943-.05-.943'
    'h-3.865v14.943q.002.3-.008.595l-.004.073q0 .016-.003.033v.009'
    'a3.28 3.28 0 0 1-1.65 2.604a3.2 3.2 0 0 1-1.6.422'
    'c-1.8 0-3.26-1.468-3.26-3.281s1.46-3.282 3.26-3.282'
    'c.341 0 .68.054 1.004.16l.005-3.936a7.18 7.18 0 0 0-5.532 1.62'
    'a7.6 7.6 0 0 0-1.655 2.04c-.163.281-.779 1.412-.853 3.246'
    'c-.047 1.04.266 2.12.415 2.565v.01c.093.262.457 1.158 1.049 1.913'
    'a7.9 7.9 0 0 0 1.674 1.58v-.01l.009.01c1.87 1.27 3.945 1.187 3.945 1.187'
    'c.359-.015 1.562 0 2.928-.647c1.515-.718 2.377-1.787 2.377-1.787'
    'a7.4 7.4 0 0 0 1.296-2.153c.35-.92.466-2.022.466-2.462V8.273'
    'c.047.028.672.441.672.441s.9.577 2.303.952'
    'c1.006.267 2.363.324 2.363.324V6.153c-.475.052-1.44-.098-2.429-.59z'
)

_BILIBILI_PATH = (
    'M17.813 4.653h.854c1.51.054 2.769.578 3.773 1.574 1.004.995 1.524 2.249 '
    '1.56 3.76v7.36c-.036 1.51-.556 2.769-1.56 3.773s-2.262 1.524-3.773 1.56'
    'H5.333c-1.51-.036-2.769-.556-3.773-1.56S.036 18.858 0 17.347v-7.36'
    'c.036-1.511.556-2.765 1.56-3.76 1.004-.996 2.262-1.52 3.773-1.574h.774'
    'l-1.174-1.12a1.234 1.234 0 0 1-.373-.906c0-.356.124-.658.373-.907'
    'l.027-.027c.267-.249.573-.373.92-.373.347 0 .653.124.92.373L9.653 4.44'
    'c.071.071.134.142.187.213h4.267a.836.836 0 0 1 .16-.213l2.853-2.747'
    'c.267-.249.573-.373.92-.373.347 0 .662.151.929.4.267.249.391.551.391.907'
    ' 0 .355-.124.657-.373.906zM5.333 7.24c-.746.018-1.373.276-1.88.773'
    '-.506.498-.769 1.13-.786 1.894v7.52c.017.764.28 1.395.786 1.893'
    '.507.498 1.134.756 1.88.773h13.334c.746-.017 1.373-.275 1.88-.773'
    '.506-.498.769-1.129.786-1.893v-7.52c-.017-.765-.28-1.396-.786-1.894'
    '-.507-.497-1.134-.755-1.88-.773zM8 11.107c.373 0 .684.124.933.373'
    '.25.249.383.569.4.96v1.173c-.017.391-.15.711-.4.96-.249.25-.56.374'
    '-.933.374s-.684-.125-.933-.374c-.25-.249-.383-.569-.4-.96V12.44'
    'c0-.373.129-.689.386-.947.258-.257.574-.386.947-.386zm8 0c.373 0 '
    '.684.124.933.373.25.249.383.569.4.96v1.173c-.017.391-.15.711-.4.96'
    '-.249.25-.56.374-.933.374s-.684-.125-.933-.374c-.25-.249-.383-.569'
    '-.4-.96V12.44c0-.373.129-.689.386-.947.258-.257.574-.386.947-.386z'
)

DOUYIN_BADGE_SVG = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect x="1" y="1" width="30" height="30" rx="7.5" fill="#161823"/>
  <g transform="translate(4.8, 4.4) scale(0.93)">
    <path fill="#25F4EE" transform="translate(-0.9, -0.65)" d="{_DOUYIN_PATH}"/>
    <path fill="#FE2C55" transform="translate(0.9, 0.65)" d="{_DOUYIN_PATH}"/>
    <path fill="#FFFFFF" d="{_DOUYIN_PATH}"/>
  </g>
</svg>'''

BILIBILI_BADGE_SVG = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect x="1" y="1" width="30" height="30" rx="7.5" fill="#FB7299"/>
  <g transform="translate(4.6, 4.4) scale(0.95)">
    <path fill="#FFFFFF" d="{_BILIBILI_PATH}"/>
  </g>
</svg>'''

XIAOHONGSHU_BADGE_SVG = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect x="1" y="1" width="30" height="30" rx="7.5" fill="#FF2442"/>
  <text x="16" y="19.4" text-anchor="middle" fill="#FFFFFF"
        font-family="Microsoft YaHei" font-size="8.5" font-weight="700">小红书</text>
</svg>'''

KUAISHOU_BADGE_SVG = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect x="1" y="1" width="30" height="30" rx="7.5" fill="#FF4906"/>
  <circle cx="11.2" cy="11.2" r="4.1" fill="#FFFFFF"/>
  <circle cx="11.2" cy="11.2" r="1.5" fill="#FF4906"/>
  <circle cx="19.8" cy="10.6" r="4.6" fill="#FFFFFF"/>
  <circle cx="19.8" cy="10.6" r="1.7" fill="#FF4906"/>
  <rect x="7.4" y="15.2" width="14.2" height="9.2" rx="2.6" fill="#FFFFFF"/>
  <path fill="#FFFFFF" d="M21.2 17.5 L25.6 15.2 C26.2 14.9 26.8 15.3 26.8 16.0 L26.8 23.6 C26.8 24.3 26.2 24.7 25.6 24.4 L21.2 22.1 Z"/>
</svg>'''


class InlineSvgIcon(FluentIconBase):
    """Vector FluentIconBase rendered directly from inline UTF-8 SVG markup."""

    def __init__(self, svg_markup: str):
        super().__init__()
        self._svg_bytes = QByteArray(svg_markup.encode('utf-8'))
        self._renderer = None

    def path(self, theme=Theme.AUTO) -> str:
        return ''

    def render(self, painter, rect, theme=Theme.AUTO, indexes=None, **attributes):
        if self._renderer is None:
            self._renderer = QSvgRenderer(self._svg_bytes)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        self._renderer.render(painter, QRectF(rect))
        painter.restore()

    def icon(self, theme=Theme.AUTO, color=None) -> QIcon:
        qicon = QIcon()
        for size in (16, 20, 24, 32, 48):
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            self.render(painter, QRectF(0, 0, size, size), theme=theme)
            painter.end()
            qicon.addPixmap(pixmap)
        return qicon


DOUYIN_ICON = InlineSvgIcon(DOUYIN_BADGE_SVG)
BILIBILI_ICON = InlineSvgIcon(BILIBILI_BADGE_SVG)
XIAOHONGSHU_ICON = InlineSvgIcon(XIAOHONGSHU_BADGE_SVG)
KUAISHOU_ICON = InlineSvgIcon(KUAISHOU_BADGE_SVG)
