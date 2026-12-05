"""Compact visual tokens and non-invasive style helpers for QFluentWidgets."""

from PyQt5.QtCore import QSize
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QAbstractButton, QWidget
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    CheckBox,
    ComboBox,
    DateEdit,
    LineEdit,
    PlainTextEdit,
    PushButton,
    RadioButton,
    SpinBox,
    StrongBodyLabel,
    SubtitleLabel,
    TableWidget,
    TextBrowser,
    TextEdit,
    TogglePushButton,
    setCustomStyleSheet,
    setFont,
)

# 紧凑型桌面排版规范（像素字号）
FONT_SIZE_CAPTION = 11
FONT_SIZE_BODY = 12
FONT_SIZE_SECTION = 13
FONT_SIZE_SUBTITLE = 15

# 统一控件与布局尺度
TITLE_BAR_HEIGHT = 38
NAVIGATION_WIDTH = 116
NAV_ITEM_HEIGHT = 36
CONTROL_HEIGHT = 28
BUTTON_ICON_SIZE = 13
TABLE_ROW_HEIGHT = 28
TABLE_HEADER_HEIGHT = 28

PAGE_MARGINS = (16, 12, 16, 12)
PAGE_SPACING = 10
CARD_MARGINS = (14, 10, 14, 12)
CARD_SPACING = 8

_BUTTON_QSS = (
    'PushButton, PrimaryPushButton, DropDownPushButton, PrimaryDropDownPushButton {'
    ' padding: 2px 10px 3px 10px; border-radius: 5px; }'
    'PushButton[hasIcon=false], PrimaryPushButton[hasIcon=false] {'
    ' padding: 2px 10px 3px 10px; }'
    'PushButton[hasIcon=true], PrimaryPushButton[hasIcon=true] {'
    ' padding: 2px 10px 3px 30px; }'
)

_COMBO_QSS = (
    'ComboBox, ModelComboBox { padding: 2px 26px 3px 9px; border-radius: 5px; }'
)

_LINE_EDIT_QSS = 'LineEdit { padding: 0px 8px; border-radius: 5px; }'

_TEXT_EDIT_QSS = (
    'TextEdit, PlainTextEdit, TextBrowser { padding: 4px 6px; border-radius: 5px; }'
)

_CHECKBOX_QSS = (
    'CheckBox { spacing: 6px; min-height: 22px; }'
    'CheckBox::indicator { width: 15px; height: 15px; border-radius: 4px; }'
)

_TABLE_QSS = (
    'QTableView::item { padding-left: 10px; padding-right: 10px; height: 28px; }'
    'QHeaderView::section { font-size: 11px; padding-left: 6px; padding-right: 6px; }'
    'QHeaderView::section:horizontal { height: 28px; }'
)


def _apply_custom_qss(widget: QWidget, qss: str) -> None:
    try:
        setCustomStyleSheet(widget, qss, qss)
    except Exception:
        pass


def apply_compact_widget(widget: QWidget) -> None:
    """Apply compact typography and sizing to a single QFluentWidgets control."""
    if isinstance(widget, StrongBodyLabel):
        setFont(widget, FONT_SIZE_SECTION, QFont.DemiBold)
        return
    if isinstance(widget, SubtitleLabel):
        setFont(widget, FONT_SIZE_SUBTITLE, QFont.DemiBold)
        return
    if isinstance(widget, CaptionLabel):
        setFont(widget, FONT_SIZE_CAPTION)
        return
    if isinstance(widget, BodyLabel):
        setFont(widget, FONT_SIZE_BODY)
        return
    if isinstance(widget, TogglePushButton):
        setFont(widget, FONT_SIZE_BODY)
        return
    if isinstance(widget, PushButton):
        setFont(widget, FONT_SIZE_BODY)
        widget.setIconSize(QSize(BUTTON_ICON_SIZE, BUTTON_ICON_SIZE))
        widget.setFixedHeight(CONTROL_HEIGHT)
        _apply_custom_qss(widget, _BUTTON_QSS)
        return
    if isinstance(widget, ComboBox):
        setFont(widget, FONT_SIZE_BODY)
        widget.setFixedHeight(CONTROL_HEIGHT)
        _apply_custom_qss(widget, _COMBO_QSS)
        return
    if isinstance(widget, LineEdit):
        setFont(widget, FONT_SIZE_BODY)
        widget.setFixedHeight(CONTROL_HEIGHT)
        if hasattr(widget, 'clearButton'):
            widget.clearButton.setFixedSize(24, 22)
        _apply_custom_qss(widget, _LINE_EDIT_QSS)
        return
    if isinstance(widget, (DateEdit, SpinBox)):
        setFont(widget, FONT_SIZE_BODY)
        widget.setFixedHeight(CONTROL_HEIGHT)
        return
    if isinstance(widget, (TextEdit, PlainTextEdit, TextBrowser)):
        setFont(widget, FONT_SIZE_BODY)
        _apply_custom_qss(widget, _TEXT_EDIT_QSS)
        return
    if isinstance(widget, CheckBox):
        setFont(widget, FONT_SIZE_BODY)
        _apply_custom_qss(widget, _CHECKBOX_QSS)
        return
    if isinstance(widget, RadioButton):
        setFont(widget, FONT_SIZE_BODY)
        widget.setFixedHeight(24)
        return
    if isinstance(widget, TableWidget):
        setFont(widget, FONT_SIZE_BODY)
        widget.verticalHeader().setDefaultSectionSize(TABLE_ROW_HEIGHT)
        header = widget.horizontalHeader()
        setFont(header, FONT_SIZE_CAPTION)
        header.setFixedHeight(TABLE_HEADER_HEIGHT)
        _apply_custom_qss(widget, _TABLE_QSS)
        return


def apply_compact_style(root: QWidget) -> None:
    """Recursively apply compact typography and control heights under root."""
    apply_compact_widget(root)
    for child in root.findChildren(QWidget):
        apply_compact_widget(child)


def apply_compact_window_chrome(window) -> None:
    """Apply compact sizing to FluentWindow title bar and navigation items."""
    title_bar = getattr(window, 'titleBar', None)
    if title_bar is not None:
        title_bar.setFixedHeight(TITLE_BAR_HEIGHT)
        if hasattr(title_bar, 'titleLabel'):
            setFont(title_bar.titleLabel, FONT_SIZE_BODY, QFont.DemiBold)
        if hasattr(title_bar, 'iconLabel'):
            title_bar.iconLabel.setFixedSize(16, 16)

    nav = getattr(window, 'navigationInterface', None)
    if nav is not None:
        for item in nav.findChildren(QWidget):
            if item.__class__.__name__.startswith('Navigation'):
                setFont(item, FONT_SIZE_BODY)
                if isinstance(item, QAbstractButton) or hasattr(item, 'isCompacted'):
                    if item.height() > NAV_ITEM_HEIGHT or item.minimumHeight() > NAV_ITEM_HEIGHT:
                        item.setFixedHeight(NAV_ITEM_HEIGHT)
