from types import SimpleNamespace

from pagekobo import ops
from pagekobo.model import Bookmark, Leaf

SRC = SimpleNamespace(id=1, sizes=[(100.0, 200.0)] * 10)


def leaves(n):
    return [Leaf(SRC, i) for i in range(n)]


def idx(pages):
    return [p.index for p in pages]


def test_move_forward_and_backward():
    p = leaves(6)
    assert idx(ops.move_pages(p, {p[0].uid, p[1].uid}, 4)) == [2, 3, 0, 1, 4, 5]
    assert idx(ops.move_pages(p, {p[4].uid}, 1)) == [0, 4, 1, 2, 3, 5]
    assert idx(ops.move_pages(p, {p[1].uid, p[4].uid}, 6)) == [0, 2, 3, 5, 1, 4]
    assert idx(ops.move_pages(p, {p[2].uid}, 2)) == [0, 1, 2, 3, 4, 5]


def test_filter_bookmarks_keeps_ancestors():
    p = leaves(3)
    bms = [
        Bookmark("A", p[0].uid, [Bookmark("A1", p[1].uid), Bookmark("A2", p[2].uid)]),
        Bookmark("B", p[2].uid),
    ]
    out = ops.filter_bookmarks(bms, {p[1].uid})
    assert len(out) == 1 and out[0].title == "A" and out[0].target is None
    assert [c.title for c in out[0].children] == ["A1"]
    assert bms[0].target == p[0].uid  # 元は変更しない
