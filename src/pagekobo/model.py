"""編集対象のデータモデル.

PDFそのものは書き換えず、「どのPDFの何ページ目を、どう加工して並べるか」という
ページノードのリストを編集する。ノードは不変（frozen）なので、Undo用のスナップショットは
リストの浅いコピーで済む。
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Iterator, Union

from .geometry import rotated_size

if TYPE_CHECKING:
    from .pdfio import Source

_uid_counter = itertools.count(1)
_bm_counter = itertools.count(1)


def new_uid() -> int:
    return next(_uid_counter)


@dataclass(frozen=True, eq=False)
class Leaf:
    """元PDFの1ページ."""

    source: "Source"
    index: int
    rotation: int = 0
    uid: int = field(default_factory=new_uid)


@dataclass(frozen=True, eq=False)
class Crop:
    """inner の表示座標系における矩形 rect=(x0, y0, x1, y1) を切り出したページ（分割用）."""

    inner: "PageNode"
    rect: tuple[float, float, float, float]
    rotation: int = 0
    uid: int = field(default_factory=new_uid)


@dataclass(frozen=True)
class Placement:
    node: "PageNode"
    scale: float
    x: float
    y: float


@dataclass(frozen=True, eq=False)
class Composite:
    """用紙上に複数ページを配置したページ（面付け用）。items が空なら白紙ページ."""

    width: float
    height: float
    items: tuple[Placement, ...] = ()
    rotation: int = 0
    uid: int = field(default_factory=new_uid)


PageNode = Union[Leaf, Crop, Composite]


def unrotated_size(node: PageNode) -> tuple[float, float]:
    if isinstance(node, Leaf):
        return node.source.sizes[node.index]
    if isinstance(node, Crop):
        x0, y0, x1, y1 = node.rect
        return (x1 - x0, y1 - y0)
    return (node.width, node.height)


def display_size(node: PageNode) -> tuple[float, float]:
    w, h = unrotated_size(node)
    return rotated_size(w, h, node.rotation)


def rotated(node: PageNode, delta: int) -> PageNode:
    return replace(node, rotation=(node.rotation + delta) % 360)


def cloned(node: PageNode) -> PageNode:
    """同じ内容で新しいIDを持つノード（複製・ウインドウ間コピー用）."""
    return replace(node, uid=new_uid())


def render_key(node: PageNode, include_rotation: bool = True) -> tuple:
    """描画結果のキャッシュキー（uidに依存しない）."""
    rot = node.rotation if include_rotation else 0
    if isinstance(node, Leaf):
        return ("L", node.source.id, node.index, rot)
    if isinstance(node, Crop):
        return ("C", render_key(node.inner), node.rect, rot)
    return (
        "N",
        node.width,
        node.height,
        tuple((render_key(p.node), p.scale, p.x, p.y) for p in node.items),
        rot,
    )


def sources_of(node: PageNode) -> Iterator["Source"]:
    if isinstance(node, Leaf):
        yield node.source
    elif isinstance(node, Crop):
        yield from sources_of(node.inner)
    else:
        for p in node.items:
            yield from sources_of(p.node)


def origins(node: PageNode) -> list[tuple["Source", int]]:
    """元になった (PDF, 0始まりのページ番号) を重複なしで返す。白紙ページなら空."""
    if isinstance(node, Leaf):
        return [(node.source, node.index)]
    if isinstance(node, Crop):
        return origins(node.inner)
    return list(dict.fromkeys(o for p in node.items for o in origins(p.node)))


def origin_text(node: PageNode) -> tuple[str, str]:
    """サムネイルに出す (元ファイル名, 元のページ番号)."""
    found = origins(node)
    if not found:
        return "白紙ページ", ""
    files = list(dict.fromkeys(s.filename for s, _ in found))
    if len(files) > 1:
        return f"{files[0]} ほか{len(files) - 1}件", "複数ファイル"
    return files[0], "元 p." + ", ".join(str(i + 1) for _, i in found)


# ---------------------------------------------------------------- bookmarks


@dataclass
class Bookmark:
    title: str
    target: int | None = None  # 参照先ページノードの uid
    children: list["Bookmark"] = field(default_factory=list)
    expanded: bool = True
    id: int = field(default_factory=lambda: next(_bm_counter))


def iter_bookmarks(items: list[Bookmark], depth: int = 0) -> Iterator[tuple[Bookmark, int]]:
    for bm in items:
        yield bm, depth
        yield from iter_bookmarks(bm.children, depth + 1)


def find_bookmark(
    items: list[Bookmark], bm_id: int, parent: Bookmark | None = None
) -> tuple[Bookmark, list[Bookmark], int, Bookmark | None] | None:
    """(ブックマーク, 所属リスト, 位置, 親) を返す."""
    for i, bm in enumerate(items):
        if bm.id == bm_id:
            return bm, items, i, parent
        found = find_bookmark(bm.children, bm_id, bm)
        if found:
            return found
    return None


def remap_bookmark_targets(items: list[Bookmark], mapping: dict[int, int]) -> None:
    for bm, _ in iter_bookmarks(items):
        if bm.target in mapping:
            bm.target = mapping[bm.target]
