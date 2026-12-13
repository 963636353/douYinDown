"""Compact inline notice banner and failure diagnosis dialogs."""

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QApplication, QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    FluentIcon as FIF,
    MessageBoxBase,
    PrimaryPushButton,
    PushButton,
    StrongBodyLabel,
    TextBrowser,
    ToolButton,
    isDarkTheme,
    setFont,
)

from core.error_diagnosis import (
    ACTION_GO_LOGIN,
    ACTION_GO_SETTINGS,
    ACTION_NONE,
    ACTION_RETRY_DOWNLOAD,
    ACTION_RETRY_PARSE,
    ACTION_SWITCH_BILIBILI,
    ACTION_SWITCH_DOUYIN,
    ACTION_SWITCH_XIAOHONGSHU,
    ErrorDiagnosis,
    ParseBatchResult,
    summarize_failures,
)
from gui.compact_style import (
    CARD_SPACING,
    FONT_SIZE_BODY,
    FONT_SIZE_CAPTION,
    apply_compact_style,
)

_BANNER_PALETTE = {
    'error': {
        'light': (QColor(196, 43, 28, 20), QColor(196, 43, 28, 72), QColor('#C42B1C')),
        'dark': (QColor(255, 118, 108, 34), QColor(255, 118, 108, 92), QColor('#FF766C')),
    },
    'warning': {
        'light': (QColor(193, 120, 0, 22), QColor(193, 120, 0, 74), QColor('#C17800')),
        'dark': (QColor(252, 225, 0, 28), QColor(252, 225, 0, 82), QColor('#FCE100')),
    },
}


def _short_url(url: str, limit: int = 68) -> str:
    text = (url or '').strip()
    if len(text) <= limit:
        return text
    return f'{text[:limit - 3]}...'


class ParseNoticeBanner(QFrame):
    """Compact inline feedback banner shown when link parsing fails."""

    action_triggered = pyqtSignal(str)
    details_requested = pyqtSignal()
    dismissed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('parseNoticeBanner')
        self._severity = 'error'
        self._action_type = ACTION_NONE
        self._build_ui()
        self.hide()

    def _build_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 10, 8)
        layout.setSpacing(CARD_SPACING)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        self.title_label = StrongBodyLabel('', self)
        setFont(self.title_label, FONT_SIZE_BODY, QFont.DemiBold)
        self.detail_label = BodyLabel('', self)
        self.detail_label.setWordWrap(True)
        setFont(self.detail_label, FONT_SIZE_BODY)
        text_col.addWidget(self.title_label)
        text_col.addWidget(self.detail_label)
        layout.addLayout(text_col, 1)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 0, 0, 0)
        btn_row.setSpacing(6)

        self.primary_btn = PrimaryPushButton('', self)
        self.primary_btn.clicked.connect(lambda: self.action_triggered.emit(self._action_type))
        self.detail_btn = PushButton('查看详情', self)
        self.detail_btn.clicked.connect(self.details_requested.emit)
        self.close_btn = ToolButton(FIF.CLOSE, self)
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setToolTip('关闭提示')
        self.close_btn.clicked.connect(self._on_close)

        btn_row.addWidget(self.primary_btn)
        btn_row.addWidget(self.detail_btn)
        btn_row.addWidget(self.close_btn)
        layout.addLayout(btn_row, 0)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        apply_compact_style(self)
        setFont(self.title_label, FONT_SIZE_BODY, QFont.DemiBold)

    def _apply_severity(self, severity: str):
        self._severity = severity if severity in _BANNER_PALETTE else 'error'
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        palette = _BANNER_PALETTE.get(self._severity, _BANNER_PALETTE['error'])
        bg, border, accent = palette['dark' if isDarkTheme() else 'light']
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 6, 6)
        painter.fillPath(path, bg)
        painter.setPen(QPen(border, 1))
        painter.drawPath(path)

        painter.save()
        painter.setClipPath(path)
        painter.fillRect(QRectF(rect.left(), rect.top(), 3.5, rect.height()), accent)
        painter.restore()

    def show_diagnosis(
        self,
        title: str,
        detail: str,
        *,
        severity: str = 'error',
        action_type: str = ACTION_NONE,
        action_label: str = '',
        show_details: bool = False,
    ):
        self._action_type = action_type or ACTION_NONE
        self._apply_severity(severity)
        self.title_label.setText(title)
        self.detail_label.setText(detail)
        if action_type and action_type != ACTION_NONE and action_label:
            self.primary_btn.setText(action_label)
            self.primary_btn.show()
        else:
            self.primary_btn.hide()
        self.detail_btn.setVisible(bool(show_details))
        self.show()

    def show_batch_result(self, result: ParseBatchResult):
        if not result.failures:
            self.hide()
            return
        headline, detail, action_type, action_label = summarize_failures(
            [item.diagnosis for item in result.failures]
        )
        severities = {item.diagnosis.severity for item in result.failures}
        severity = 'error' if 'error' in severities else 'warning'

        if result.auth_blocked:
            title = headline
        elif result.success_items > 0 or result.collection_count > 0:
            ok_parts = []
            if result.success_items:
                ok_parts.append(f'成功 {result.success_items} 个作品')
            if result.collection_count:
                ok_parts.append(f'{result.collection_count} 个合集')
            title = f'部分解析失败（{"、".join(ok_parts)}，{result.failed_count} 条失败）：{headline}'
        elif result.failed_count == 1:
            title = f'解析失败：{headline}'
        else:
            title = f'解析失败（共 {result.failed_count} 条）：{headline}'

        if action_type == ACTION_NONE and result.failed_urls:
            action_type = ACTION_RETRY_PARSE
            action_label = '重试失败链接'
        elif action_type == ACTION_RETRY_PARSE:
            action_label = '重试失败链接' if result.failed_count > 1 else '重新解析'

        self.show_diagnosis(
            title,
            detail,
            severity=severity,
            action_type=action_type,
            action_label=action_label,
            show_details=not result.auth_blocked,
        )

    def _on_close(self):
        self.hide()
        self.dismissed.emit()


def format_parse_failure_report(result: ParseBatchResult, include_raw: bool = True) -> str:
    blocks = []
    for item in result.failures:
        diag = item.diagnosis
        lines = [
            f'#{item.index + 1}  {diag.title}',
            f'链接：{_short_url(item.url, 120)}',
            f'原因：{diag.reason}',
            f'建议：{diag.suggestion}',
        ]
        if include_raw and diag.raw_detail and diag.raw_detail != item.url:
            lines.append(f'技术细节：{diag.raw_detail}')
        blocks.append('\n'.join(lines))
    return '\n\n' + ('\n' + '-' * 44 + '\n').join(blocks) if blocks else ''


class ParseFailureDialog(MessageBoxBase):
    """Compact detail dialog listing failed URLs, causes, and recovery actions."""

    def __init__(self, result: ParseBatchResult, parent=None):
        super().__init__(parent)
        self.result = result
        self.selected_action = ''
        self.setClosableOnMaskClicked(True)
        self._build_ui()

    def _build_ui(self):
        headline, _detail, action_type, action_label = summarize_failures(
            [item.diagnosis for item in self.result.failures]
        )
        self.title_label = StrongBodyLabel(
            f'解析失败详情（共 {self.result.failed_count} 条失败）',
            self,
        )
        summary_parts = []
        if self.result.success_items:
            summary_parts.append(f'成功解析 {self.result.success_items} 个作品')
        if self.result.collection_count:
            summary_parts.append(f'{self.result.collection_count} 个合集待选集')
        summary_parts.append(f'主要问题：{headline}')
        self.summary_label = CaptionLabel(' · '.join(summary_parts), self)
        self.summary_label.setWordWrap(True)

        self.report_view = TextBrowser(self)
        self.report_view.setOpenLinks(False)
        self.report_view.setOpenExternalLinks(False)
        self.report_view.setPlainText(format_parse_failure_report(self.result).lstrip())
        self.report_view.setMinimumHeight(180)
        self.report_view.setMaximumHeight(280)

        tool_row = QHBoxLayout()
        tool_row.setContentsMargins(0, 0, 0, 0)
        tool_row.setSpacing(6)
        self.copy_btn = PushButton(FIF.COPY, '复制详情', self)
        self.copy_btn.clicked.connect(self._copy_report)
        tool_row.addWidget(self.copy_btn)
        if self.result.failed_urls:
            self.keep_btn = PushButton('仅保留失败链接到输入框', self)
            self.keep_btn.clicked.connect(lambda: self._finish_with('keep_failed'))
            tool_row.addWidget(self.keep_btn)
        tool_row.addStretch(1)

        self.viewLayout.addWidget(self.title_label)
        self.viewLayout.addWidget(self.summary_label)
        self.viewLayout.addWidget(self.report_view)
        self.viewLayout.addLayout(tool_row)

        passthrough_actions = (
            ACTION_GO_LOGIN,
            ACTION_GO_SETTINGS,
            ACTION_SWITCH_BILIBILI,
            ACTION_SWITCH_DOUYIN,
            ACTION_SWITCH_XIAOHONGSHU,
        )
        primary_action = action_type if action_type in passthrough_actions else 'retry_failed'
        primary_text = action_label if primary_action != 'retry_failed' else '重试失败链接'
        self.yesButton.setText(primary_text)
        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(lambda: self._finish_with(primary_action))
        self.cancelButton.setText('关闭')

        self.widget.setMinimumWidth(520)
        apply_compact_style(self)
        setFont(self.summary_label, FONT_SIZE_CAPTION)

    def _copy_report(self):
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.report_view.toPlainText())
        self.copy_btn.setText('已复制')

    def _finish_with(self, action: str):
        self.selected_action = action
        self.accept()


class DownloadErrorDialog(MessageBoxBase):
    """Single download item failure diagnosis dialog."""

    def __init__(self, filename: str, diagnosis: ErrorDiagnosis, parent=None):
        super().__init__(parent)
        self.filename = filename
        self.diagnosis = diagnosis
        self.selected_action = ''
        self.setClosableOnMaskClicked(True)
        self._build_ui()

    def _build_ui(self):
        self.title_label = StrongBodyLabel(f'下载失败：{self.diagnosis.title}', self)
        self.file_label = CaptionLabel(f'任务：{self.filename}', self)
        self.file_label.setWordWrap(True)

        body_lines = [
            f'原因：{self.diagnosis.reason}',
            f'建议：{self.diagnosis.suggestion}',
        ]
        if self.diagnosis.raw_detail:
            body_lines.append(f'技术细节：{self.diagnosis.raw_detail}')

        self.detail_view = TextBrowser(self)
        self.detail_view.setOpenLinks(False)
        self.detail_view.setOpenExternalLinks(False)
        self.detail_view.setPlainText('\n\n'.join(body_lines))
        self.detail_view.setFixedHeight(130)

        self.viewLayout.addWidget(self.title_label)
        self.viewLayout.addWidget(self.file_label)
        self.viewLayout.addWidget(self.detail_view)

        if self.diagnosis.action_type in (ACTION_GO_LOGIN, ACTION_GO_SETTINGS):
            self.yesButton.setText(self.diagnosis.action_label or '去检查')
            self.yesButton.clicked.disconnect()
            self.yesButton.clicked.connect(lambda: self._finish_with(self.diagnosis.action_type))
            self.retry_btn = PushButton(FIF.SYNC, '重新下载', self.buttonGroup)
            self.retry_btn.clicked.connect(lambda: self._finish_with(ACTION_RETRY_DOWNLOAD))
            self.buttonLayout.insertWidget(1, self.retry_btn, 1)
        else:
            self.yesButton.setText('重新下载')
            self.yesButton.clicked.disconnect()
            self.yesButton.clicked.connect(lambda: self._finish_with(ACTION_RETRY_DOWNLOAD))

        self.cancelButton.setText('关闭')
        self.widget.setMinimumWidth(440)
        apply_compact_style(self)
        setFont(self.file_label, FONT_SIZE_CAPTION)

    def _finish_with(self, action: str):
        self.selected_action = action
        self.accept()
