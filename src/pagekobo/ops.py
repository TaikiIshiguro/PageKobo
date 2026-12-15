"""ページ・ブックマーク操作の純粋関数（Qt非依存・単体テスト対象）."""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace

from .geometry import MM, PAPER_SIZES
from .model import (
    Bookmark,
    Composite,
    Crop,
    PageNode,
    Placement,
    display_size,
    iter_bookmarks,
)


def move_pages(pages: list[PageNode], uids: set[int], dest: int) -> list[PageNode]:
    """uids のページを dest（移動前のリストにおける挿入位置）へ移動する."""
    moving = [p for p in pages if p.uid in uids]
    rest = [p for p in pages if p.uid not in uids]
    before = sum(1 for p in pages[:dest] if p.uid in uids)
    pos = max(0, min(len(rest), dest - before))
    return rest[:pos] + moving + rest[pos:]


# ---------------------------------------------------------------- 面付け


@dataclass
class NUpOptions:
    per_sheet: int = 2  # 2 または 4
    rtl: bool = False  # 右から左へ並べる
    paper: str = "auto"  # 'auto' または PAPER_SIZES のキー
    margin_mm: float = 0.0


def nup(nodes: list[PageNode], opt: NUpOptions) -> tuple[list[Composite], dict[int, int]]:
    """ページを面付けした用紙ノードのリストと、uid の付け替え表を返す."""
    if opt.per_sheet not in (2, 4):
        raise ValueError("per_sheet must be 2 or 4")
    cols, rows = (2, 1) if opt.per_sheet == 2 else (2, 2)
    margin = opt.margin_mm * MM
    sheets: list[Composite] = []
    mapping: dict[int, int] = {}
    for start in range(0, len(nodes), opt.per_sheet):
        group = nodes[start : start + opt.per_sheet]
        cw, ch = display_size(group[0])
        if opt.paper == "auto":
            sw, sh = cw * cols + 2 * margin * cols, ch * rows + 2 * margin * rows
        else:
            pw, ph = PAPER_SIZES[opt.paper]
            # 縦横のうち、ページが大きく配置できる向きを選ぶ
            def fit(w: float, h: float) -> float:
                return min((w / cols - 2 * margin) / cw, (h / rows - 2 * margin) / ch)

            sw, sh = (pw, ph) if fit(pw, ph) >= fit(ph, pw) else (ph, pw)
        cell_w, cell_h = sw / cols, sh / rows
        items = []
        for k, node in enumerate(group):
            col, row = k % cols, k // cols
            if opt.rtl:
                col = cols - 1 - col
            dw, dh = display_size(node)
            s = min((cell_w - 2 * margin) / dw, (cell_h - 2 * margin) / dh)
            s = max(s, 1e-6)
            x = col * cell_w + (cell_w - dw * s) / 2
            y = sh - (row + 1) * cell_h + (cell_h - dh * s) / 2
            items.append(Placement(node, s, x, y))
        sheet = Composite(sw, sh, tuple(items), 0, group[0].uid)
        for node in group[1:]:
            mapping[node.uid] = sheet.uid
        sheets.append(sheet)
    return sheets, mapping


# ---------------------------------------------------------------- 分割


SPLIT_MODES = ("lr", "tb", "4")


def split(node: PageNode, mode: str, rtl: bool = False) -> list[PageNode]:
    """表示上の向きで等分割する。先頭の断片は元のuidを引き継ぐ."""
    w, h = display_size(node)
    if mode == "lr":
        rects = [(0, 0, w / 2, h), (w / 2, 0, w, h)]
        if rtl:
            rects.reverse()
    elif mode == "tb":
        rects = [(0, h / 2, w, h), (0, 0, w, h / 2)]
    elif mode == "4":
        top = [(0, h / 2, w / 2, h), (w / 2, h / 2, w, h)]
        bottom = [(0, 0, w / 2, h / 2), (w / 2, 0, w, h / 2)]
        if rtl:
            top.reverse()
            bottom.reverse()
        rects = top + bottom
    else:
        raise ValueError(mode)

    pieces: list[PageNode] = []
    for i, rect in enumerate(rects):
        inner, r = node, rect
        # 回転していない切り出しをさらに切る場合は入れ子にせず矩形を合成する
        if isinstance(node, Crop) and node.rotation == 0:
            ox, oy = node.rect[0], node.rect[1]
            inner = node.inner
            r = (rect[0] + ox, rect[1] + oy, rect[2] + ox, rect[3] + oy)
        kwargs = {"uid": node.uid} if i == 0 else {}
        pieces.append(Crop(inner, tuple(float(v) for v in r), 0, **kwargs))
    return pieces


def blank_like(node: PageNode | None) -> Composite:
    if node is None:
        w, h = PAPER_SIZES["A4"]
    else:
        w, h = display_size(node)
    return Composite(w, h)


# ---------------------------------------------------------------- ブックマーク


def filter_bookmarks(items: list[Bookmark], keep_uids: set[int]) -> list[Bookmark]:
    """keep_uids を参照するブックマーク（とその祖先）だけを残したコピーを返す."""
    out = []
    for bm in items:
        children = filter_bookmarks(bm.children, keep_uids)
        if bm.target in keep_uids or children:
            nb = replace(bm, children=children)
            if nb.target not in keep_uids:
                nb.target = None
            out.append(nb)
    return out


def remap_to_new_uids(items: list[Bookmark], mapping: dict[int, int]) -> list[Bookmark]:
    """ディープコピーしつつ参照先uidを付け替える（ページを複製して取り込む場合用）."""
    items = copy.deepcopy(items)
    for bm, _ in iter_bookmarks(items):
        bm.target = mapping.get(bm.target) if bm.target is not None else None
    return items


def first_target_index(bm: Bookmark, uid_index: dict[int, int]) -> int | None:
    for b, _ in iter_bookmarks([bm]):
        if b.target in uid_index:
            return uid_index[b.target]
    return None
