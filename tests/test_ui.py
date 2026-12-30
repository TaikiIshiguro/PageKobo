import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    from PySide6.QtCore import QSettings

    from pagekobo.app import App

    qapp = QApplication.instance() or QApplication([])
    a = App(qapp)
    # 利用者の実際の設定ファイルを書き換えないよう、一時ファイルに差し替える
    ini = tmp_path_factory.mktemp("settings") / "settings.ini"
    a.settings.q = QSettings(str(ini), QSettings.Format.IniFormat)
    yield a
    for w in list(a.windows):
        w.close()
    a.renderer.shutdown()


def test_thumbnail_view_accepts_drops(app):
    # 回帰テスト: setMovement(Static) でビューポートのドロップ受付が無効になり、並べ替えできなかった
    w = app.new_window()
    assert w.view.dragEnabled()
    assert w.view.viewport().acceptDrops()
    assert w.bm_pane.tree.viewport().acceptDrops()


def test_bookmark_pane_can_be_collapsed(app):
    w = app.new_window()
    w.bm_pane.btn_collapse.click()
    assert w.bm_pane.isHidden() and not w.rail.isHidden() and not w.act_show_bm.isChecked()
    w.btn_expand.click()
    assert not w.bm_pane.isHidden() and w.rail.isHidden() and w.act_show_bm.isChecked()


def test_progress_dialog_does_not_reappear_after_task(app):
    # 回帰テスト: すぐ終わった処理の「処理中」が、直後に開いたパスワード入力の上へ遅れて表示された
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QDialog, QProgressDialog

    from pagekobo.ui.dialogs import run_task

    w = app.new_window()
    seen = []
    loop = QEventLoop()

    def open_file():
        run_task(w, "読み込み中", lambda progress, cancelled: None)
        dlg = QDialog(w)  # パスワード入力の代わり

        def check():
            seen.extend(d for d in w.findChildren(QProgressDialog) if d.isVisible())
            dlg.reject()

        QTimer.singleShot(800, check)
        dlg.exec()
        loop.quit()

    # 実際の操作と同じく、イベント処理の中から実行する（deleteLater がすぐには働かない）
    QTimer.singleShot(0, open_file)
    loop.exec()
    assert not seen


def test_license_dialog_shows_full_texts(app):
    from pagekobo.app import resource_path
    from pagekobo.ui.dialogs import LicenseDialog

    dlg = LicenseDialog(app.new_window(), resource_path(""))
    names = [name for name, _ in dlg.docs]
    for name, phrase in (
        ("頁工房（本体）", "MIT License"),
        ("Qt-PySide6/LGPL-3.0.txt", "GNU LESSER GENERAL PUBLIC LICENSE"),
        ("Qt-PySide6/GPL-3.0.txt", "END OF TERMS AND CONDITIONS"),
    ):
        dlg.list.setCurrentRow(names.index(name))
        assert phrase in dlg.text.toPlainText()


def _pdf(path, pages, outline=None):
    from pypdf import PdfWriter

    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(200, 300)
    if outline:
        w.add_outline_item(title=outline, page_number=1)
    w.write(str(path))
    return str(path)


def test_opening_multiple_files_creates_no_filename_bookmarks(app, tmp_path):
    paths = [_pdf(tmp_path / "a.pdf", 2, "元からある章"), _pdf(tmp_path / "b.pdf", 2)]
    app.settings.q.setValue("edit/bookmark_import", "wrap")  # 旧版の設定が残っていても作らない
    w = app.new_window()
    app.open_paths(paths, w)
    assert len(w.doc.pages) == 4
    assert [b.title for b in w.doc.bookmarks] == ["元からある章"]
    assert w.doc.bookmarks[0].target == w.doc.pages[1].uid
    w.doc._saved_marker = w.doc._marker  # 終了時の保存確認を出さない


def test_origin_label(app, tmp_path):
    from pagekobo.model import Composite, Crop, Leaf, Placement, origin_text
    from pagekobo.pdfio import Source

    a, b = (Source(_pdf(tmp_path / n, 3)) for n in ("a.pdf", "b.pdf"))
    p2 = Leaf(a, 1, rotation=90)
    assert origin_text(p2) == ("a.pdf", "元 p.2")
    assert origin_text(Crop(p2, (0, 0, 10, 10))) == ("a.pdf", "元 p.2")

    def nup(*nodes):
        return Composite(400, 300, tuple(Placement(n, 1, 0, 0) for n in nodes))

    assert origin_text(nup(p2, Leaf(a, 2))) == ("a.pdf", "元 p.2, 3")
    assert origin_text(nup(p2, Leaf(b, 0))) == ("a.pdf ほか1件", "複数ファイル")
    assert origin_text(nup()) == ("白紙ページ", "")
    a.close()
    b.close()
