"""アプリケーション全体（ウインドウ管理・ファイル読込・設定・単一インスタンス）."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from . import APP_ID
from .model import Bookmark, PageNode, cloned
from .pdfio import Cancelled, PasswordRequired, Source, cleanup_work_dirs
from .render import Renderer
from .ui.dialogs import Busy, ask_password, run_task

log = logging.getLogger(__name__)


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / APP_ID
    d.mkdir(parents=True, exist_ok=True)
    return d


def log_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    d = Path(base) / APP_ID / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / name


class Settings:
    def __init__(self):
        self.q = QSettings(str(app_data_dir() / "settings.ini"), QSettings.Format.IniFormat)

    def _get(self, key, default, typ):
        v = self.q.value(key, default)
        try:
            if typ is bool:
                return v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes")
            return typ(v)
        except (TypeError, ValueError):
            return default

    @property
    def thumb_size(self) -> int:
        return self._get("view/thumb_size", 160, int)

    @thumb_size.setter
    def thumb_size(self, v: int) -> None:
        self.q.setValue("view/thumb_size", int(v))

    @property
    def columns(self) -> int:
        return self._get("view/columns", 0, int)

    @columns.setter
    def columns(self, v: int) -> None:
        self.q.setValue("view/columns", int(v))

    @property
    def show_bookmarks(self) -> bool:
        return self._get("view/show_bookmarks", True, bool)

    @show_bookmarks.setter
    def show_bookmarks(self, v: bool) -> None:
        self.q.setValue("view/show_bookmarks", bool(v))

    @property
    def bookmark_import(self) -> str:
        v = self._get("edit/bookmark_import", "wrap", str)
        return v if v in ("wrap", "flat", "none") else "wrap"

    @bookmark_import.setter
    def bookmark_import(self, v: str) -> None:
        self.q.setValue("edit/bookmark_import", v)

    @property
    def confirm_overwrite(self) -> bool:
        return self._get("edit/confirm_overwrite", False, bool)

    @confirm_overwrite.setter
    def confirm_overwrite(self, v: bool) -> None:
        self.q.setValue("edit/confirm_overwrite", bool(v))

    @property
    def last_dir(self) -> str:
        d = self._get("file/last_dir", "", str)
        return d if d and os.path.isdir(d) else str(Path.home() / "Documents")

    @last_dir.setter
    def last_dir(self, v: str) -> None:
        self.q.setValue("file/last_dir", v)

    @property
    def recent(self) -> list[str]:
        v = self.q.value("file/recent", [])
        if isinstance(v, str):
            v = [v]
        return [p for p in (v or []) if isinstance(p, str)]

    def add_recent(self, path: str) -> None:
        items = [p for p in self.recent if os.path.normcase(p) != os.path.normcase(path)]
        self.q.setValue("file/recent", [path] + items[:9])
        self.last_dir = os.path.dirname(path)

    def clear_recent(self) -> None:
        self.q.setValue("file/recent", [])


class App(QObject):
    def __init__(self, qapp: QApplication):
        super().__init__()
        self.qapp = qapp
        self.settings = Settings()
        self.renderer = Renderer(self)
        self.windows: list = []
        self.clipboard: list[PageNode] = []
        self.sources: list[Source] = []
        self.server: QLocalServer | None = None
        qapp.aboutToQuit.connect(self.shutdown)

    # -------------------------------------------------- ウインドウ

    def new_window(self):
        from .ui.mainwindow import MainWindow

        w = MainWindow(self)
        self.windows.append(w)
        # 少しずらして重ならないようにする
        if len(self.windows) > 1:
            prev = self.windows[-2]
            w.move(prev.pos().x() + 32, prev.pos().y() + 32)
        w.show()
        return w

    def window_closed(self, w) -> None:
        if w in self.windows:
            self.windows.remove(w)
        for win in self.windows:
            win.refresh_window_menu()

    def find_doc(self, doc_id: int):
        for w in self.windows:
            if w.doc.id == doc_id:
                return w.doc
        return None

    def active_window(self):
        aw = QApplication.activeWindow()
        for w in self.windows:
            if w is aw:
                return w
        return self.windows[-1] if self.windows else None

    # -------------------------------------------------- ファイル読込

    def load_sources(self, parent: QWidget, paths: list[str]) -> list[Source]:
        """PDFを読み込む。パスワードが必要なら尋ねる。失敗したものはまとめて通知する."""
        results: list[Source | None] = [None] * len(paths)
        errors: list[str] = []

        def task(progress, cancelled, todo=None, passwords=None):
            out = {}
            todo = todo if todo is not None else list(range(len(paths)))
            for k, i in enumerate(todo):
                if cancelled():
                    raise Cancelled()
                try:
                    pw = (passwords or {}).get(i)
                    out[i] = Source(paths[i], pw, lambda a, n: progress(k * 1000 + a * 1000 // max(n, 1), len(todo) * 1000))
                except Exception as e:  # noqa: BLE001
                    out[i] = e
            return out

        label = "PDFを読み込んでいます…"
        try:
            out = run_task(parent, label, task)
        except Cancelled:
            return []
        except Busy:
            return []
        for i, r in out.items():
            if isinstance(r, Source):
                results[i] = r
            elif isinstance(r, PasswordRequired):
                retry = False
                while True:
                    pw = ask_password(parent, os.path.basename(paths[i]), retry)
                    if pw is None:
                        break
                    try:
                        res = run_task(parent, label, lambda p, c, i=i, pw=pw: task(p, c, [i], {i: pw}))[i]
                    except (Cancelled, Busy):
                        break
                    if isinstance(res, Source):
                        results[i] = res
                        break
                    if not isinstance(res, PasswordRequired):
                        errors.append(f"{os.path.basename(paths[i])}：{res}")
                        break
                    retry = True
            else:
                log.warning("load failed: %s", paths[i], exc_info=r)
                errors.append(f"{os.path.basename(paths[i])}：{r}")
        if errors:
            QMessageBox.warning(parent, "読み込みエラー", "次のファイルを開けませんでした。\n\n" + "\n".join(errors))
        loaded = [s for s in results if s is not None]
        self.sources.extend(loaded)
        for s in loaded:
            self.settings.add_recent(s.path)
        return loaded

    def import_pages(self, sources: list[Source], mode: str | None = None) -> tuple[list[PageNode], list[Bookmark]]:
        """読み込んだファイル群をページ列とブックマークに変換する（mode: wrap/flat/none）."""
        mode = mode or self.settings.bookmark_import
        pages: list[PageNode] = []
        bookmarks: list[Bookmark] = []
        for s in sources:
            leaves, bms = s.make_pages()
            pages.extend(leaves)
            if not leaves:
                continue
            if mode == "wrap":
                bookmarks.append(Bookmark(s.name, leaves[0].uid, bms, expanded=False))
            elif mode == "flat":
                bookmarks.extend(bms)
        return pages, bookmarks

    def open_paths(self, paths: list[str], window=None) -> None:
        """ファイルを開く。window が空ならそこに、そうでなければ新しいウインドウに開く."""
        paths = [p for p in paths if p]
        if not paths:
            return
        if window is None:
            window = next((w for w in self.windows if w.doc.is_empty()), None)
        parent = window or self.active_window()
        sources = self.load_sources(parent, paths)
        if not sources:
            return
        if window is None or not window.doc.is_empty():
            window = self.new_window()
        if len(sources) == 1:
            s = sources[0]
            pages, bms = s.make_pages()
            window.doc.load(pages, bms, s.path, s.metadata)
        else:
            pages, bms = self.import_pages(sources)
            window.doc.load(pages, bms, None, sources[0].metadata)
        window.activate()

    def copy_to_clipboard(self, nodes: list[PageNode]) -> None:
        self.clipboard = list(nodes)
        for w in self.windows:
            w.update_actions()

    def clipboard_clones(self) -> list[PageNode]:
        return [cloned(n) for n in self.clipboard]

    # -------------------------------------------------- 単一インスタンス

    @staticmethod
    def server_name() -> str:
        user = os.environ.get("USERNAME", "user")
        return f"{APP_ID}-{user}"

    @classmethod
    def send_to_running(cls, paths: list[str]) -> bool:
        sock = QLocalSocket()
        sock.connectToServer(cls.server_name())
        if not sock.waitForConnected(500):
            return False
        sock.write(json.dumps(paths).encode("utf-8"))
        sock.flush()
        sock.waitForBytesWritten(2000)
        sock.disconnectFromServer()
        return True

    def start_server(self) -> None:
        QLocalServer.removeServer(self.server_name())
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not self.server.listen(self.server_name()):
            log.warning("local server listen failed: %s", self.server.errorString())
            return
        self.server.newConnection.connect(self._on_connection)

    def _on_connection(self) -> None:
        sock = self.server.nextPendingConnection()
        if sock is None:
            return
        buf = bytearray()

        def read():
            buf.extend(bytes(sock.readAll()))

        def done():
            read()
            try:
                paths = json.loads(buf.decode("utf-8")) if buf else []
            except ValueError:
                paths = []
            sock.deleteLater()
            QTimer.singleShot(0, lambda: self._open_from_other_instance(paths))

        sock.readyRead.connect(read)
        sock.disconnected.connect(done)

    def _open_from_other_instance(self, paths: list[str]) -> None:
        if paths:
            self.open_paths(paths)
        else:
            self.new_window().activate()

    # -------------------------------------------------- 終了

    def shutdown(self) -> None:
        self.renderer.shutdown()
        for s in self.sources:
            s.close()
        cleanup_work_dirs(current_only=True)


def install_excepthook() -> None:
    def hook(etype, value, tb):
        log.error("unhandled exception", exc_info=(etype, value, tb))
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(
                None,
                "エラー",
                f"予期しないエラーが発生しました。\n\n{etype.__name__}: {value}\n\n"
                f"詳細はログを参照してください：\n{log_dir()}",
            )

    sys.excepthook = hook


def setup_logging() -> None:
    logging.basicConfig(
        filename=str(log_dir() / "pagekobo.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )


def set_app_user_model_id() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def run(argv: list[str]) -> int:
    setup_logging()
    set_app_user_model_id()
    qapp = QApplication(argv)
    qapp.setApplicationName(APP_ID)
    qapp.setOrganizationName(APP_ID)
    qapp.setQuitOnLastWindowClosed(True)
    paths = [os.path.abspath(a) for a in argv[1:] if a.lower().endswith(".pdf")]
    if App.send_to_running(paths):
        return 0

    from PySide6.QtCore import QLibraryInfo, QTranslator

    from .ui import icons, style

    # 標準の右クリックメニュー等を日本語にする
    translator = QTranslator(qapp)
    if translator.load("qtbase_ja", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        qapp.installTranslator(translator)
    style.apply(qapp)
    qapp.setWindowIcon(icons.app_icon())
    install_excepthook()
    cleanup_work_dirs()  # 前回異常終了したときの残骸を掃除
    app = App(qapp)
    app.start_server()
    w = app.new_window()
    if paths:
        QTimer.singleShot(0, lambda: app.open_paths(paths, w))
    return qapp.exec()
