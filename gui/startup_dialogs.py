"""Startup update, failure, and announcement dialogs."""

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QApplication
from qfluentwidgets import (
    BodyLabel,
    MessageBoxBase,
    PushButton,
    StrongBodyLabel,
    TextBrowser,
)

from gui.about_tab import AUTHOR_WECHAT
from gui.compact_style import apply_compact_style


class UpdateDialog(MessageBoxBase):
    """Fluent-style update prompt with download choices."""

    def __init__(self, update_info, parent=None):
        super().__init__(parent)
        self.update_info = update_info
        self.setClosableOnMaskClicked(not update_info.forced_upgrade)
        self._build_ui()

    def _build_ui(self):
        message = BodyLabel(self.update_info.info, self)
        message.setWordWrap(True)
        self.viewLayout.addWidget(message)

        self.yesButton.setText('百度网盘下载')
        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(lambda: self._open_download(self.update_info.baidu_url))

        self.cancelButton.setText('夸克网盘下载')
        self.cancelButton.clicked.disconnect()
        self.cancelButton.clicked.connect(lambda: self._open_download(self.update_info.quark_url))

        self.actionButton = PushButton(self.buttonGroup)
        if self.update_info.forced_upgrade:
            self.actionButton.setText('退出软件')
            self.actionButton.clicked.connect(QApplication.quit)
        else:
            self.actionButton.setText('暂不升级')
            self.actionButton.clicked.connect(self.reject)
        self.buttonLayout.addWidget(self.actionButton, 1)

        self.widget.setMinimumWidth(380)
        apply_compact_style(self)

    def _open_download(self, url):
        if url:
            QDesktopServices.openUrl(QUrl(url))
        self.accept()

    def reject(self):
        if self.update_info.forced_upgrade:
            return
        super().reject()


class UpdateCheckFailedDialog(MessageBoxBase):
    """Blocking update-check failure prompt."""

    def __init__(self, reason, parent=None):
        super().__init__(parent)
        self.reason = reason
        self.setClosableOnMaskClicked(False)
        self._build_ui()

    def _build_ui(self):
        message = BodyLabel(f'检查更新失败：{self.reason}\n请联系作者微信：{AUTHOR_WECHAT}', self)
        message.setWordWrap(True)
        self.viewLayout.addWidget(message)

        self.yesButton.setText('退出软件')
        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._quit_application)
        self.hideCancelButton()

        self.widget.setMinimumWidth(400)
        apply_compact_style(self)

    def _quit_application(self):
        self.accept()
        QApplication.quit()

    def reject(self):
        return


class AnnouncementDialog(MessageBoxBase):
    """每次启动的纯文本公告，长内容在窗口内滚动。"""

    def __init__(self, announcement, parent):
        super().__init__(parent)
        self.setWindowTitle('软件公告')
        self.setClosableOnMaskClicked(True)
        self.title = StrongBodyLabel('软件公告', self)
        self.content = TextBrowser(self)
        self.content.setPlainText(announcement)
        self.content.setOpenLinks(False)
        self.content.setOpenExternalLinks(False)
        self.content.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.content.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        width = min(560, max(280, parent.width() - 48))
        self.widget.setFixedWidth(width)
        self.content.document().setTextWidth(width - 72)
        height = int(self.content.document().size().height()) + 20
        max_height = min(320, max(80, parent.height() - 220))
        self.content.setFixedHeight(min(max_height, max(80, height)))
        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.content)
        self.yesButton.setText('我知道了')
        self.hideCancelButton()
        apply_compact_style(self)
