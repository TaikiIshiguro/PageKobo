"""サムネイル描画（pypdfium2）とキャッシュ.

pdfium はスレッドセーフではないため、描画は専用スレッド1本に集約する。
要求は後入れ先出し（＝最後に画面に描かれたページ＝今見えているページを優先）で処理し、
古い要求は上限を超えたら捨てる。
"""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict

import pypdfium2 as pdfium
from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QTransform

from .model import Composite, Crop, Leaf, PageNode, display_size, render_key, unrotated_size

log = logging.getLogger(__name__)

BUCKETS = (96, 160, 256, 384, 512, 768, 1024)
MAX_PENDING = 400
CACHE_BYTES = 256 * 1024 * 1024


def bucket_for(px: float) -> int:
    for b in BUCKETS:
        if b >= px:
            return b
    return BUCKETS[-1]


class _Cache:
    def __init__(self, limit: int):
        self.limit = limit
        self.bytes = 0
        self.items: OrderedDict[tuple, QImage] = OrderedDict()

    def get(self, key: tuple, bucket: int) -> tuple[QImage | None, bool]:
        """(画像, 要求サイズちょうどか) を返す。無ければ近いサイズで代用する."""
        img = self.items.get((key, bucket))
        if img is not None:
            self.items.move_to_end((key, bucket))
            return img, True
        best = None
        for b in sorted(BUCKETS, key=lambda b: (b < bucket, abs(b - bucket))):
            img = self.items.get((key, b))
            if img is not None:
                best = img
                break
        return best, False

    def put(self, key: tuple, bucket: int, img: QImage) -> None:
        k = (key, bucket)
        if k in self.items:
            self.bytes -= self.items.pop(k).sizeInBytes()
        self.items[k] = img
        self.bytes += img.sizeInBytes()
        while self.bytes > self.limit and len(self.items) > 1:
            _, old = self.items.popitem(last=False)
            self.bytes -= old.sizeInBytes()


class Renderer(QObject):
    """アプリ全体で1つ。全ウインドウのサムネイル描画を受け持つ."""

    rendered = Signal(object)  # render_key

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cache = _Cache(CACHE_BYTES)
        self._lock = threading.Condition()
        self._pending: OrderedDict[tuple, tuple[PageNode, int]] = OrderedDict()
        self._running = True
        self._docs: dict[int, pdfium.PdfDocument] = {}
        self._failed: set[tuple] = set()
        self._thread = threading.Thread(target=self._loop, name="renderer", daemon=True)
        self._thread.start()

    # -------------------------------------------------- UIスレッド側

    def thumbnail(self, node: PageNode, px: float) -> QImage | None:
        """回転なしの描画結果を返す。無ければ描画を予約し、近いサイズのものか None を返す."""
        key = render_key(node, include_rotation=False)
        bucket = bucket_for(px)
        with self._lock:
            img, exact = self._cache.get(key, bucket)
            if not exact and (key, bucket) not in self._failed:
                k = (key, bucket)
                if k in self._pending:
                    self._pending.move_to_end(k)
                else:
                    self._pending[k] = (node, bucket)
                    while len(self._pending) > MAX_PENDING:
                        self._pending.popitem(last=False)
                self._lock.notify()
        return img

    def is_failed(self, node: PageNode) -> bool:
        key = render_key(node, include_rotation=False)
        with self._lock:
            return any(k[0] == key for k in self._failed)

    def render_now(self, node: PageNode, px: float) -> QImage | None:
        """キャッシュにあれば返す（予約はしない）。ドラッグ画像などに使う."""
        key = render_key(node, include_rotation=False)
        with self._lock:
            img, _ = self._cache.get(key, bucket_for(px))
        return img

    def shutdown(self) -> None:
        with self._lock:
            self._running = False
            self._pending.clear()
            self._lock.notify()
        self._thread.join(timeout=3)
        for d in self._docs.values():
            try:
                d.close()
            except Exception:
                pass
        self._docs.clear()

    # -------------------------------------------------- 描画スレッド側

    def _loop(self) -> None:
        while True:
            with self._lock:
                while self._running and not self._pending:
                    self._lock.wait()
                if not self._running:
                    return
                k, (node, bucket) = self._pending.popitem(last=True)
            try:
                img = self._render_top(node, bucket)
            except Exception:
                log.warning("render failed", exc_info=True)
                with self._lock:
                    self._failed.add(k)
                self.rendered.emit(k[0])
                continue
            with self._lock:
                self._cache.put(k[0], bucket, img)
            self.rendered.emit(k[0])

    def _doc(self, source) -> pdfium.PdfDocument:
        d = self._docs.get(source.id)
        if d is None:
            d = pdfium.PdfDocument(source.work_path, password=source.password)
            self._docs[source.id] = d
        return d

    def _render_top(self, node: PageNode, bucket: int) -> QImage:
        from dataclasses import replace

        flat = replace(node, rotation=0)
        w, h = display_size(flat)
        return self._render(flat, bucket / max(w, h))

    def _render(self, node: PageNode, s: float) -> QImage:
        """node を表示向き（回転適用後）で、1pt = s px の縮尺で描画する."""
        if isinstance(node, Leaf):
            w, h = node.source.sizes[node.index]
            page = self._doc(node.source)[node.index]
            try:
                bmp = page.render(scale=s, prefer_bgrx=True, may_draw_forms=True)
                img = QImage(bmp.buffer, bmp.width, bmp.height, bmp.stride, QImage.Format.Format_RGB32).copy()
            finally:
                page.close()
        elif isinstance(node, Crop):
            inner = self._render(node.inner, s)
            iw, ih = display_size(node.inner)
            x0, y0, x1, y1 = node.rect
            sx, sy = inner.width() / iw, inner.height() / ih
            img = inner.copy(
                round(x0 * sx), round((ih - y1) * sy), max(1, round((x1 - x0) * sx)), max(1, round((y1 - y0) * sy))
            )
        else:
            w, h = unrotated_size(node)
            img = QImage(max(1, round(w * s)), max(1, round(h * s)), QImage.Format.Format_RGB32)
            img.fill(QColor("white"))
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            for pl in node.items:
                child = self._render(pl.node, s * pl.scale)
                cw, ch = display_size(pl.node)
                rect = QRectF(pl.x * s, (h - pl.y - ch * pl.scale) * s, cw * pl.scale * s, ch * pl.scale * s)
                p.drawImage(rect, child)
            p.end()
        if node.rotation:
            img = img.transformed(QTransform().rotate(node.rotation), Qt.TransformationMode.SmoothTransformation)
        return img
