"""ブックマーク（しおり）編集ペイン."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QMenu,
    QToolBar,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..document import Document
from ..model import Bookmark, find_bookmark
from . import icons, style
from .thumbview import decode_pages

ID_ROLE = Qt.ItemDataRole.UserRole + 1


class BookmarkTree(QTreeWidget):
    moveRequested = Signal(int, object, int)  # bm id, 親id(None可), 位置
    pagesDropped = Signal(int, list, object, int)  # doc id, uids, 親id, 位置

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.SelectedClicked
        )
        self.setIndentation(18)
        self.setIconSize(QSize(16, 16))
        self.setAccessibleName("ブックマーク")

    def _target(self, e) -> tuple[object, int]:
        """ドロップ先の (親id, 位置) を求める."""
        item = self.itemAt(e.position().toPoint())
        pos = self.dropIndicatorPosition()
        if item is None:
            return None, self.topLevelItemCount()
        parent = item.parent()
        pid = parent.data(0, ID_ROLE) if parent else None
        row = parent.indexOfChild(item) if parent else self.indexOfTopLevelItem(item)
        P = QAbstractItemView.DropIndicatorPosition
        if pos == P.OnItem:
            return item.data(0, ID_ROLE), item.childCount()
        if pos == P.BelowItem:
            return pid, row + 1
        if pos == P.AboveItem:
            return pid, row
        return None, self.topLevelItemCount()

    def dragEnterEvent(self, e) -> None:
        if decode_pages(e.mimeData()):
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            return
        super().dragEnterEvent(e)

    def dragMoveEvent(self, e) -> None:
        super().dragMoveEvent(e)
        if decode_pages(e.mimeData()):
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()

    def dropEvent(self, e) -> None:
        pages = decode_pages(e.mimeData())
        parent_id, position = self._target(e)
        if pages:
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            self.pagesDropped.emit(pages[0], pages[1], parent_id, position)
            return
        if e.source() is self:
            item = self.currentItem()
            e.setDropAction(Qt.DropAction.IgnoreAction)
            e.accept()
            if item is not None:
                self.moveRequested.emit(item.data(0, ID_ROLE), parent_id, position)
            return
        e.ignore()


class BookmarkPane(QWidget):
    jumpRequested = Signal(int)  # ページuid
    addRequested = Signal(bool)  # True=子として追加
    setTargetRequested = Signal(int)  # bm id
    pagesDropped = Signal(int, list, object, int)
    collapseRequested = Signal()

    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self._rebuilding = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 4, 0)
        header = QLabel("ブックマーク")
        header.setObjectName("paneHeader")
        head.addWidget(header, 1)
        self.btn_collapse = QToolButton()
        self.btn_collapse.setIcon(icons.icon("chevron_left"))
        self.btn_collapse.setIconSize(QSize(18, 18))
        self.btn_collapse.setToolTip("ブックマーク欄を隠す（F9）")
        self.btn_collapse.setAccessibleName("ブックマーク欄を隠す")
        self.btn_collapse.clicked.connect(self.collapseRequested)
        head.addWidget(self.btn_collapse)
        layout.addLayout(head)

        self.tree = BookmarkTree(self)
        layout.addWidget(self.tree, 1)

        bar = QToolBar(self)
        bar.setObjectName("paneToolbar")
        bar.setIconSize(QSize(18, 18))
        layout.addWidget(bar)

        def act(name, text, slot, shortcut=None):
            a = QAction(icons.icon(name), text, self)
            a.setToolTip(text + (f"（{shortcut}）" if shortcut else ""))
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
                a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            a.triggered.connect(slot)
            bar.addAction(a)
            return a

        self.act_add = act("bookmark_add", "ブックマークを追加", lambda: self.addRequested.emit(False))
        self.act_add_child = act("bookmark_child", "子ブックマークを追加", lambda: self.addRequested.emit(True))
        self.act_delete = act("delete", "ブックマークを削除", self._delete, "Delete")
        bar.addSeparator()
        self.act_up = act("up", "上へ", lambda: self._with_current(doc.bookmark_up), "Alt+Up")
        self.act_down = act("down", "下へ", lambda: self._with_current(doc.bookmark_down), "Alt+Down")
        self.act_indent = act("indent", "1つ下の階層へ", lambda: self._with_current(doc.bookmark_indent), "Alt+Right")
        self.act_outdent = act(
            "outdent", "1つ上の階層へ", lambda: self._with_current(doc.bookmark_outdent), "Alt+Left"
        )
        bar.addSeparator()
        self.act_link = act("link", "選択中のページにリンク", self._set_target)
        self.act_rename = QAction("名前を変更", self)
        self.act_rename.setShortcut(QKeySequence("F2"))
        self.act_rename.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.act_rename.triggered.connect(self._rename)
        self.addAction(self.act_rename)

        self.tree.itemClicked.connect(self._clicked)
        self.tree.currentItemChanged.connect(lambda *_: self._update_actions())
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.itemExpanded.connect(lambda it: doc.set_bookmark_expanded(it.data(0, ID_ROLE), True))
        self.tree.itemCollapsed.connect(lambda it: doc.set_bookmark_expanded(it.data(0, ID_ROLE), False))
        self.tree.moveRequested.connect(doc.move_bookmark, Qt.ConnectionType.QueuedConnection)
        self.tree.pagesDropped.connect(self.pagesDropped, Qt.ConnectionType.QueuedConnection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        doc.bookmarksChanged.connect(self.rebuild)
        self.rebuild()

    # -------------------------------------------------- 表示

    def current_id(self) -> int | None:
        it = self.tree.currentItem()
        return it.data(0, ID_ROLE) if it else None

    def select(self, bm_id: int, edit: bool = False) -> None:
        it = self._items.get(bm_id)
        if it:
            self.tree.setCurrentItem(it)
            self.tree.scrollToItem(it)
            if edit:
                self.tree.setFocus()
                self.tree.editItem(it, 0)

    def rebuild(self) -> None:
        cur = self.current_id()
        scroll = self.tree.verticalScrollBar().value()
        self._rebuilding = True
        self.tree.clear()
        self._items: dict[int, QTreeWidgetItem] = {}
        idx = self.doc.uid_index()
        warn = icons.icon("warning", style.WARNING)

        def build(items: list[Bookmark], parent) -> None:
            for bm in items:
                it = QTreeWidgetItem(parent, [bm.title])
                it.setData(0, ID_ROLE, bm.id)
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsEditable)
                if bm.target in idx:
                    it.setToolTip(0, f"{bm.title}\n→ {idx[bm.target] + 1} ページ")
                else:
                    it.setIcon(0, warn)
                    it.setForeground(0, QColor(style.TEXT_SUB))
                    it.setToolTip(0, f"{bm.title}\nリンク先のページがありません")
                self._items[bm.id] = it
                build(bm.children, it)
                it.setExpanded(bm.expanded)

        build(self.doc.bookmarks, self.tree)
        self._rebuilding = False
        if cur in self._items:
            self.tree.setCurrentItem(self._items[cur])
        self.tree.verticalScrollBar().setValue(scroll)
        self._update_actions()

    def _update_actions(self) -> None:
        has = self.current_id() is not None
        for a in (self.act_delete, self.act_up, self.act_down, self.act_indent, self.act_outdent, self.act_link):
            a.setEnabled(has)
        self.act_add_child.setEnabled(has)

    # -------------------------------------------------- 操作

    def _with_current(self, fn) -> None:
        bm_id = self.current_id()
        if bm_id is not None:
            fn(bm_id)
            self.select(bm_id)

    def _clicked(self, item: QTreeWidgetItem) -> None:
        found = find_bookmark(self.doc.bookmarks, item.data(0, ID_ROLE))
        if found and found[0].target is not None:
            self.jumpRequested.emit(found[0].target)

    def _item_changed(self, item: QTreeWidgetItem, col: int) -> None:
        if self._rebuilding:
            return
        bm_id = item.data(0, ID_ROLE)
        title = item.text(0).strip()
        found = find_bookmark(self.doc.bookmarks, bm_id)
        if not found:
            return
        if not title:  # 空の名前は元に戻す
            self._rebuilding = True
            item.setText(0, found[0].title)
            self._rebuilding = False
            return
        # 編集確定のシグナル処理中にツリーを作り直さないよう、後で反映する
        QTimer.singleShot(0, lambda: self.doc.rename_bookmark(bm_id, title))

    def _delete(self) -> None:
        bm_id = self.current_id()
        if bm_id is not None:
            self.doc.delete_bookmarks([bm_id])

    def _rename(self) -> None:
        it = self.tree.currentItem()
        if it:
            self.tree.editItem(it, 0)

    def _set_target(self) -> None:
        bm_id = self.current_id()
        if bm_id is not None:
            self.setTargetRequested.emit(bm_id)

    def _context_menu(self, pos) -> None:
        m = QMenu(self)
        m.addAction(self.act_add)
        m.addAction(self.act_add_child)
        m.addSeparator()
        m.addAction(self.act_rename)
        m.addAction(self.act_link)
        m.addAction(self.act_delete)
        m.addSeparator()
        for a in (self.act_up, self.act_down, self.act_indent, self.act_outdent):
            m.addAction(a)
        self.act_rename.setEnabled(self.current_id() is not None)
        m.exec(self.tree.viewport().mapToGlobal(pos))
