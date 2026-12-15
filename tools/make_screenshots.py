"""README 用のスクリーンショットを作成する.

    .venv\\Scripts\\python tools\\make_screenshots.py

画面を表示せずに（offscreen）見本PDFを開いた状態を撮影し、docs/images/ に保存する。
利用者の設定ファイルは変更しない。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
sys.path.insert(0, str(ROOT / "src"))

from pypdf import PdfWriter  # noqa: E402
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject  # noqa: E402

A4 = (595.28, 841.89)
ACCENTS = [(0.0, 0.09, 0.76), (0.0, 0.45, 0.35), (0.72, 0.36, 0.0), (0.55, 0.1, 0.55)]


def _page_stream(pw: float, ph: float, title: str, sub: str, accent, page_no: int) -> bytes:
    r, g, b = accent
    ops = [
        f"{r} {g} {b} rg 0 {ph - 120} {pw} 120 re f",  # 見出し帯
        f"1 1 1 rg BT /F2 34 Tf 48 {ph - 75} Td ({title}) Tj ET",
        f"1 1 1 rg BT /F1 14 Tf 48 {ph - 102} Td ({sub}) Tj ET",
    ]
    y = ph - 170
    # 本文の代わりの灰色の行
    for i in range(22):
        width = pw - 96 - (i * 37 % 120 if i % 6 != 5 else 260)
        ops.append(f"0.80 0.80 0.83 rg 48 {y} {width} 7 re f")
        y -= 20
        if i == 8:
            ops.append(f"{r} {g} {b} rg 48 {y - 120} {pw - 96} 120 re f")  # 図の代わりの箱
            ops.append(f"1 1 1 rg BT /F1 16 Tf 64 {y - 70} Td (Figure {page_no}) Tj ET")
            y -= 150
    ops.append(f"0.4 0.4 0.45 rg BT /F1 11 Tf {pw / 2 - 8} 30 Td ({page_no}) Tj ET")
    return "\n".join(ops).encode()


def make_sample(path: Path, chapters: list[tuple[str, int]], size=A4, start_accent=0) -> None:
    w = PdfWriter()
    f1 = w._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    }))
    f2 = w._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica-Bold"),
    }))
    page_no = 0
    marks = []
    for ci, (name, n) in enumerate(chapters):
        accent = ACCENTS[(ci + start_accent) % len(ACCENTS)]
        for k in range(n):
            page_no += 1
            page = w.add_blank_page(*size)
            s = DecodedStreamObject()
            s.set_data(_page_stream(*size, name if k == 0 else f"{name}", f"Section {ci + 1}.{k + 1}", accent, page_no))
            page[NameObject("/Contents")] = w._add_object(s)
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): f1, NameObject("/F2"): f2})
            })
            marks.append((ci, k, page_no - 1))
    titles = ["はじめに", "基本操作", "ページ編集", "ブックマーク", "付録"]
    parents = {}
    for ci, k, idx in marks:
        if k == 0:
            parents[ci] = w.add_outline_item(title=f"第{ci + 1}章 {titles[ci % len(titles)]}", page_number=idx)
        elif k <= 2:
            w.add_outline_item(title=f"{ci + 1}.{k} 節", page_number=idx, parent=parents[ci])
    with open(path, "wb") as fh:
        w.write(fh)


def main() -> None:
    from PySide6.QtCore import QPoint, QSettings, Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QApplication

    from pagekobo.app import App
    from pagekobo.ui import style
    from pagekobo.ui.dialogs import NUpDialog

    OUT.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="pagekobo-shots-"))
    sample = tmp / "操作ガイド.pdf"
    make_sample(sample, [("Introduction", 3), ("Basics", 4), ("Editing", 4), ("Bookmarks", 3)])
    other = tmp / "資料B.pdf"
    make_sample(other, [("Appendix", 3), ("Data", 3)], start_accent=2)

    qapp = QApplication(sys.argv)
    style.apply(qapp)
    app = App(qapp)
    app.settings.q = QSettings(str(tmp / "settings.ini"), QSettings.Format.IniFormat)

    def pump(sec: float = 0.4) -> None:
        end = time.time() + sec
        while time.time() < end:
            qapp.processEvents()
            time.sleep(0.01)

    def framed(widget, dialog: bool = False) -> QImage:
        """offscreen ではタイトルバーが描かれないため、簡易的な枠とタイトルを描き足す."""
        body = widget.grab().toImage()
        bar = 34
        img = QImage(body.width() + 2, body.height() + bar + 1, QImage.Format.Format_RGB32)
        img.fill(QColor("#8E9199"))
        p = QPainter(img)
        p.fillRect(1, 1, body.width(), bar - 1, QColor("#F3F3F3"))
        icon = widget.windowIcon().pixmap(18, 18)
        p.drawPixmap(12, (bar - 18) // 2 + 1, icon)
        f = qapp.font()
        f.setPointSizeF(9.5)
        p.setFont(f)
        p.setPen(QColor("#1A1A1C"))
        glyphs = ("\u2715",) if dialog else ("\u2715", "\u25A1", "\u2014")  # 閉じる・最大化・最小化
        text_w = body.width() - 38 - 46 * len(glyphs)
        title = p.fontMetrics().elidedText(widget.windowTitle().replace("[*]", ""), Qt.TextElideMode.ElideRight, text_w)
        p.drawText(38, 1, text_w, bar - 1, Qt.AlignmentFlag.AlignVCenter, title)
        p.setPen(QColor("#1A1A1C"))
        x = body.width() - 30
        for glyph in glyphs:
            p.drawText(x - 8, 1, 30, bar - 1, Qt.AlignmentFlag.AlignCenter, glyph)
            x -= 46
        p.drawImage(1, bar, body)
        p.end()
        return img

    def shot(widget, name: str, dialog: bool = False) -> None:
        framed(widget, dialog).save(str(OUT / name))
        print("saved", OUT / name)

    def crop_view(name: str) -> None:
        img = w.grab()
        origin = w.view.viewport().mapTo(w, QPoint(0, 0))
        img.copy(origin.x(), origin.y(), 735, 250).save(str(OUT / name))
        print("saved", OUT / name)

    # 1. メイン画面
    w = app.new_window()
    w.resize(1280, 800)
    app.open_paths([str(sample)], w)
    w.set_columns(0)
    w.size_slider.setValue(160)
    v = w.view
    v.select_uids([w.doc.pages[4].uid, w.doc.pages[5].uid])
    w.bm_pane.tree.expandAll()
    pump(1.5)
    shot(w, "main.png")

    # 2. ドラッグ中（挿入位置の青い線）
    v.select_uids([])
    v._drop_index = 2
    v.viewport().update()
    pump(0.3)
    crop_view("drag.png")
    v._drop_index = None

    # 3. 面付けした結果（2ページ→1枚）
    w.doc.nup_pages([p.uid for p in w.doc.pages[:4]], __import__("pagekobo.ops", fromlist=["x"]).NUpOptions(2))
    v.select_uids([])
    pump(1.0)
    crop_view("nup_result.png")
    w.doc.undo()
    pump(0.3)

    # 4. 面付けダイアログ
    dlg = NUpDialog(w, 4)
    dlg.resize(470, dlg.sizeHint().height())
    dlg.show()
    pump(0.3)
    shot(dlg, "nup_dialog.png", dialog=True)
    dlg.close()

    # 5. 複数ウインドウ（2つを並べた画像を合成）
    w.resize(900, 620)
    w.set_bookmarks_visible(False)
    w2 = app.new_window()
    w2.resize(900, 620)
    app.open_paths([str(other)], w2)
    w2.set_bookmarks_visible(False)
    w2.view.select_uids([w2.doc.pages[1].uid])
    w.view._drop_index = 3
    pump(1.5)
    a, b = framed(w), framed(w2)
    gap = 28
    canvas = QImage(a.width() + b.width() + gap + 24, max(a.height(), b.height()) + 60, QImage.Format.Format_RGB32)
    canvas.fill(QColor("#C9CDD6"))
    p = QPainter(canvas)
    p.drawImage(QPoint(12, 12), a)
    p.drawImage(QPoint(a.width() + 12 + gap, 48), b)
    p.end()
    canvas.save(str(OUT / "multi_window.png"))
    print("saved", OUT / "multi_window.png")
    w.view._drop_index = None

    for x in (w, w2):
        x.doc._saved_marker = x.doc._marker  # 終了時の保存確認を出さない
    qapp.closeAllWindows()
    app.shutdown()


if __name__ == "__main__":
    main()
