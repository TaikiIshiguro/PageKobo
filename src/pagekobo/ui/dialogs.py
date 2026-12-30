"""各種ダイアログと、重い処理をバックグラウンドで実行するヘルパ."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEventLoop, QThread, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import ops
from ..geometry import PAPER_SIZES
from ..pdfio import Cancelled

# ---------------------------------------------------------------- バックグラウンド処理


class Busy(Exception):
    """別の処理を実行中."""


class _Worker(QThread):
    progressed = Signal(int, int)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.result = None
        self.error: BaseException | None = None
        self.cancel = False

    def run(self) -> None:
        try:
            self.result = self.fn(lambda i, n: self.progressed.emit(i, n), lambda: self.cancel)
        except BaseException as e:  # noqa: BLE001 - UIスレッドへ引き渡す
            self.error = e


_busy = False


def run_task(parent: QWidget | None, label: str, fn, cancellable: bool = True):
    """fn(progress, cancelled) を別スレッドで実行し、進捗ダイアログを表示しながら待つ.

    キャンセルされた場合は pdfio.Cancelled を送出する。
    """
    global _busy
    if _busy:
        raise Busy()
    _busy = True
    worker = _Worker(fn)
    dlg = QProgressDialog(label, "キャンセル" if cancellable else None, 0, 0, parent)
    dlg.setWindowTitle("処理中")
    dlg.setWindowModality(Qt.WindowModality.WindowModal)
    dlg.setMinimumDuration(300)
    dlg.setAutoReset(False)
    dlg.setAutoClose(False)
    if not cancellable:
        dlg.setCancelButton(None)

    def on_progress(i: int, n: int) -> None:
        if dlg.maximum() != n:
            dlg.setMaximum(n)
        dlg.setValue(i)

    worker.progressed.connect(on_progress)
    dlg.canceled.connect(lambda: setattr(worker, "cancel", True))
    loop = QEventLoop()
    worker.finished.connect(loop.quit)
    QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
    try:
        dlg.setValue(0)
        worker.start()
        loop.exec()
        worker.wait()
    finally:
        QApplication.restoreOverrideCursor()
        dlg.canceled.disconnect()  # close() でも canceled が出るため
        dlg.reset()  # 遅延表示タイマーを止める（残すと次のダイアログの上に「処理中」が出る）
        dlg.close()
        dlg.deleteLater()
        _busy = False
    if worker.error is not None:
        raise worker.error
    if worker.cancel:
        raise Cancelled()
    return worker.result


# ---------------------------------------------------------------- 共通部品


def _buttons(dlg: QDialog, ok_text: str = "OK") -> QDialogButtonBox:
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    box.button(QDialogButtonBox.StandardButton.Ok).setText(ok_text)
    box.button(QDialogButtonBox.StandardButton.Ok).setDefault(True)
    box.button(QDialogButtonBox.StandardButton.Cancel).setText("キャンセル")
    box.accepted.connect(dlg.accept)
    box.rejected.connect(dlg.reject)
    return box


def _radio_group(title: str, options: list[tuple[str, object]], current) -> tuple[QGroupBox, QButtonGroup, list]:
    box = QGroupBox(title)
    lay = QVBoxLayout(box)
    group = QButtonGroup(box)
    values = []
    for i, (text, value) in enumerate(options):
        rb = QRadioButton(text)
        rb.setChecked(value == current)
        group.addButton(rb, i)
        lay.addWidget(rb)
        values.append(value)
    return box, group, values


# ---------------------------------------------------------------- 面付け


class NUpDialog(QDialog):
    def __init__(self, parent, target_count: int, opt: ops.NUpOptions | None = None):
        super().__init__(parent)
        self.setWindowTitle("面付け（複数ページを1枚にまとめる）")
        opt = opt or ops.NUpOptions()
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"対象：{target_count} ページ"))

        g1, self.per_group, self.per_values = _radio_group(
            "1枚あたりのページ数",
            [("2ページ（例：A4縦×2 → A3横）", 2), ("4ページ（2×2）", 4)],
            opt.per_sheet,
        )
        lay.addWidget(g1)
        g2, self.order_group, self.order_values = _radio_group(
            "並び順", [("左から右（横書き・左綴じ）", False), ("右から左（縦書き・右綴じ）", True)], opt.rtl
        )
        lay.addWidget(g2)

        form = QFormLayout()
        self.paper = QComboBox()
        self.paper.addItem("自動（元のページサイズに合わせる）", "auto")
        for name in PAPER_SIZES:
            self.paper.addItem(name, name)
        self.paper.setCurrentIndex(max(0, self.paper.findData(opt.paper)))
        form.addRow("出力用紙", self.paper)
        self.margin = QDoubleSpinBox()
        self.margin.setRange(0, 50)
        self.margin.setSuffix(" mm")
        self.margin.setValue(opt.margin_mm)
        form.addRow("余白", self.margin)
        lay.addLayout(form)
        note = QLabel("※ 面付け・分割したページでは、リンクやコメントなどの注釈は保持されません。")
        note.setStyleSheet("color: #626264;")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addWidget(_buttons(self, "面付けする"))

    def options(self) -> ops.NUpOptions:
        return ops.NUpOptions(
            per_sheet=self.per_values[self.per_group.checkedId()],
            rtl=self.order_values[self.order_group.checkedId()],
            paper=self.paper.currentData(),
            margin_mm=self.margin.value(),
        )


class SplitDialog(QDialog):
    def __init__(self, parent, target_count: int):
        super().__init__(parent)
        self.setWindowTitle("ページの分割（1ページを複数ページに分ける）")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"対象：{target_count} ページ"))
        g1, self.mode_group, self.mode_values = _radio_group(
            "分割方法",
            [("左右に2分割（例：A3横 → A4縦×2）", "lr"), ("上下に2分割", "tb"), ("4分割（2×2）", "4")],
            "lr",
        )
        lay.addWidget(g1)
        g2, self.order_group, self.order_values = _radio_group(
            "並び順", [("左から右（横書き・左綴じ）", False), ("右から左（縦書き・右綴じ）", True)], False
        )
        lay.addWidget(g2)
        note = QLabel("※ 面付け・分割したページでは、リンクやコメントなどの注釈は保持されません。")
        note.setStyleSheet("color: #626264;")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addWidget(_buttons(self, "分割する"))

    def values(self) -> tuple[str, bool]:
        return self.mode_values[self.mode_group.checkedId()], self.order_values[self.order_group.checkedId()]


# ---------------------------------------------------------------- 分割保存


@dataclass
class SplitSaveOptions:
    mode: str  # 'each' | 'every' | 'bookmarks'
    every: int
    folder: str
    basename: str


class SplitSaveDialog(QDialog):
    def __init__(self, parent, default_folder: str, basename: str, has_bookmarks: bool):
        super().__init__(parent)
        self.setWindowTitle("ファイルを分割して保存")
        lay = QVBoxLayout(self)
        box = QGroupBox("分割方法")
        bl = QVBoxLayout(box)
        self.group = QButtonGroup(self)
        self.rb_each = QRadioButton("1ページずつ")
        self.rb_every = QRadioButton("指定ページ数ごと")
        self.rb_bm = QRadioButton("ブックマーク（第1階層）ごと")
        self.rb_bm.setEnabled(has_bookmarks)
        self.rb_each.setChecked(True)
        self.every = QSpinBox()
        self.every.setRange(1, 100000)
        self.every.setValue(2)
        self.every.setSuffix(" ページ")
        row = QHBoxLayout()
        row.addWidget(self.rb_every)
        row.addWidget(self.every)
        row.addStretch()
        for rb in (self.rb_each, self.rb_every, self.rb_bm):
            self.group.addButton(rb)
        bl.addWidget(self.rb_each)
        bl.addLayout(row)
        bl.addWidget(self.rb_bm)
        lay.addWidget(box)

        form = QFormLayout()
        frow = QHBoxLayout()
        self.folder = QLineEdit(default_folder)
        browse = QPushButton("参照…")
        browse.clicked.connect(self._browse)
        frow.addWidget(self.folder, 1)
        frow.addWidget(browse)
        form.addRow("保存先フォルダ", frow)
        self.basename = QLineEdit(basename)
        form.addRow("ファイル名", self.basename)
        hint = QLabel("ファイル名の後ろに _001, _002 … の連番が付きます。")
        hint.setStyleSheet("color: #626264;")
        form.addRow("", hint)
        lay.addLayout(form)
        lay.addWidget(_buttons(self, "保存する"))

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "保存先フォルダ", self.folder.text())
        if d:
            self.folder.setText(d)

    def accept(self) -> None:
        if not os.path.isdir(self.folder.text()):
            QMessageBox.warning(self, "分割保存", "保存先フォルダが見つかりません。")
            return
        if not self.basename.text().strip():
            QMessageBox.warning(self, "分割保存", "ファイル名を入力してください。")
            return
        super().accept()

    def options(self) -> SplitSaveOptions:
        mode = "each" if self.rb_each.isChecked() else "every" if self.rb_every.isChecked() else "bookmarks"
        return SplitSaveOptions(mode, self.every.value(), self.folder.text(), self.basename.text().strip())


# ---------------------------------------------------------------- 環境設定


class SettingsDialog(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle("環境設定")
        self.settings = settings
        lay = QVBoxLayout(self)
        g, self.bm_group, self.bm_values = _radio_group(
            "ファイルを挿入・結合するときのブックマーク",
            [
                ("ファイル名のブックマークの下にまとめる", "wrap"),
                ("そのまま取り込む", "flat"),
                ("取り込まない", "none"),
            ],
            settings.bookmark_import,
        )
        lay.addWidget(g)
        self.confirm_overwrite = QCheckBox("上書き保存の前に確認する")
        self.confirm_overwrite.setChecked(settings.confirm_overwrite)
        lay.addWidget(self.confirm_overwrite)
        lay.addWidget(_buttons(self))

    def apply(self) -> None:
        self.settings.bookmark_import = self.bm_values[self.bm_group.checkedId()]
        self.settings.confirm_overwrite = self.confirm_overwrite.isChecked()


# ---------------------------------------------------------------- ライセンス情報


def license_documents(base: Path) -> list[tuple[str, Path]]:
    """(表示名, ファイル) の一覧。base は LICENSE や licenses/ が置かれたフォルダ."""
    docs = [("頁工房（本体）", base / "LICENSE"), ("使用ライブラリの一覧", base / "THIRD-PARTY-LICENSES.md")]
    folder = base / "licenses"
    files = sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: p.as_posix().lower())
    docs += [(p.relative_to(folder).as_posix(), p) for p in files]
    return [(name, p) for name, p in docs if p.is_file()]


class LicenseDialog(QDialog):
    """左の一覧で選んだライセンスの全文を右に表示する."""

    def __init__(self, parent, base: Path):
        super().__init__(parent)
        self.setWindowTitle("ライセンス情報")
        self.resize(960, 620)
        self.docs = license_documents(base)
        self.list = QListWidget()
        self.list.setAccessibleName("ライセンスの一覧")
        for name, _ in self.docs:
            self.list.addItem(name)
            self.list.item(self.list.count() - 1).setToolTip(name)
        self.text = QTextBrowser()
        self.text.setAccessibleName("ライセンスの全文")
        self.text.setOpenExternalLinks(True)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.list)
        split.addWidget(self.text)
        split.setSizes([280, 680])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        lay = QVBoxLayout(self)
        lay.addWidget(split, 1)
        box = QDialogButtonBox()
        box.addButton("閉じる", QDialogButtonBox.ButtonRole.RejectRole)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.list.currentRowChanged.connect(self._show)
        if self.docs:
            self.list.setCurrentRow(0)
        else:
            self.text.setPlainText("ライセンスファイルが見つかりません。")

    def _show(self, row: int) -> None:
        path = self.docs[row][1]
        data = path.read_bytes()
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError:  # FreeType のライセンス文など
            content = data.decode("cp1252", errors="replace")
        if path.name == "THIRD-PARTY-LICENSES.md":
            self.text.setMarkdown(content)
        else:
            self.text.setPlainText(content)


# ---------------------------------------------------------------- 確認ダイアログ


def ask_drop_action(parent, file_count: int, can_insert_here: bool) -> str | None:
    """編集中のウインドウにPDFがドロップされたときの扱いを選ばせる."""
    box = QMessageBox(parent)
    box.setWindowTitle("PDFファイルのドロップ")
    box.setIcon(QMessageBox.Icon.Question)
    what = "PDFファイル" if file_count == 1 else f"{file_count} 個のPDFファイル"
    box.setText(f"{what}をどのように開きますか？")
    b_end = box.addButton("末尾に追加", QMessageBox.ButtonRole.AcceptRole)
    b_here = box.addButton("ドロップ位置に挿入", QMessageBox.ButtonRole.AcceptRole) if can_insert_here else None
    b_new = box.addButton("別ウインドウで開く", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("キャンセル", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(b_end)
    box.exec()
    clicked = box.clickedButton()
    if clicked is b_end:
        return "end"
    if b_here is not None and clicked is b_here:
        return "here"
    if clicked is b_new:
        return "new"
    return None


def ask_save_changes(parent, title: str) -> str:
    """'save' / 'discard' / 'cancel'."""
    box = QMessageBox(parent)
    box.setWindowTitle("保存の確認")
    box.setIcon(QMessageBox.Icon.Warning)
    box.setText(f"「{title}」は変更されています。保存しますか？")
    b_save = box.addButton("保存する", QMessageBox.ButtonRole.AcceptRole)
    b_discard = box.addButton("保存しない", QMessageBox.ButtonRole.DestructiveRole)
    box.addButton("キャンセル", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(b_save)
    box.exec()
    c = box.clickedButton()
    return "save" if c is b_save else "discard" if c is b_discard else "cancel"


def ask_password(parent, filename: str, retry: bool) -> str | None:
    dlg = QDialog(parent)
    dlg.setWindowTitle("パスワード")
    lay = QVBoxLayout(dlg)
    msg = "パスワードが違います。" if retry else "このPDFはパスワードで保護されています。"
    lay.addWidget(QLabel(f"{msg}\n{filename}"))
    edit = QLineEdit()
    edit.setEchoMode(QLineEdit.EchoMode.Password)
    lay.addWidget(edit)
    lay.addWidget(_buttons(dlg, "開く"))
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    return edit.text()
