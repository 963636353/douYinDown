"""Compact episode-selection dialog for collection/playlist downloads."""

from typing import List

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QTableWidgetItem,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    LineEdit,
    MessageBoxBase,
    PushButton,
    StrongBodyLabel,
    TableWidget,
)

from core.base_platform import CollectionInfo, VideoInfo
from core.url_extractor import parse_episode_selection
from gui.compact_style import apply_compact_style


class CollectionSelectDialog(MessageBoxBase):
    """Modal dialog allowing users to pick episodes from a parsed collection."""

    def __init__(self, collection: CollectionInfo, parent=None):
        super().__init__(parent)
        self.collection = collection
        self._videos: List[VideoInfo] = list(collection.videos or [])
        self._updating = False

        self.setClosableOnMaskClicked(False)
        self._build_ui()
        self._populate_rows()
        self._update_summary()
        apply_compact_style(self)

    def _build_ui(self):
        total = len(self._videos)
        subdir = (self._videos[0].extra.get('subdir') if self._videos else '') or self.collection.title

        self.title_label = StrongBodyLabel(f'选择合集作品：{self.collection.title}', self)
        self.title_label.setWordWrap(True)
        self.hint_label = CaptionLabel(
            f'共 {total} 集 · 将保存至子文件夹「{subdir}」，并保留原集数编号',
            self,
        )
        self.hint_label.setWordWrap(True)

        toolbar = QWidget(self)
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)

        self.select_all_btn = PushButton('全选', toolbar)
        self.select_all_btn.clicked.connect(self.select_all)
        self.invert_btn = PushButton('反选', toolbar)
        self.invert_btn.clicked.connect(self.invert_selection)
        self.clear_btn = PushButton('清空', toolbar)
        self.clear_btn.clicked.connect(self.clear_selection)

        self.range_edit = LineEdit(toolbar)
        self.range_edit.setPlaceholderText(f'范围如 1-{min(total, 5)}, {min(total, 8)}' if total >= 8 else '范围如 1-3, 5')
        self.range_edit.setFixedWidth(150)
        self.range_edit.returnPressed.connect(self.apply_range)
        self.apply_range_btn = PushButton('按范围选', toolbar)
        self.apply_range_btn.clicked.connect(self.apply_range)

        self.count_label = BodyLabel('', toolbar)
        self.count_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        for widget in (
            self.select_all_btn,
            self.invert_btn,
            self.clear_btn,
            self.range_edit,
            self.apply_range_btn,
        ):
            bar.addWidget(widget)
        bar.addStretch(1)
        bar.addWidget(self.count_label)

        self.error_label = CaptionLabel('', self)
        self.error_label.setStyleSheet('color: #C42B1C;')
        self.error_label.hide()

        self.table = TableWidget(self)
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(('选', '集数', '视频标题'))
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 42)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        if hasattr(self.table, 'setBorderVisible'):
            self.table.setBorderVisible(True)
        if hasattr(self.table, 'setBorderRadius'):
            self.table.setBorderRadius(6)
        self.table.setMinimumHeight(240)
        self.table.setMaximumHeight(340)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.cellDoubleClicked.connect(self._toggle_row)

        self.viewLayout.setContentsMargins(16, 14, 16, 12)
        self.viewLayout.setSpacing(8)
        self.viewLayout.addWidget(self.title_label)
        self.viewLayout.addWidget(self.hint_label)
        self.viewLayout.addWidget(toolbar)
        self.viewLayout.addWidget(self.error_label)
        self.viewLayout.addWidget(self.table)

        self.yesButton.setText('加入下载列表')
        self.cancelButton.setText('取消')
        self.widget.setMinimumWidth(580)

    def _episode_number(self, row: int) -> int:
        extra = self._videos[row].extra or {}
        ep = extra.get('episode')
        return int(ep) if isinstance(ep, int) and ep > 0 else row + 1

    def _populate_rows(self):
        self._updating = True
        try:
            self.table.setRowCount(len(self._videos))
            for row, info in enumerate(self._videos):
                check_item = QTableWidgetItem()
                check_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                check_item.setCheckState(Qt.Checked)

                ep_item = QTableWidgetItem(f'第 {self._episode_number(row)} 集')
                ep_item.setTextAlignment(Qt.AlignCenter)

                title_item = QTableWidgetItem((info.title or info.video_id).replace('\n', ' '))

                self.table.setItem(row, 0, check_item)
                self.table.setItem(row, 1, ep_item)
                self.table.setItem(row, 2, title_item)
        finally:
            self._updating = False

    def _on_item_changed(self, item: QTableWidgetItem):
        if self._updating or item.column() != 0:
            return
        self._update_summary()

    def _toggle_row(self, row: int, _col: int):
        item = self.table.item(row, 0)
        if item is None:
            return
        new_state = Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked
        item.setCheckState(new_state)

    def _set_all_states(self, checker):
        self._updating = True
        try:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item is not None:
                    item.setCheckState(Qt.Checked if checker(row, item) else Qt.Unchecked)
        finally:
            self._updating = False
        self.error_label.hide()
        self._update_summary()

    def select_all(self):
        self._set_all_states(lambda _row, _item: True)

    def clear_selection(self):
        self._set_all_states(lambda _row, _item: False)

    def invert_selection(self):
        self._set_all_states(lambda _row, item: item.checkState() != Qt.Checked)

    def apply_range(self, expr=None):
        text = self.range_edit.text() if expr is None else str(expr)
        max_ep = max((self._episode_number(r) for r in range(len(self._videos))), default=0)
        try:
            wanted = set(parse_episode_selection(text, max_ep))
        except ValueError as exc:
            self.error_label.setText(str(exc))
            self.error_label.show()
            return
        self._set_all_states(lambda row, _item: self._episode_number(row) in wanted)

    def _update_summary(self):
        selected = len(self.selected_videos())
        total = len(self._videos)
        self.count_label.setText(f'已选 {selected} / {total} 集')
        self.yesButton.setEnabled(selected > 0)

    def selected_videos(self) -> List[VideoInfo]:
        result: List[VideoInfo] = []
        for row, info in enumerate(self._videos):
            item = self.table.item(row, 0)
            if item is not None and item.checkState() == Qt.Checked:
                result.append(info)
        return result
