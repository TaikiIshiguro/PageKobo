"""ページサムネイル一覧（モデル・デリゲート・ビュー）."""

from __future__ import annotations

import json

from PySide6.QtCore import (
    QAbstractListModel,
    QByteArray,
    QMimeData,
    QModelIndex,
    QItemSelection,
    QItemSelectionModel,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QDrag, QFont, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from ..document import Document
from ..geometry import rotated_size
from ..model import display_size, origin_text, origins
from ..render import Renderer
from . import icons, style

MIME_PAGES = "application/x-pagekobo-pages"
NODE_ROLE = Qt.ItemDataRole.UserRole + 1

PAD = 8  # 項目の内側余白
LINE_H = 18  # ラベル1行の高さ
LABEL_H = 3 * LINE_H + 8  # ページ番号・元ファイル名・元ページ番号の3行
ICON_D = 28  # ホバーアイコンの直径
MIN_THUMB, MAX_THUMB = 64, 480


def encode_pages(doc_id: int, uids: list[int]) -> QMimeData:
    md = QMimeData()
    md.setData(MIME_PAGES, QByteArray(json.dumps({"doc": doc_id, "uids": uids}).encode()))
    return md


def decode_pages(md: QMimeData) -> tuple[int, list[int]] | None:
    if not md.hasFormat(MIME_PAGES):
        return None
    try:
        d = json.loads(bytes(md.data(MIME_PAGES)).decode())
        return int(d["doc"]), [int(u) for u in d["uids"]]
    except Exception:
        return None


def pdf_paths(md: QMimeData) -> list[str]:
    if not md.hasUrls():
        return []
    return [u.toLocalFile() for u in md.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(".pdf")]


class PageListModel(QAbstractListModel):
    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        doc.pagesChanged.connect(self._reset)

    def _reset(self) -> None:
        self.beginResetModel()
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.doc.pages)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.doc.pages):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return str(index.row() + 1)
        if role == NODE_ROLE:
            return self.doc.pages[index.row()]
        if role == Qt.ItemDataRole.ToolTipRole:
            from ..geometry import paper_name

            w, h = display_size(self.doc.pages[index.row()])
            lines = [f"{index.row() + 1} ページ（{paper_name(w, h)}）"]
            lines += [f"元：{s.filename} の {i + 1} ページ" for s, i in origins(self.doc.pages[index.row()])]
            return "\n".join(lines)
        if role == Qt.ItemDataRole.AccessibleTextRole:
            name, page = origin_text(self.doc.pages[index.row()])
            return f"{index.row() + 1} ページ、{name} {page}".rstrip()
        return None

    def flags(self, index: QModelIndex):
        f = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled
        return f if index.isValid() else Qt.ItemFlag.ItemIsDropEnabled

    def supportedDropActions(self):
        return Qt.DropAction.CopyAction | Qt.DropAction.MoveAction

    def mimeTypes(self):
        return [MIME_PAGES, "text/uri-list"]

    def canDropMimeData(self, data, action, row, column, parent) -> bool:
        return True


class ThumbDelegate(QStyledItemDelegate):
    def __init__(self, view: "ThumbnailView", renderer: Renderer):
        super().__init__(view)
        self.view = view
        self.renderer = renderer

    def sizeHint(self, option, index) -> QSize:
        return self.view.gridSize()

    # 項目内のレイアウト
    def page_rect(self, item: QRect, node) -> QRectF:
        s = self.view.thumb_size
        area = QRectF(item.x() + (item.width() - s) / 2, item.y() + PAD, s, s)
        w, h = display_size(node)
        k = min(s / w, s / h)
        pw, ph = w * k, h * k
        return QRectF(area.center().x() - pw / 2, area.bottom() - ph, pw, ph)

    def icon_rects(self, item: QRect, node) -> tuple[QRectF, QRectF]:
        pr = self.page_rect(item, node)
        d = ICON_D
        top = pr.top() + 6
        delete = QRectF(pr.right() - d - 6, top, d, d)
        rotate = QRectF(delete.left() - d - 6, top, d, d)
        return rotate, delete

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        node = index.data(NODE_ROLE)
        if node is None:
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        item = option.rect.adjusted(2, 2, -2, -2)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        focus = bool(option.state & QStyle.StateFlag.State_HasFocus) and self.view.hasFocus()

        if selected:
            p.setPen(QPen(QColor(style.BLUE_900), 2))
            p.setBrush(QColor(style.BLUE_100))
            p.drawRoundedRect(QRectF(item), 8, 8)
        elif hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 140))
            p.drawRoundedRect(QRectF(item), 8, 8)
        if focus:
            p.setPen(QPen(QColor(style.TEXT), 1, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(item).adjusted(3, 3, -3, -3), 6, 6)

        pr = self.page_rect(option.rect, node)
        # 影と用紙
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawRect(pr.translated(2, 2))
        p.setBrush(QColor("white"))
        p.drawRect(pr)

        dpr = self.view.devicePixelRatioF()
        img = self.renderer.thumbnail(node, max(pr.width(), pr.height()) * dpr)
        if img is not None:
            p.save()
            p.translate(pr.center())
            p.rotate(node.rotation)
            uw, uh = rotated_size(pr.width(), pr.height(), node.rotation)
            p.drawImage(QRectF(-uw / 2, -uh / 2, uw, uh), img)
            p.restore()
        elif self.renderer.is_failed(node):
            p.setPen(QColor(style.ERROR))
            p.drawText(pr, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, "表示できません")
        p.setPen(QPen(QColor(style.BORDER), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(pr)

        # ページ番号
        label = QRectF(item.x() + 4, pr.bottom() + 4, item.width() - 8, LINE_H)
        font = QFont(option.font)
        font.setBold(selected)
        p.setFont(font)
        p.setPen(QColor(style.BLUE_900 if selected else style.TEXT))
        p.drawText(label, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, index.data())

        # 元ファイル名と元のページ番号（ファイル名は末尾の違いも分かるよう中央を省略）
        small = QFont(option.font)
        small.setPointSizeF(max(7.5, small.pointSizeF() * 0.85))
        p.setFont(small)
        p.setPen(QColor(style.TEXT if selected else style.TEXT_SUB))
        fm = QFontMetrics(small)
        for text, mode in zip(origin_text(node), (Qt.TextElideMode.ElideMiddle, Qt.TextElideMode.ElideRight)):
            label.translate(0, LINE_H)
            p.drawText(label, Qt.AlignmentFlag.AlignCenter, fm.elidedText(text, mode, int(label.width())))

        # ホバー時の回転・削除アイコン
        if hover and self.view.thumb_size >= 96:
            rot_r, del_r = self.icon_rects(option.rect, node)
            mouse = self.view.viewport().mapFromGlobal(self.view.cursor().pos())
            for r, name, tip_color in ((rot_r, "rotate_right", style.BLUE_900), (del_r, "delete", style.ERROR)):
                hot = r.contains(QPointF(mouse))
                p.setPen(QPen(QColor(tip_color if hot else style.BORDER), 1))
                p.setBrush(QColor(style.BLUE_50 if hot else "white"))
                p.drawEllipse(r)
                pm = icons.pixmap(name, tip_color if hot else style.TEXT, int(ICON_D * 0.64 * dpr))
                pm.setDevicePixelRatio(dpr)
                sz = ICON_D * 0.64
                p.drawPixmap(QPointF(r.center().x() - sz / 2, r.center().y() - sz / 2), pm)
        p.restore()


class ThumbnailView(QListView):
    filesDropped = Signal(list, int)  # パス, 挿入位置
    pagesDropped = Signal(int, list, int, bool)  # 元doc id, uids, 挿入位置, 移動か
    rotateClicked = Signal(int)  # uid
    deleteClicked = Signal(int)  # uid
    zoomRequested = Signal(int)  # +1 / -1

    def __init__(self, doc: Document, renderer: Renderer, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.renderer = renderer
        self.thumb_size = 160
        self.columns = 0  # 0 = 自動
        self._drop_index: int | None = None
        self._saved_sel: list[int] = []
        self._saved_cur: int | None = None

        self.model_ = PageListModel(doc, self)
        self.setModel(self.model_)
        self.delegate = ThumbDelegate(self, renderer)
        self.setItemDelegate(self.delegate)

        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setUniformItemSizes(True)
        self.setSpacing(6)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionRectVisible(True)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        # setMovement(Static) はビューポートのドロップ受付を無効にするため、改めて有効にする
        self.viewport().setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(24)
        self.setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setStyleSheet(f"QListView {{ background: {style.CANVAS}; border: none; }}")
        self.setAccessibleName("ページ一覧")

        self.model_.modelAboutToBeReset.connect(self._save_selection)
        self.model_.modelReset.connect(self._restore_selection)
        renderer.rendered.connect(lambda _key: self.viewport().update())
        self._apply_grid()

    # -------------------------------------------------- サイズ

    def set_thumb_size(self, size: int) -> None:
        self.columns = 0
        self._set_size(size)

    def _set_size(self, size: int) -> None:
        size = max(MIN_THUMB, min(MAX_THUMB, int(size)))
        if size != self.thumb_size:
            self.thumb_size = size
            self._apply_grid()

    def set_columns(self, cols: int) -> None:
        self.columns = cols
        self._fit_columns()

    def _fit_columns(self) -> None:
        if self.columns <= 0:
            return
        avail = self.viewport().width() - 2 * self.spacing() - 4
        cell = avail // self.columns - 2 * self.spacing()
        self._set_size(cell - 2 * PAD)

    def _apply_grid(self) -> None:
        s = self.thumb_size
        self.setGridSize(QSize(s + 2 * PAD + 4, s + PAD + LABEL_H + 6))
        self.doItemsLayout()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._fit_columns()

    def wheelEvent(self, e) -> None:
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoomRequested.emit(1 if e.angleDelta().y() > 0 else -1)
            e.accept()
            return
        super().wheelEvent(e)

    # -------------------------------------------------- 選択

    def selected_uids(self) -> list[int]:
        rows = sorted(i.row() for i in self.selectionModel().selectedIndexes())
        return [self.doc.pages[r].uid for r in rows if r < len(self.doc.pages)]

    def selected_rows(self) -> list[int]:
        return sorted(i.row() for i in self.selectionModel().selectedIndexes())

    def select_uids(self, uids, scroll: bool = True) -> None:
        uids = set(uids)
        sel = QItemSelection()
        first = None
        for row, p in enumerate(self.doc.pages):
            if p.uid in uids:
                idx = self.model_.index(row)
                sel.select(idx, idx)
                if first is None:
                    first = idx
        sm = self.selectionModel()
        sm.select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        if first is not None:
            sm.setCurrentIndex(first, QItemSelectionModel.SelectionFlag.NoUpdate)
            if scroll:
                self.scrollTo(first)

    def _save_selection(self) -> None:
        self._saved_sel = self.selected_uids()
        cur = self.currentIndex()
        self._saved_cur = (
            self.doc.pages[cur.row()].uid if cur.isValid() and cur.row() < len(self.doc.pages) else None
        )

    def _restore_selection(self) -> None:
        self.select_uids(self._saved_sel, scroll=False)

    # -------------------------------------------------- マウス

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.thumb_size >= 96:
            idx = self.indexAt(e.position().toPoint())
            if idx.isValid():
                node = idx.data(NODE_ROLE)
                rot_r, del_r = self.delegate.icon_rects(self.visualRect(idx), node)
                pos = e.position()
                if rot_r.contains(pos):
                    self.rotateClicked.emit(node.uid)
                    return
                if del_r.contains(pos):
                    self.deleteClicked.emit(node.uid)
                    return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:
        super().mouseMoveEvent(e)
        if not e.buttons():
            self.viewport().update()  # ホバーアイコンの強調表示を更新

    # -------------------------------------------------- ドラッグ

    def startDrag(self, actions) -> None:
        uids = self.selected_uids()
        if not uids:
            return
        drag = QDrag(self)
        drag.setMimeData(encode_pages(self.doc.id, uids))
        drag.setPixmap(self._drag_pixmap(uids))
        drag.setHotSpot(QPoint(20, 20))
        drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, Qt.DropAction.MoveAction)
        self._drop_index = None
        self.viewport().update()

    def _drag_pixmap(self, uids: list[int]) -> QPixmap:
        node = self.doc.nodes_by_uid(uids[:1])[0]
        w, h = display_size(node)
        k = 96 / max(w, h)
        pw, ph = max(8, int(w * k)), max(8, int(h * k))
        pm = QPixmap(pw + 24, ph + 24)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if len(uids) > 1:
            p.fillRect(QRectF(6, 6, pw, ph), QColor("white"))
            p.setPen(QColor(style.BORDER))
            p.drawRect(QRectF(6, 6, pw, ph))
        page = QRectF(0, 0, pw, ph)
        p.fillRect(page, QColor("white"))
        img = self.renderer.render_now(node, max(pw, ph))
        if img is not None:
            p.save()
            p.translate(page.center())
            p.rotate(node.rotation)
            uw, uh = rotated_size(pw, ph, node.rotation)
            p.drawImage(QRectF(-uw / 2, -uh / 2, uw, uh), img)
            p.restore()
        p.setPen(QPen(QColor(style.BLUE_900), 2))
        p.drawRect(page)
        if len(uids) > 1:
            badge = QRectF(pw - 4, ph - 4, 28, 22)
            p.setBrush(QColor(style.BLUE_900))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(badge, 11, 11)
            p.setPen(QColor("white"))
            f = p.font()
            f.setBold(True)
            p.setFont(f)
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(len(uids)))
        p.end()
        return pm

    def _drop_action(self, e, src_doc: int) -> Qt.DropAction:
        mods = e.modifiers()
        if src_doc == self.doc.id:
            ctrl = mods & Qt.KeyboardModifier.ControlModifier
            return Qt.DropAction.CopyAction if ctrl else Qt.DropAction.MoveAction
        shift = mods & Qt.KeyboardModifier.ShiftModifier
        return Qt.DropAction.MoveAction if shift else Qt.DropAction.CopyAction

    def drop_index_at(self, pos: QPoint) -> int:
        n = self.model_.rowCount()
        if n == 0:
            return 0
        idx = self.indexAt(pos)
        if idx.isValid():
            r = self.visualRect(idx)
            return idx.row() + (1 if pos.x() > r.center().x() else 0)
        # 項目の隙間：同じ行の中で最も近い位置を探す
        first = self.visualRect(self.model_.index(0))
        last = self.visualRect(self.model_.index(n - 1))
        if pos.y() < first.top():
            return 0
        if pos.y() > last.bottom():
            return n
        row_rects = []
        for i in range(n):
            r = self.visualRect(self.model_.index(i))
            if r.top() - self.spacing() <= pos.y() <= r.bottom() + self.spacing():
                row_rects.append((i, r))
            elif row_rects:
                break
        if not row_rects:
            return n
        for i, r in row_rects:
            if pos.x() < r.center().x():
                return i
        return row_rects[-1][0] + 1

    def dragEnterEvent(self, e) -> None:
        md = e.mimeData()
        if decode_pages(md) or pdf_paths(md):
            e.accept()
        else:
            e.ignore()

    def dragMoveEvent(self, e) -> None:
        super().dragMoveEvent(e)  # 端での自動スクロール
        md = e.mimeData()
        pages = decode_pages(md)
        if pages:
            e.setDropAction(self._drop_action(e, pages[0]))
        elif pdf_paths(md):
            e.setDropAction(Qt.DropAction.CopyAction)
        else:
            e.ignore()
            return
        e.accept()
        new = self.drop_index_at(e.position().toPoint())
        if new != self._drop_index:
            self._drop_index = new
            self.viewport().update()

    def dragLeaveEvent(self, e) -> None:
        super().dragLeaveEvent(e)
        self._drop_index = None
        self.viewport().update()

    def dropEvent(self, e) -> None:
        index = self.drop_index_at(e.position().toPoint())
        self._drop_index = None
        self.viewport().update()
        md = e.mimeData()
        pages = decode_pages(md)
        if pages:
            action = self._drop_action(e, pages[0])
            e.setDropAction(action)
            e.accept()
            self.pagesDropped.emit(pages[0], pages[1], index, action == Qt.DropAction.MoveAction)
            return
        paths = pdf_paths(md)
        if paths:
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            self.filesDropped.emit(paths, index)
            return
        e.ignore()

    # -------------------------------------------------- 描画

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        n = self.model_.rowCount()
        if n == 0:
            r = self.viewport().rect().adjusted(40, 40, -40, -40)
            p.setPen(QPen(QColor(style.BORDER), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(r), 16, 16)
            p.setPen(QColor(style.TEXT_SUB))
            f = p.font()
            f.setPointSizeF(f.pointSizeF() * 1.3)
            p.setFont(f)
            p.drawText(
                r,
                Qt.AlignmentFlag.AlignCenter,
                "PDFファイルをここにドロップ\nまたは［開く］（Ctrl+O）",
            )
        elif self._drop_index is not None:
            i = self._drop_index
            if i < n:
                r = self.visualRect(self.model_.index(i))
                x = r.left() - self.spacing() / 2
            else:
                r = self.visualRect(self.model_.index(n - 1))
                x = r.right() + self.spacing() / 2 + 1
            p.setPen(QPen(QColor(style.BLUE_900), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x, r.top() + 6), QPointF(x, r.bottom() - 6))
        p.end()
