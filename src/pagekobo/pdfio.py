"""pypdf によるPDFの読み込み・書き出し."""

from __future__ import annotations

import copy
import itertools
import logging
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Callable, Iterable

from pypdf import PageObject, PdfReader, PdfWriter
from pypdf.generic import NameObject

from . import APP_ID
from .geometry import IDENTITY, Matrix, chain, rot_cw, scale, translate
from .model import (
    Bookmark,
    Composite,
    Crop,
    Leaf,
    PageNode,
    display_size,
    iter_bookmarks,
    unrotated_size,
)

log = logging.getLogger(__name__)

Progress = Callable[[int, int], None]
CancelCheck = Callable[[], bool]

_source_ids = itertools.count(1)


class PasswordRequired(Exception):
    """パスワードが必要（または誤り）."""


class Cancelled(Exception):
    pass


def work_dir() -> Path:
    d = Path(tempfile.gettempdir()) / APP_ID / str(os.getpid())
    d.mkdir(parents=True, exist_ok=True)
    return d


def cleanup_work_dirs(current_only: bool = False) -> None:
    """作業用一時ファイルを削除する。他プロセスが使用中のファイルは削除できず残る."""
    root = Path(tempfile.gettempdir()) / APP_ID
    if not root.exists():
        return
    targets = [root / str(os.getpid())] if current_only else list(root.iterdir())
    for d in targets:
        shutil.rmtree(d, ignore_errors=True)


class Source:
    """開いたPDFファイル1つ。元ファイルは作業用コピーから読むため、上書き保存できる."""

    def __init__(self, path: str, password: str | None = None, progress: Progress | None = None):
        self.id = next(_source_ids)
        self.path = os.path.abspath(path)
        self.name = Path(path).stem
        self.filename = Path(path).name
        self.password = password
        self.work_path = str(work_dir() / f"{uuid.uuid4().hex}.pdf")
        shutil.copyfile(self.path, self.work_path)
        self._fh = open(self.work_path, "rb")
        try:
            self.reader = PdfReader(self._fh, strict=False)
            if self.reader.is_encrypted:
                if not self.reader.decrypt(password or ""):
                    raise PasswordRequired(self.path)
            n = len(self.reader.pages)
            # 表示上の寸法（CropBox＋/Rotate 適用後）と、描画用の基準変換
            self.boxes: list[tuple[float, float, float, float, int]] = []
            self.sizes: list[tuple[float, float]] = []
            for i in range(n):
                self.boxes.append(self._read_box(i))
                x0, y0, x1, y1, rot = self.boxes[-1]
                w, h = x1 - x0, y1 - y0
                self.sizes.append((h, w) if rot % 180 else (w, h))
                if progress and i % 50 == 0:
                    progress(i, n)
            self.outline = self._read_outline()
            self.metadata = self._read_metadata()
        except Exception:
            self.close()
            raise

    def _read_box(self, i: int) -> tuple[float, float, float, float, int]:
        try:
            page = self.reader.pages[i]
            cb = page.cropbox
            x0, y0, x1, y1 = (float(v) for v in (cb.left, cb.bottom, cb.right, cb.top))
            if x1 < x0:
                x0, x1 = x1, x0
            if y1 < y0:
                y0, y1 = y1, y0
            rot = int(page.get("/Rotate", 0) or 0) % 360
            rot = rot - rot % 90
            if x1 - x0 < 1 or y1 - y0 < 1:
                raise ValueError("empty box")
            return x0, y0, x1, y1, rot
        except Exception:  # 壊れたページでも編集は続けられるようにする
            log.warning("page %d: invalid box", i, exc_info=True)
            return 0.0, 0.0, 595.28, 841.89, 0

    def _read_outline(self) -> list[Bookmark]:
        """ブックマークを読む。target は一時的に「ページ番号」を入れておく."""
        try:
            outline = self.reader.outline
        except Exception:
            log.warning("outline unreadable", exc_info=True)
            return []

        def conv(items) -> list[Bookmark]:
            out: list[Bookmark] = []
            for it in items:
                if isinstance(it, list):
                    children = conv(it)
                    if out:
                        out[-1].children.extend(children)
                    else:
                        out.extend(children)
                    continue
                try:
                    title = str(it.title or "")
                except Exception:
                    title = ""
                try:
                    page = self.reader.get_destination_page_number(it)
                    if page is not None and page < 0:
                        page = None
                except Exception:
                    page = None
                expanded = True
                try:
                    count = it.get("/Count")
                    if count is not None and int(count) < 0:
                        expanded = False
                except Exception:
                    pass
                out.append(Bookmark(title, page, expanded=expanded))
            return out

        try:
            return conv(outline)
        except Exception:
            log.warning("outline conversion failed", exc_info=True)
            return []

    def _read_metadata(self) -> dict[str, str]:
        try:
            meta = self.reader.metadata or {}
            return {str(k): str(v) for k, v in meta.items() if isinstance(v, str)}
        except Exception:
            return {}

    @property
    def page_count(self) -> int:
        return len(self.sizes)

    def base_matrix(self, index: int) -> Matrix:
        """元ページのユーザ空間 → 表示座標（左下原点・/Rotate 適用後）."""
        x0, y0, x1, y1, rot = self.boxes[index]
        return chain(translate(-x0, -y0), rot_cw(rot, x1 - x0, y1 - y0))

    def make_pages(self) -> tuple[list[Leaf], list[Bookmark]]:
        """このファイルの全ページのノードと、uid参照に変換したブックマークを作る."""
        leaves = [Leaf(self, i) for i in range(self.page_count)]
        bookmarks = copy.deepcopy(self.outline)
        for bm, _ in iter_bookmarks(bookmarks):
            idx = bm.target
            bm.target = leaves[idx].uid if idx is not None and 0 <= idx < len(leaves) else None
        return leaves, bookmarks

    def close(self) -> None:
        try:
            self._fh.close()
        except Exception:
            pass


# ---------------------------------------------------------------- 書き出し


def node_matrix(node: PageNode) -> Matrix:
    """ノード内部座標 → ノード表示座標（回転適用）."""
    w, h = unrotated_size(node)
    return rot_cw(node.rotation, w, h)


class _Builder:
    def __init__(self, writer: PdfWriter):
        self.writer = writer
        self.used_intermediate = False

    def add(self, node: PageNode) -> None:
        if isinstance(node, Leaf):
            page = self.writer.add_page(node.source.reader.pages[node.index])
            if node.rotation:
                page.rotate(node.rotation)
            return
        w, h = display_size(node)
        page = self.writer.add_blank_page(w, h)
        self._draw_contents(node, page, node_matrix(node))

    def _draw_contents(self, node: PageNode, target, m: Matrix) -> None:
        """node の内部座標を m で target に描く（切り抜きはしない）."""
        if isinstance(node, Crop):
            x0, y0 = node.rect[0], node.rect[1]
            self._draw(node.inner, target, chain(translate(-x0, -y0), m))
        elif isinstance(node, Composite):
            for p in node.items:
                self._draw(p.node, target, chain(scale(p.scale), translate(p.x, p.y), m))

    def _draw(self, node: PageNode, target, m: Matrix) -> None:
        """node の表示座標を m で target に描く."""
        if isinstance(node, Leaf):
            src = node.source.reader.pages[node.index]
            full = chain(node.source.base_matrix(node.index), node_matrix(node), m)
            target.merge_transformed_page(src, full)  # 元ページのCropBoxで切り抜かれる
        elif isinstance(node, Composite):
            self._draw_contents(node, target, chain(node_matrix(node), m))
        else:
            # 切り出し範囲で切り抜くため、中間ページに描いてから合成する
            w, h = unrotated_size(node)
            tmp = PageObject.create_blank_page(self.writer, w, h)
            self.writer._add_object(tmp)
            self._draw_contents(node, tmp, IDENTITY)
            target.merge_transformed_page(tmp, chain(node_matrix(node), m))
            self.used_intermediate = True


def write_pdf(
    path: str,
    pages: list[PageNode],
    bookmarks: Iterable[Bookmark] = (),
    metadata: dict[str, str] | None = None,
    progress: Progress | None = None,
    cancelled: CancelCheck | None = None,
) -> None:
    """ページノード列からPDFを組み立て、一時ファイル経由で安全に path へ保存する."""
    bookmarks = list(bookmarks)
    writer = PdfWriter()
    builder = _Builder(writer)
    uid_index: dict[int, int] = {}
    total = len(pages)
    for i, node in enumerate(pages):
        if cancelled and cancelled():
            raise Cancelled()
        builder.add(node)
        uid_index.setdefault(node.uid, i)
        if progress:
            progress(i + 1, total + 1)
    if builder.used_intermediate:
        writer.compress_identical_objects(remove_duplicates=False, remove_unreferenced=True)

    def add_outline(items: Iterable[Bookmark], parent=None) -> None:
        for bm in items:
            ref = writer.add_outline_item(
                title=bm.title,
                page_number=uid_index.get(bm.target) if bm.target is not None else None,
                parent=parent,
                is_open=bm.expanded,
            )
            add_outline(bm.children, ref)

    add_outline(bookmarks)
    if bookmarks:
        writer._root_object[NameObject("/PageMode")] = NameObject("/UseOutlines")
    if metadata:
        try:
            writer.add_metadata({k: v for k, v in metadata.items() if k.startswith("/")})
        except Exception:
            log.warning("metadata copy failed", exc_info=True)

    if cancelled and cancelled():
        raise Cancelled()
    target = Path(path)
    tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(tmp, "wb") as fh:
            writer.write(fh)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    if progress:
        progress(total + 1, total + 1)
