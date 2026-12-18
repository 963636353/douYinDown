"""Intro section, changelog card, and theme styles for AuthorizationDialog."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, CaptionLabel, CardWidget, StrongBodyLabel, TextBrowser

from core.changelog import render_changelog_html

_VALUE_PILLS = (
    '✓ 持续跟进接口更新',
    '✓ 纯净无广告本地运行',
    '✓ 遇到问题可以联系作者',
)


class PaymentIntroSection(QWidget):
    """Reusable intro blurb, value pills, and scrollable changelog card."""

    def __init__(self, parent=None, *, dark: bool = False):
        super().__init__(parent)
        self._dark = dark
        self.setStyleSheet('background: transparent;')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.hint = BodyLabel(
            '抖音、B站接口经常调整，网上免费工具易失效或夹带广告。'
            '青柠坚持纯净无广告、本地运行，并由作者长期维护更新。',
            self,
        )
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(f"color: {'#D1D5DB' if dark else '#4B5563'};")
        layout.addWidget(self.hint)

        pills_row = QWidget(self)
        pills_row.setStyleSheet('background: transparent;')
        pills_layout = QHBoxLayout(pills_row)
        pills_layout.setContentsMargins(0, 0, 0, 0)
        pills_layout.setSpacing(6)
        pill_style = (
            'QLabel { background-color: rgba(76, 194, 255, 0.14); color: #7DD3FC; '
            'border: 1px solid rgba(76, 194, 255, 0.28); border-radius: 10px; '
            'padding: 2px 10px; font-size: 11px; font-weight: 500; }'
            if dark else
            'QLabel { background-color: #EEF6FC; color: #0067B8; '
            'border: 1px solid #CBE4F9; border-radius: 10px; '
            'padding: 2px 10px; font-size: 11px; font-weight: 500; }'
        )
        for text in _VALUE_PILLS:
            pill = QLabel(text, pills_row)
            pill.setStyleSheet(pill_style)
            pills_layout.addWidget(pill)
        pills_layout.addStretch(1)
        layout.addWidget(pills_row)

        self.changelog_card, self.changelog_view = self._build_changelog_card(dark)
        layout.addWidget(self.changelog_card, 1)

    def _build_changelog_card(self, dark: bool):
        card = CardWidget(self)
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        cl_layout = QVBoxLayout(card)
        cl_layout.setContentsMargins(14, 12, 14, 12)
        cl_layout.setSpacing(8)

        cl_head = QHBoxLayout()
        cl_head.setContentsMargins(0, 0, 0, 0)
        cl_head.addWidget(StrongBodyLabel('近期更新记录', card))
        cl_head.addStretch(1)
        cl_badge = CaptionLabel('持续维护 · 向下滚动查看更多', card)
        cl_badge.setStyleSheet(f"color: {'#9CA3AF' if dark else '#6B7280'};")
        cl_head.addWidget(cl_badge)
        cl_layout.addLayout(cl_head)

        view = TextBrowser(card)
        view.document().setDocumentMargin(4)
        view.setHtml(render_changelog_html(dark=dark))
        view.setOpenLinks(False)
        view.setOpenExternalLinks(False)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.setMinimumHeight(88)
        view.setMaximumHeight(148)
        view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        view.setFrameShape(QFrame.NoFrame)
        if hasattr(view, 'layer'):
            view.layer.hide()
        cl_layout.addWidget(view, 1)
        return card, view

    def apply_changelog_theme(self):
        bg = 'rgba(255, 255, 255, 0.04)' if self._dark else 'rgba(255, 255, 255, 0.92)'
        border = 'rgba(255, 255, 255, 0.10)' if self._dark else 'rgba(0, 0, 0, 0.08)'
        self.changelog_view.setStyleSheet(
            f'TextBrowser {{ background-color: {bg}; border: 1px solid {border}; '
            'border-radius: 6px; padding: 6px 8px; }'
        )


def style_secondary_button(button, *, dark: bool) -> None:
    if dark:
        button.setStyleSheet(
            'QPushButton { background-color: rgba(255,255,255,0.08); color: #F3F4F6;'
            ' border: 1px solid rgba(255,255,255,0.14); border-radius: 5px; }'
            'QPushButton:hover { background-color: rgba(255,255,255,0.12); }'
        )
    else:
        button.setStyleSheet(
            'QPushButton { background-color: rgba(255,255,255,0.75); color: #1F2937;'
            ' border: 1px solid rgba(0,0,0,0.09); border-radius: 5px; }'
            'QPushButton:hover { background-color: rgba(249,249,249,0.95); }'
        )
