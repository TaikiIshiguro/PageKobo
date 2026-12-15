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
