"""メインウインドウ."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSlider,
    QSplitter,
    QTextBrowser,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, APP_NAME_FULL, __version__, ops
from ..document import Document
from ..geometry import paper_name
from ..model import Bookmark, cloned, display_size, iter_bookmarks
from ..pdfio import Cancelled, write_pdf
from . import icons, style
from .bookmarks import BookmarkPane
from .dialogs import (
    Busy,
    NUpDialog,
    SettingsDialog,
    SplitDialog,
    SplitSaveDialog,
    _buttons,
    ask_drop_action,
    ask_save_changes,
    run_task,
)
from .thumbview import MAX_THUMB, MIN_THUMB, ThumbnailView

SIZE_STEPS = [64, 96, 128, 160, 200, 256, 320, 400, 480]
PDF_FILTER = "PDFファイル (*.pdf)"


class MainWindow(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.settings = app.settings
        self.doc = Document(self)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAcceptDrops(True)
        self.resize(1200, 800)

        self.view = ThumbnailView(self.doc, app.renderer)
        self.bm_pane = BookmarkPane(self.doc)
        self.bm_pane.setMinimumWidth(240)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.bm_pane)
        self.splitter.addWidget(self.view)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([280, 920])
        self.splitter.setChildrenCollapsible(False)

        # ブックマーク欄を隠したときに左端に残す細い帯（クリックで再表示）
        self.rail = QWidget()
        self.rail.setObjectName("paneRail")
        rail_lay = QVBoxLayout(self.rail)
        rail_lay.setContentsMargins(4, 6, 4, 6)
        self.btn_expand = QToolButton()
        self.btn_expand.setIcon(icons.icon("chevron_right"))
        self.btn_expand.setIconSize(QSize(18, 18))
        self.btn_expand.setToolTip("ブックマーク欄を表示（F9）")
        self.btn_expand.setAccessibleName("ブックマーク欄を表示")
        rail_lay.addWidget(self.btn_expand)
        self.btn_rail_bm = QToolButton()
        self.btn_rail_bm.setIcon(icons.icon("bookmark"))
        self.btn_rail_bm.setIconSize(QSize(18, 18))
        self.btn_rail_bm.setToolTip("ブックマーク欄を表示（F9）")
        rail_lay.addWidget(self.btn_rail_bm)
        rail_lay.addStretch()
        self.rail.hide()

        central = QWidget()
        clay = QHBoxLayout(central)
        clay.setContentsMargins(0, 0, 0, 0)
        clay.setSpacing(0)
        clay.addWidget(self.rail)
        clay.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

        self._create_actions()
        self._create_menus()
        self._create_toolbar()
        self._create_statusbar()
        self._connect()
        self._restore_settings()
        self.update_title()
        self.update_actions()
        self.update_status()

    # ================================================================ 構築

    def _act(self, text, slot, shortcut=None, icon=None, tip=None, view_only=False) -> QAction:
        a = QAction(text, self)
        if icon:
            a.setIcon(icons.icon(icon))
        if shortcut:
            seqs = shortcut if isinstance(shortcut, list) else [shortcut]
            a.setShortcuts([QKeySequence(s) for s in seqs])
        tip_text = tip or text.replace("…", "").replace("&", "")
        if shortcut:
            first = shortcut[0] if isinstance(shortcut, list) else shortcut
            key = QKeySequence(first).toString(QKeySequence.SequenceFormat.NativeText)
            tip_text += f"（{key}）"
        a.setToolTip(tip_text)
        a.setStatusTip(tip_text)
        if view_only:
            # ブックマーク欄などと同じキーを使うため、サムネイル一覧にフォーカスがあるときだけ有効
            a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.view.addAction(a)
        else:
            self.addAction(a)
        a.triggered.connect(slot)
        return a

    def _create_actions(self) -> None:
        A = self._act
        self.act_open = A("開く(&O)…", self.open_file, QKeySequence.StandardKey.Open, "open")
        self.act_new_window = A("新しいウインドウ(&N)", self.app.new_window, QKeySequence.StandardKey.New, "window")
        self.act_save = A("上書き保存(&S)", self.save, QKeySequence.StandardKey.Save, "save", "保存")
        self.act_save_as = A("名前を付けて保存(&A)…", self.save_as, "Ctrl+Shift+S", "save_as")
        self.act_insert_file = A("ファイルを挿入(&I)…", self.insert_file, "Ctrl+I", "insert", "ファイルを挿入（結合）")
        self.act_extract = A("選択ページを書き出し(&E)…", self.extract, "Ctrl+E", "extract", "選択ページを別ファイルに書き出し")
        self.act_split_save = A("ファイルを分割して保存(&D)…", self.split_save)
        self.act_close = A("閉じる(&C)", self.close, QKeySequence.StandardKey.Close)
        self.act_quit = A("終了(&X)", self.quit_all, "Ctrl+Q")

        self.act_undo = A("元に戻す(&U)", self.doc.undo, QKeySequence.StandardKey.Undo, "undo")
        self.act_redo = A("やり直し(&R)", self.doc.redo, ["Ctrl+Y", "Ctrl+Shift+Z"], "redo")
        self.act_cut = A("切り取り(&T)", self.cut, QKeySequence.StandardKey.Cut, view_only=True)
        self.act_copy = A("コピー(&C)", self.copy, QKeySequence.StandardKey.Copy, view_only=True)
        self.act_paste = A("貼り付け(&P)", self.paste, QKeySequence.StandardKey.Paste, view_only=True)
        self.act_select_all = A("すべて選択(&A)", self.view.selectAll, QKeySequence.StandardKey.SelectAll, view_only=True)
        self.act_settings = A("環境設定(&O)…", self.open_settings, None, "settings")

        self.act_rotate_right = A("右に90°回転(&R)", lambda: self.rotate(90), "Ctrl+R", "rotate_right", "右に回転")
        self.act_rotate_left = A("左に90°回転(&L)", lambda: self.rotate(270), "Ctrl+L", "rotate_left", "左に回転")
        self.act_rotate_180 = A("180°回転", lambda: self.rotate(180))
        self.act_duplicate = A("複製(&D)", self.duplicate, "Ctrl+D", "duplicate", "選択ページを複製")
        self.act_delete = A("削除(&X)", self.delete_selected, QKeySequence.StandardKey.Delete, "delete", "選択ページを削除", view_only=True)
        self.act_blank = A("白紙ページを挿入(&B)", self.insert_blank, None, "blank")
        self.act_nup = A("面付け(&N)…", self.nup, None, "nup", "複数ページを1枚にまとめる（例：A4×2→A3）")
        self.act_split = A("分割(&S)…", self.split, None, "split", "1ページを複数ページに分ける（例：A3→A4×2）")

        self.act_bm_add = A("ブックマークを追加(&B)", lambda: self.add_bookmark(False), "Ctrl+B", "bookmark_add")
        self.act_bm_add_child = A("子ブックマークを追加(&C)", lambda: self.add_bookmark(True), "Ctrl+Shift+B", "bookmark_child")

        self.act_zoom_in = A("サムネイルを大きく(&I)", lambda: self.zoom(1), ["Ctrl++", "Ctrl+="])
        self.act_zoom_out = A("サムネイルを小さく(&O)", lambda: self.zoom(-1), "Ctrl+-")
        self.act_show_bm = A("ブックマーク欄を表示(&B)", self.toggle_bookmarks, "F9")
        self.act_show_bm.setCheckable(True)

        self.act_about = A("頁工房について(&A)", self.about)
        self.act_licenses = A("ライセンス情報(&L)", self.show_licenses)

    def _create_menus(self) -> None:
        mb = self.menuBar()
        m = mb.addMenu("ファイル(&F)")
        for a in (self.act_open, self.act_new_window):
            m.addAction(a)
        self.recent_menu = m.addMenu("最近使ったファイル(&R)")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        m.addSeparator()
        for a in (self.act_save, self.act_save_as):
            m.addAction(a)
        m.addSeparator()
        for a in (self.act_insert_file, self.act_extract, self.act_split_save):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.act_close)
        m.addAction(self.act_quit)

        m = mb.addMenu("編集(&E)")
        for a in (self.act_undo, self.act_redo, None, self.act_cut, self.act_copy, self.act_paste, None,
                  self.act_select_all, None, self.act_settings):
            m.addSeparator() if a is None else m.addAction(a)

        m = mb.addMenu("ページ(&P)")
        for a in (self.act_rotate_right, self.act_rotate_left, self.act_rotate_180, None, self.act_duplicate,
                  self.act_blank, self.act_delete, None, self.act_nup, self.act_split):
            m.addSeparator() if a is None else m.addAction(a)

        m = mb.addMenu("ブックマーク(&B)")
        m.addAction(self.act_bm_add)
        m.addAction(self.act_bm_add_child)
        m.addSeparator()
        for a in (self.bm_pane.act_rename, self.bm_pane.act_link, self.bm_pane.act_delete, None,
                  self.bm_pane.act_up, self.bm_pane.act_down, self.bm_pane.act_indent, self.bm_pane.act_outdent):
            m.addSeparator() if a is None else m.addAction(a)

        m = mb.addMenu("表示(&V)")
        m.addAction(self.act_zoom_in)
        m.addAction(self.act_zoom_out)
        cols = m.addMenu("1行の表示ページ数(&C)")
        self.col_group = QActionGroup(self)
        for n in [0] + list(range(1, 11)):
            a = cols.addAction("自動（サイズ優先）" if n == 0 else f"{n} ページ")
            a.setCheckable(True)
            a.setData(n)
            self.col_group.addAction(a)
            a.triggered.connect(lambda _=False, n=n: self.set_columns(n))
        m.addSeparator()
        m.addAction(self.act_show_bm)

        self.window_menu = mb.addMenu("ウインドウ(&W)")
        self.window_menu.aboutToShow.connect(self.refresh_window_menu)

        m = mb.addMenu("ヘルプ(&H)")
        m.addAction(self.act_licenses)
        m.addAction(self.act_about)

    def _create_toolbar(self) -> None:
        tb = QToolBar("メイン")
        tb.setObjectName("mainToolbar")
        tb.setMovable(False)
        tb.setIconSize(icons.ICON_SIZE)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.addToolBar(tb)
        short = {
            self.act_open: "開く",
            self.act_save: "保存",
            self.act_undo: "元に戻す",
            self.act_redo: "やり直し",
            self.act_insert_file: "挿入",
            self.act_extract: "書き出し",
            self.act_rotate_left: "左回転",
            self.act_rotate_right: "右回転",
            self.act_duplicate: "複製",
            self.act_delete: "削除",
            self.act_nup: "面付け",
            self.act_split: "分割",
            self.act_bm_add: "しおり追加",
        }
        groups = [
            [self.act_open, self.act_save],
            [self.act_undo, self.act_redo],
            [self.act_insert_file, self.act_extract],
            [self.act_rotate_left, self.act_rotate_right, self.act_duplicate, self.act_delete],
            [self.act_nup, self.act_split],
            [self.act_bm_add],
        ]
        for gi, g in enumerate(groups):
            if gi:
                tb.addSeparator()
            for a in g:
                a.setIconText(short[a])  # ツールバーには短い名前を表示する
                tb.addAction(a)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)

        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 0, 8, 0)
        lay.setSpacing(2)
        lbl = QLabel("サムネイルの大きさ")
        lbl.setStyleSheet(f"color: {style.TEXT_SUB};")
        lay.addWidget(lbl)
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(MIN_THUMB, MAX_THUMB)
        self.size_slider.setFixedWidth(160)
        self.size_slider.setAccessibleName("サムネイルの大きさ")
        self.size_slider.valueChanged.connect(self._slider_changed)
        lay.addWidget(self.size_slider)
        tb.addWidget(box)

        box2 = QWidget()
        lay2 = QVBoxLayout(box2)
        lay2.setContentsMargins(4, 0, 4, 0)
        lay2.setSpacing(2)
        lbl2 = QLabel("1行の表示数")
        lbl2.setStyleSheet(f"color: {style.TEXT_SUB};")
        lay2.addWidget(lbl2)
        self.col_combo = QComboBox()
        self.col_combo.addItem("自動", 0)
        for n in range(1, 11):
            self.col_combo.addItem(f"{n} ページ", n)
        self.col_combo.setAccessibleName("1行の表示ページ数")
        self.col_combo.activated.connect(lambda i: self.set_columns(self.col_combo.itemData(i)))
        lay2.addWidget(self.col_combo)
        tb.addWidget(box2)

    def _create_statusbar(self) -> None:
        sb = self.statusBar()
        self.lbl_pages = QLabel()
        self.lbl_sel = QLabel()
        self.lbl_size = QLabel()
        sb.addPermanentWidget(self.lbl_size)
        sb.addPermanentWidget(self.lbl_sel)
        sb.addPermanentWidget(self.lbl_pages)

    def _connect(self) -> None:
        d = self.doc
        d.pagesChanged.connect(self.update_status)
        d.pagesChanged.connect(self.update_actions)
        d.stateChanged.connect(self.update_title)
        d.stateChanged.connect(self.update_actions)
        self.view.selectionModel().selectionChanged.connect(lambda *_: (self.update_status(), self.update_actions()))
        self.view.rotateClicked.connect(lambda uid: d.rotate_pages([uid], 90))
        self.view.deleteClicked.connect(self._delete_one)
        self.view.zoomRequested.connect(self.zoom)
        self.view.pagesDropped.connect(self.on_pages_dropped, Qt.ConnectionType.QueuedConnection)
        self.view.filesDropped.connect(self.on_files_dropped, Qt.ConnectionType.QueuedConnection)
        self.view.customContextMenuRequested.connect(self._view_menu)
        self.bm_pane.jumpRequested.connect(lambda uid: self.view.select_uids([uid]))
        self.bm_pane.addRequested.connect(self.add_bookmark)
        self.bm_pane.setTargetRequested.connect(self._set_bookmark_target)
        self.bm_pane.pagesDropped.connect(self._pages_dropped_on_bookmarks)
        self.bm_pane.collapseRequested.connect(lambda: self.set_bookmarks_visible(False))
        self.btn_expand.clicked.connect(lambda: self.set_bookmarks_visible(True))
        self.btn_rail_bm.clicked.connect(lambda: self.set_bookmarks_visible(True))

    def _restore_settings(self) -> None:
        s = self.settings
        self.view.set_thumb_size(s.thumb_size)
        self.size_slider.blockSignals(True)
        self.size_slider.setValue(self.view.thumb_size)
        self.size_slider.blockSignals(False)
        if s.columns:
            self.set_columns(s.columns)
        self._sync_column_ui()
        show = s.show_bookmarks
        self.set_bookmarks_visible(show)
        geo = s.q.value("window/geometry")
        if isinstance(geo, QByteArray) and not self.app.windows:
            self.restoreGeometry(geo)
        split = s.q.value("window/splitter")
        if isinstance(split, QByteArray):
            self.splitter.restoreState(split)

    def _save_settings(self) -> None:
        s = self.settings
        s.q.setValue("window/geometry", self.saveGeometry())
        s.q.setValue("window/splitter", self.splitter.saveState())
        s.thumb_size = self.view.thumb_size
        s.columns = self.view.columns
        s.show_bookmarks = not self.bm_pane.isHidden()

    # ================================================================ 状態表示

    def activate(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def update_title(self) -> None:
        self.setWindowTitle(f"{self.doc.title}[*] - {APP_NAME}")
        self.setWindowModified(self.doc.modified)
        for w in self.app.windows:
            w.refresh_window_menu()

    def update_status(self) -> None:
        n = len(self.doc.pages)
        rows = self.view.selected_rows()
        self.lbl_pages.setText(f"全 {n} ページ")
        self.lbl_sel.setText(f"{len(rows)} ページ選択中" if rows else "")
        cur = self.view.currentIndex()
        if cur.isValid() and cur.row() < n:
            w, h = display_size(self.doc.pages[cur.row()])
            self.lbl_size.setText(f"{cur.row() + 1} ページ：{paper_name(w, h)}")
        else:
            self.lbl_size.setText("")

    def update_actions(self) -> None:
        has_pages = bool(self.doc.pages)
        has_sel = bool(self.view.selectionModel().hasSelection()) if self.view.selectionModel() else False
        self.act_undo.setEnabled(self.doc.can_undo())
        self.act_redo.setEnabled(self.doc.can_redo())
        self.act_undo.setText(f"元に戻す：{self.doc.undo_label()}" if self.doc.can_undo() else "元に戻す(&U)")
        self.act_redo.setText(f"やり直し：{self.doc.redo_label()}" if self.doc.can_redo() else "やり直し(&R)")
        for a in (self.act_save, self.act_save_as, self.act_split_save, self.act_nup, self.act_select_all):
            a.setEnabled(has_pages)
        for a in (self.act_extract, self.act_cut, self.act_copy, self.act_rotate_left, self.act_rotate_right,
                  self.act_rotate_180, self.act_duplicate, self.act_delete, self.act_split):
            a.setEnabled(has_sel)
        self.act_paste.setEnabled(bool(self.app.clipboard))

    def refresh_window_menu(self) -> None:
        m = self.window_menu
        m.clear()
        m.addAction(self.act_new_window)
        m.addSeparator()
        for i, w in enumerate(self.app.windows):
            a = m.addAction(f"&{i + 1} {w.doc.title}{' *' if w.doc.modified else ''}")
            a.setCheckable(True)
            a.setChecked(w is self)
            a.triggered.connect(lambda _=False, w=w: w.activate())

    def _fill_recent(self) -> None:
        m = self.recent_menu
        m.clear()
        recent = self.settings.recent
        if not recent:
            a = m.addAction("（なし）")
            a.setEnabled(False)
            return
        for i, p in enumerate(recent):
            a = m.addAction(f"&{(i + 1) % 10} {p}")
            a.triggered.connect(lambda _=False, p=p: self._open_recent(p))
        m.addSeparator()
        m.addAction("履歴を消去", self.settings.clear_recent)

    def _open_recent(self, path: str) -> None:
        if not os.path.exists(path):
            QMessageBox.warning(self, "最近使ったファイル", f"ファイルが見つかりません。\n{path}")
            return
        self.app.open_paths([path], self if self.doc.is_empty() else None)

    # ================================================================ 表示

    def _slider_changed(self, v: int) -> None:
        self.view.set_thumb_size(v)
        self._sync_column_ui()

    def zoom(self, direction: int) -> None:
        cur = self.view.thumb_size
        if direction > 0:
            nxt = next((s for s in SIZE_STEPS if s > cur), SIZE_STEPS[-1])
        else:
            nxt = next((s for s in reversed(SIZE_STEPS) if s < cur), SIZE_STEPS[0])
        self.size_slider.setValue(nxt)

    def set_columns(self, n: int) -> None:
        self.view.set_columns(n)
        self.size_slider.blockSignals(True)
        self.size_slider.setValue(self.view.thumb_size)
        self.size_slider.blockSignals(False)
        self._sync_column_ui()

    def _sync_column_ui(self) -> None:
        n = self.view.columns
        self.col_combo.setCurrentIndex(max(0, self.col_combo.findData(n)))
        for a in self.col_group.actions():
            a.setChecked(a.data() == n)

    def toggle_bookmarks(self) -> None:
        self.set_bookmarks_visible(self.bm_pane.isHidden())

    def set_bookmarks_visible(self, show: bool) -> None:
        self.bm_pane.setVisible(show)
        self.rail.setVisible(not show)
        self.act_show_bm.setChecked(show)
        if not show and self.bm_pane.tree.hasFocus():
            self.view.setFocus()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if self.view.columns:
            QTimer.singleShot(0, lambda: self.set_columns(self.view.columns))

    # ================================================================ ファイル

    def open_file(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "PDFを開く", self.settings.last_dir, PDF_FILTER)
        if paths:
            self.app.open_paths(paths, self if self.doc.is_empty() else None)

    def _ask_orphans(self) -> bool:
        """リンク先のないブックマークがあれば扱いを尋ねる。False ならキャンセル."""
        idx = self.doc.uid_index()
        orphans = [bm.id for bm, _ in iter_bookmarks(self.doc.bookmarks) if bm.target not in idx and not bm.children]
        if not orphans:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("保存")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(f"リンク先のページがないブックマークが {len(orphans)} 件あります。")
        b_keep = box.addButton("そのまま保存", QMessageBox.ButtonRole.AcceptRole)
        b_del = box.addButton("削除して保存", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("キャンセル", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(b_keep)
        box.exec()
        c = box.clickedButton()
        if c is b_del:
            self.doc.delete_bookmarks(orphans)
            return True
        return c is b_keep

    def _write(self, path: str, pages, bookmarks, label="保存しています…") -> bool:
        meta = dict(self.doc.metadata)
        try:
            run_task(self, label, lambda prog, cancel: write_pdf(path, pages, bookmarks, meta, prog, cancel))
            return True
        except Cancelled:
            self.statusBar().showMessage("保存を中止しました", 5000)
        except Busy:
            pass
        except PermissionError:
            QMessageBox.warning(
                self, "保存できません",
                f"ファイルに書き込めません。他のアプリで開かれていないか確認してください。\n{path}",
            )
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "保存できません", f"保存中にエラーが発生しました。\n{e}")
        return False

    def save(self) -> bool:
        if not self.doc.path:
            return self.save_as()
        if self.settings.confirm_overwrite:
            r = QMessageBox.question(self, "上書き保存", f"上書き保存しますか？\n{self.doc.path}")
            if r != QMessageBox.StandardButton.Yes:
                return False
        return self._save_to(self.doc.path)

    def save_as(self) -> bool:
        start = self.doc.path or os.path.join(self.settings.last_dir, "無題.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "名前を付けて保存", start, PDF_FILTER)
        if not path:
            return False
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        return self._save_to(path)

    def _save_to(self, path: str) -> bool:
        if not self.doc.pages:
            return False
        if not self._ask_orphans():
            return False
        if self._write(path, list(self.doc.pages), self.doc.bookmarks):
            self.doc.mark_saved(path)
            self.settings.add_recent(path)
            self.statusBar().showMessage(f"保存しました：{path}", 5000)
            return True
        return False

    def _insert_position(self) -> int:
        rows = self.view.selected_rows()
        return rows[-1] + 1 if rows else len(self.doc.pages)

    def insert_file(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "挿入するPDF", self.settings.last_dir, PDF_FILTER)
        if paths:
            self.insert_paths(paths, self._insert_position())

    def insert_paths(self, paths: list[str], index: int) -> None:
        sources = self.app.load_sources(self, paths)
        if not sources:
            return
        pages, bms = self.app.import_pages(sources)
        self.doc.insert_pages(index, pages, bms, "ファイルの挿入")
        self.view.select_uids([p.uid for p in pages])
        self.view.setFocus()

    def extract(self) -> None:
        uids = self.view.selected_uids()
        if not uids:
            return
        base = Path(self.doc.path).stem if self.doc.path else "無題"
        start = os.path.join(self.settings.last_dir, f"{base}_抜粋.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "選択ページを書き出し", start, PDF_FILTER)
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        nodes = self.doc.nodes_by_uid(uids)
        bms = ops.filter_bookmarks(self.doc.bookmarks, set(uids))
        if self._write(path, nodes, bms, "書き出しています…"):
            self.settings.add_recent(path)
            self.statusBar().showMessage(f"{len(nodes)} ページを書き出しました：{path}", 5000)

    def split_save(self) -> None:
        if not self.doc.pages:
            return
        base = Path(self.doc.path).stem if self.doc.path else "無題"
        folder = os.path.dirname(self.doc.path) if self.doc.path else self.settings.last_dir
        dlg = SplitSaveDialog(self, folder, base, bool(self.doc.bookmarks))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        opt = dlg.options()
        pages = list(self.doc.pages)
        groups: list[list] = []
        if opt.mode == "each":
            groups = [[p] for p in pages]
        elif opt.mode == "every":
            groups = [pages[i : i + opt.every] for i in range(0, len(pages), opt.every)]
        else:
            idx = self.doc.uid_index()
            starts = sorted({i for bm in self.doc.bookmarks if (i := ops.first_target_index(bm, idx)) is not None})
            if not starts or starts[0] != 0:
                starts = [0] + starts
            bounds = starts + [len(pages)]
            groups = [pages[a:b] for a, b in zip(bounds, bounds[1:]) if b > a]
        width = max(3, len(str(len(groups))))
        jobs = []
        for i, g in enumerate(groups):
            path = os.path.join(opt.folder, f"{opt.basename}_{i + 1:0{width}d}.pdf")
            jobs.append((path, g, ops.filter_bookmarks(self.doc.bookmarks, {p.uid for p in g})))
        exists = [j[0] for j in jobs if os.path.exists(j[0])]
        if exists:
            r = QMessageBox.question(
                self, "分割保存", f"{len(exists)} 個のファイルが既にあります。上書きしますか？\n{exists[0]} など"
            )
            if r != QMessageBox.StandardButton.Yes:
                return
        meta = dict(self.doc.metadata)

        def task(progress, cancelled):
            for k, (path, g, bms) in enumerate(jobs):
                if cancelled():
                    raise Cancelled()
                write_pdf(path, g, bms, meta)
                progress(k + 1, len(jobs))

        try:
            run_task(self, "分割して保存しています…", task)
            self.statusBar().showMessage(f"{len(jobs)} 個のファイルに分割して保存しました", 5000)
        except Cancelled:
            self.statusBar().showMessage("分割保存を中止しました", 5000)
        except Busy:
            pass
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "分割保存", f"保存中にエラーが発生しました。\n{e}")

    def quit_all(self) -> None:
        for w in list(self.app.windows):
            if not w.close():
                return

    def closeEvent(self, e) -> None:
        if self.doc.modified:
            self.activate()
            r = ask_save_changes(self, self.doc.title)
            if r == "cancel" or (r == "save" and not self.save()):
                e.ignore()
                return
        self._save_settings()
        self.app.window_closed(self)
        e.accept()

    # ================================================================ ドロップ

    def dragEnterEvent(self, e) -> None:
        from .thumbview import pdf_paths

        if pdf_paths(e.mimeData()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        from .thumbview import pdf_paths

        paths = pdf_paths(e.mimeData())
        if paths:
            e.acceptProposedAction()
            QTimer.singleShot(0, lambda: self.on_files_dropped(paths, len(self.doc.pages)))

    def on_files_dropped(self, paths: list[str], index: int) -> None:
        self.activate()
        if self.doc.is_empty():
            self.app.open_paths(paths, self)
            return
        choice = ask_drop_action(self, len(paths), index < len(self.doc.pages))
        if choice == "end":
            self.insert_paths(paths, len(self.doc.pages))
        elif choice == "here":
            self.insert_paths(paths, index)
        elif choice == "new":
            self.app.open_paths(paths, None)

    def on_pages_dropped(self, src_id: int, uids: list[int], index: int, move: bool) -> None:
        if src_id == self.doc.id:
            if move:
                self.doc.move_pages(uids, index)
                self.view.select_uids(uids)
            else:
                nodes = [cloned(n) for n in self.doc.nodes_by_uid(uids)]
                self.doc.insert_pages(index, nodes, label="ページのコピー")
                self.view.select_uids([n.uid for n in nodes])
            return
        src = self.app.find_doc(src_id)
        if src is None:
            return
        nodes = [cloned(n) for n in src.nodes_by_uid(uids)]
        if not nodes:
            return
        self.doc.insert_pages(index, nodes, label="ページの移動" if move else "ページのコピー")
        if move:
            src.delete_pages(uids)
        self.view.select_uids([n.uid for n in nodes])
        self.activate()
        self.view.setFocus()

    # ================================================================ ページ操作

    def rotate(self, delta: int) -> None:
        self.doc.rotate_pages(self.view.selected_uids(), delta)

    def _delete_one(self, uid: int) -> None:
        sel = set(self.view.selected_uids())
        # ゴミ箱アイコンを押したページが選択中なら選択ページ全体、そうでなければそのページだけ
        self._delete(list(sel) if uid in sel and len(sel) > 1 else [uid])

    def delete_selected(self) -> None:
        self._delete(self.view.selected_uids())

    def _delete(self, uids: list[int]) -> None:
        if not uids:
            return
        rows = [i for i, p in enumerate(self.doc.pages) if p.uid in set(uids)]
        first = rows[0] if rows else 0
        self.doc.delete_pages(uids)
        if self.doc.pages:
            nxt = self.doc.pages[min(first, len(self.doc.pages) - 1)]
            self.view.select_uids([nxt.uid])
        self.statusBar().showMessage(f"{len(uids)} ページを削除しました（Ctrl+Z で元に戻せます）", 5000)

    def duplicate(self) -> None:
        new = self.doc.duplicate_pages(self.view.selected_uids())
        self.view.select_uids(new)

    def insert_blank(self) -> None:
        rows = self.view.selected_rows()
        ref = self.doc.pages[rows[-1]] if rows else (self.doc.pages[-1] if self.doc.pages else None)
        node = ops.blank_like(ref)
        self.doc.insert_pages(self._insert_position(), [node], label="白紙ページの挿入")
        self.view.select_uids([node.uid])

    def nup(self) -> None:
        uids = self.view.selected_uids()
        count = len(uids) if len(uids) > 1 else len(self.doc.pages)
        if len(uids) <= 1:
            uids = []  # 1ページ以下の選択なら全ページを対象にする
        dlg = NUpDialog(self, count)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new = self.doc.nup_pages(uids, dlg.options())
        self.view.select_uids(new)

    def split(self) -> None:
        uids = self.view.selected_uids()
        if not uids:
            return
        dlg = SplitDialog(self, len(uids))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        mode, rtl = dlg.values()
        new = self.doc.split_pages(uids, mode, rtl)
        self.view.select_uids(new)

    def copy(self) -> None:
        nodes = self.doc.nodes_by_uid(self.view.selected_uids())
        if nodes:
            self.app.copy_to_clipboard(nodes)
            self.statusBar().showMessage(f"{len(nodes)} ページをコピーしました", 3000)

    def cut(self) -> None:
        uids = self.view.selected_uids()
        if uids:
            self.app.copy_to_clipboard(self.doc.nodes_by_uid(uids))
            self._delete(uids)

    def paste(self) -> None:
        nodes = self.app.clipboard_clones()
        if not nodes:
            return
        self.doc.insert_pages(self._insert_position(), nodes, label="貼り付け")
        self.view.select_uids([n.uid for n in nodes])

    def _view_menu(self, pos) -> None:
        idx = self.view.indexAt(pos)
        if idx.isValid() and not self.view.selectionModel().isSelected(idx):
            self.view.select_uids([self.doc.pages[idx.row()].uid], scroll=False)
        m = QMenu(self)
        for a in (self.act_rotate_right, self.act_rotate_left, self.act_rotate_180, None, self.act_cut,
                  self.act_copy, self.act_paste, None, self.act_duplicate, self.act_blank, self.act_delete, None,
                  self.act_extract, self.act_bm_add, None, self.act_nup, self.act_split):
            m.addSeparator() if a is None else m.addAction(a)
        m.exec(self.view.viewport().mapToGlobal(pos))

    # ================================================================ ブックマーク

    def _current_page_uid(self) -> int | None:
        cur = self.view.currentIndex()
        if cur.isValid() and cur.row() < len(self.doc.pages) and self.view.selectionModel().isSelected(cur):
            return self.doc.pages[cur.row()].uid
        uids = self.view.selected_uids()
        return uids[0] if uids else None

    def add_bookmark(self, as_child: bool = False, target: int | None = None,
                     parent_id=..., position: int | None = None) -> None:
        if target is None:
            target = self._current_page_uid()
        idx = self.doc.uid_index()
        title = f"{idx[target] + 1} ページ" if target in idx else "新しいブックマーク"
        if parent_id is ...:
            from ..model import find_bookmark

            cur = self.bm_pane.current_id()
            found = find_bookmark(self.doc.bookmarks, cur) if cur is not None else None
            if found and as_child:
                parent_id, position = found[0].id, len(found[0].children)
            elif found:
                _, siblings, i, parent = found
                parent_id, position = (parent.id if parent else None), i + 1
            else:
                # 選択がなければ、ページ順に合う位置のトップレベルに入れる
                parent_id = None
                page_i = idx.get(target, len(self.doc.pages))
                position = 0
                for i, bm in enumerate(self.doc.bookmarks):
                    first = ops.first_target_index(bm, idx)
                    if first is not None and first <= page_i:
                        position = i + 1
        if self.bm_pane.isHidden():
            self.set_bookmarks_visible(True)
        bm_id = self.doc.add_bookmark(title, target, parent_id, position if position is not None else 0)
        self.bm_pane.select(bm_id, edit=True)

    def _set_bookmark_target(self, bm_id: int) -> None:
        uid = self._current_page_uid()
        if uid is None:
            QMessageBox.information(self, "ブックマーク", "リンク先にするページをサムネイル一覧で選択してください。")
            return
        self.doc.set_bookmark_target(bm_id, uid)

    def _pages_dropped_on_bookmarks(self, doc_id: int, uids: list[int], parent_id, position: int) -> None:
        if doc_id != self.doc.id or not uids:
            self.statusBar().showMessage("ブックマークは同じウインドウのページにだけ作成できます", 5000)
            return
        self.add_bookmark(False, uids[0], parent_id, position)

    # ================================================================ その他

    def open_settings(self) -> None:
        dlg = SettingsDialog(self, self.settings)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dlg.apply()

    def about(self) -> None:
        QMessageBox.about(
            self,
            f"{APP_NAME}について",
            f"<h3>{APP_NAME_FULL}</h3>"
            f"<p>バージョン {__version__}</p>"
            "<p>PDFのページ編集（結合・分離・並べ替え・回転）と<br>ブックマーク編集のためのアプリです。</p>"
            "<p>MITライセンス</p>",
        )

    def show_licenses(self) -> None:
        from ..app import resource_path

        texts = []
        for name in ("LICENSE", "THIRD-PARTY-LICENSES.md"):
            p = resource_path(name)
            if p.exists():
                texts.append(p.read_text(encoding="utf-8"))
        dlg = QDialog(self)
        dlg.setWindowTitle("ライセンス情報")
        dlg.resize(720, 560)
        lay = QVBoxLayout(dlg)
        tb = QTextBrowser()
        tb.setOpenExternalLinks(True)
        tb.setMarkdown("\n\n---\n\n".join(texts) if texts else "ライセンスファイルが見つかりません。")
        lay.addWidget(tb)
        box = _buttons(dlg, "閉じる")
        box.button(box.StandardButton.Cancel).hide()
        lay.addWidget(box)
        dlg.exec()
