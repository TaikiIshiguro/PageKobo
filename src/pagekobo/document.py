"""ウインドウ1つ分の編集状態（ページ列・ブックマーク・Undo履歴）."""

from __future__ import annotations

import copy
import itertools
import os
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

from . import ops
from .model import (
    Bookmark,
    PageNode,
    cloned,
    find_bookmark,
    iter_bookmarks,
    remap_bookmark_targets,
    rotated,
)

_doc_ids = itertools.count(1)
UNDO_LIMIT = 100


@dataclass
class _Snapshot:
    label: str
    pages: list[PageNode]
    bookmarks: list[Bookmark]


class Document(QObject):
    pagesChanged = Signal()  # ページ列が変わった
    bookmarksChanged = Signal()
    stateChanged = Signal()  # 変更フラグ・Undo可否・ファイル名の変化

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.id = next(_doc_ids)
        self.pages: list[PageNode] = []
        self.bookmarks: list[Bookmark] = []
        self.path: str | None = None
        self.metadata: dict[str, str] = {}
        self._undo: list[_Snapshot] = []
        self._redo: list[_Snapshot] = []
        self._saved_marker: object | None = None
        self._marker: object = object()

    # ------------------------------------------------------------ 状態

    @property
    def title(self) -> str:
        return os.path.basename(self.path) if self.path else "無題"

    @property
    def modified(self) -> bool:
        return self._marker is not self._saved_marker and (bool(self.pages) or bool(self._undo))

    def is_empty(self) -> bool:
        return not self.pages and not self.path

    def mark_saved(self, path: str) -> None:
        self.path = path
        self._saved_marker = self._marker
        self.stateChanged.emit()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo_label(self) -> str:
        return self._undo[-1].label if self._undo else ""

    def redo_label(self) -> str:
        return self._redo[-1].label if self._redo else ""

    def uid_index(self) -> dict[int, int]:
        out: dict[int, int] = {}
        for i, p in enumerate(self.pages):
            out.setdefault(p.uid, i)
        return out

    def nodes_by_uid(self, uids) -> list[PageNode]:
        want = set(uids)
        return [p for p in self.pages if p.uid in want]

    # ------------------------------------------------------------ Undo

    def _snapshot(self, label: str) -> _Snapshot:
        s = _Snapshot(label, list(self.pages), copy.deepcopy(self.bookmarks))
        s.marker = self._marker  # type: ignore[attr-defined]
        return s

    def _begin(self, label: str) -> None:
        self._undo.append(self._snapshot(label))
        if len(self._undo) > UNDO_LIMIT:
            del self._undo[0]
        self._redo.clear()
        self._marker = object()

    def _end(self, pages: bool = True, bookmarks: bool = False) -> None:
        if pages:
            self.pagesChanged.emit()
        if bookmarks or pages:
            self.bookmarksChanged.emit()
        self.stateChanged.emit()

    def _restore(self, src: list[_Snapshot], dst: list[_Snapshot]) -> None:
        if not src:
            return
        snap = src.pop()
        cur = self._snapshot(snap.label)
        dst.append(cur)
        self.pages = snap.pages
        self.bookmarks = snap.bookmarks
        self._marker = snap.marker  # type: ignore[attr-defined]
        self._end(True, True)

    def undo(self) -> None:
        self._restore(self._undo, self._redo)

    def redo(self) -> None:
        self._restore(self._redo, self._undo)

    # ------------------------------------------------------------ 読み込み

    def load(self, pages: list[PageNode], bookmarks: list[Bookmark], path: str | None, metadata) -> None:
        """空のドキュメントにファイル内容を設定する（Undo対象外）."""
        self.pages = list(pages)
        self.bookmarks = bookmarks
        self.path = path
        self.metadata = dict(metadata or {})
        self._undo.clear()
        self._redo.clear()
        self._marker = object()
        self._saved_marker = self._marker if path else None
        self._end(True, True)

    # ------------------------------------------------------------ ページ操作

    def insert_pages(
        self,
        index: int,
        nodes: list[PageNode],
        bookmarks: list[Bookmark] | None = None,
        label: str = "ページの挿入",
    ) -> None:
        if not nodes:
            return
        self._begin(label)
        index = max(0, min(index, len(self.pages)))
        self.pages[index:index] = nodes
        if bookmarks:
            # 挿入位置より後ろを指す最初のトップレベルの直前に入れて、順序を保つ
            idx = self.uid_index()
            pos = len(self.bookmarks)
            for i, bm in enumerate(self.bookmarks):
                first = ops.first_target_index(bm, idx)
                if first is not None and first >= index + len(nodes):
                    pos = i
                    break
            self.bookmarks[pos:pos] = bookmarks
        self._end(True, bool(bookmarks))

    def delete_pages(self, uids) -> None:
        uids = set(uids)
        if not uids:
            return
        self._begin("ページの削除")
        self.pages = [p for p in self.pages if p.uid not in uids]
        self._end()

    def move_pages(self, uids, dest: int) -> None:
        uids = set(uids)
        new = ops.move_pages(self.pages, uids, dest)
        if [p.uid for p in new] == [p.uid for p in self.pages]:
            return
        self._begin("ページの移動")
        self.pages = new
        self._end()

    def rotate_pages(self, uids, delta: int) -> None:
        uids = set(uids)
        if not uids:
            return
        self._begin("ページの回転")
        self.pages = [rotated(p, delta) if p.uid in uids else p for p in self.pages]
        self._end()

    def duplicate_pages(self, uids) -> list[int]:
        """選択ページの直後に複製する。新しいuidを返す."""
        uids = set(uids)
        if not uids:
            return []
        self._begin("ページの複製")
        out: list[PageNode] = []
        new_uids = []
        selected = [p for p in self.pages if p.uid in uids]
        last = max(i for i, p in enumerate(self.pages) if p.uid in uids)
        for i, p in enumerate(self.pages):
            out.append(p)
            if i == last:
                for s in selected:
                    c = cloned(s)
                    out.append(c)
                    new_uids.append(c.uid)
        self.pages = out
        self._end()
        return new_uids

    def nup_pages(self, uids, opt: ops.NUpOptions) -> list[int]:
        uids = set(uids)
        targets = [p for p in self.pages if p.uid in uids] if uids else list(self.pages)
        if not targets:
            return []
        sheets, mapping = ops.nup(targets, opt)
        self._begin("面付け")
        first = next(i for i, p in enumerate(self.pages) if p.uid == targets[0].uid)
        tset = {p.uid for p in targets}
        rest = [p for p in self.pages if p.uid not in tset]
        before = sum(1 for p in self.pages[:first] if p.uid not in tset)
        self.pages = rest[:before] + list(sheets) + rest[before:]
        remap_bookmark_targets(self.bookmarks, mapping)
        self._end(True, True)
        return [s.uid for s in sheets]

    def split_pages(self, uids, mode: str, rtl: bool) -> list[int]:
        uids = set(uids)
        if not uids:
            return []
        self._begin("ページの分割")
        out: list[PageNode] = []
        new_uids = []
        for p in self.pages:
            if p.uid in uids:
                pieces = ops.split(p, mode, rtl)
                out.extend(pieces)
                new_uids.extend(x.uid for x in pieces)
            else:
                out.append(p)
        self.pages = out
        self._end()
        return new_uids

    # ------------------------------------------------------------ ブックマーク

    def add_bookmark(self, title: str, target: int | None, parent_id: int | None, position: int) -> int:
        """parent_id の子リスト（None ならトップレベル）の position に追加する."""
        self._begin("ブックマークの追加")
        bm = Bookmark(title, target)
        siblings = self._children_of(parent_id)
        siblings.insert(max(0, min(position, len(siblings))), bm)
        self._end(False, True)
        return bm.id

    def _children_of(self, parent_id: int | None) -> list[Bookmark]:
        if parent_id is None:
            return self.bookmarks
        found = find_bookmark(self.bookmarks, parent_id)
        if not found:
            raise KeyError(parent_id)
        found[0].expanded = True
        return found[0].children

    def rename_bookmark(self, bm_id: int, title: str) -> None:
        found = find_bookmark(self.bookmarks, bm_id)
        if not found or found[0].title == title:
            return
        self._begin("ブックマーク名の変更")
        find_bookmark(self.bookmarks, bm_id)[0].title = title
        self._end(False, True)

    def set_bookmark_target(self, bm_id: int, target: int | None) -> None:
        self._begin("ブックマークのリンク先変更")
        find_bookmark(self.bookmarks, bm_id)[0].target = target
        self._end(False, True)

    def delete_bookmarks(self, bm_ids) -> None:
        bm_ids = [i for i in bm_ids if find_bookmark(self.bookmarks, i)]
        if not bm_ids:
            return
        self._begin("ブックマークの削除")
        for i in bm_ids:
            found = find_bookmark(self.bookmarks, i)
            if found:
                _, siblings, idx, _ = found
                del siblings[idx]
        self._end(False, True)

    def move_bookmark(self, bm_id: int, parent_id: int | None, position: int) -> None:
        """ブックマークを parent_id の子の position（移動前の並びでの位置）へ移動する."""
        found = find_bookmark(self.bookmarks, bm_id)
        if not found:
            return
        bm, siblings, idx, parent = found
        # 自分自身や子孫の下には移動できない
        if parent_id is not None and any(b.id == parent_id for b, _ in iter_bookmarks([bm])):
            return
        cur_parent = parent.id if parent else None
        if cur_parent == parent_id and position in (idx, idx + 1):
            return
        self._begin("ブックマークの移動")
        bm, siblings, idx, _ = find_bookmark(self.bookmarks, bm_id)
        dest = self._children_of(parent_id)
        if dest is siblings and position > idx:
            position -= 1
        del siblings[idx]
        dest.insert(max(0, min(position, len(dest))), bm)
        self._end(False, True)

    def set_bookmark_expanded(self, bm_id: int, expanded: bool) -> None:
        """展開状態は保存内容に含めるが、Undo履歴には積まない."""
        found = find_bookmark(self.bookmarks, bm_id)
        if found:
            found[0].expanded = expanded

    def bookmark_up(self, bm_id: int) -> None:
        bm, siblings, idx, parent = find_bookmark(self.bookmarks, bm_id)
        if idx > 0:
            self.move_bookmark(bm_id, parent.id if parent else None, idx - 1)

    def bookmark_down(self, bm_id: int) -> None:
        bm, siblings, idx, parent = find_bookmark(self.bookmarks, bm_id)
        if idx < len(siblings) - 1:
            self.move_bookmark(bm_id, parent.id if parent else None, idx + 2)

    def bookmark_indent(self, bm_id: int) -> None:
        """直前の兄弟の最後の子にする."""
        bm, siblings, idx, parent = find_bookmark(self.bookmarks, bm_id)
        if idx > 0:
            prev = siblings[idx - 1]
            self.move_bookmark(bm_id, prev.id, len(prev.children))

    def bookmark_outdent(self, bm_id: int) -> None:
        """親の直後の兄弟にする."""
        bm, siblings, idx, parent = find_bookmark(self.bookmarks, bm_id)
        if parent is None:
            return
        _, psiblings, pidx, grand = find_bookmark(self.bookmarks, parent.id)
        self.move_bookmark(bm_id, grand.id if grand else None, pidx + 1)
