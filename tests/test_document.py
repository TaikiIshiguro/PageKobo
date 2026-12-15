from types import SimpleNamespace

from pagekobo.document import Document
from pagekobo.model import Bookmark, Leaf

SRC = SimpleNamespace(id=1, sizes=[(100.0, 200.0)] * 10)


def make_doc(n=5):
    doc = Document()
    pages = [Leaf(SRC, i) for i in range(n)]
    doc.load(pages, [], "x.pdf", {})
    return doc, pages


def test_undo_redo_and_modified():
    doc, p = make_doc()
    assert not doc.modified
    doc.delete_pages([p[0].uid])
    doc.rotate_pages([p[1].uid], 90)
    assert doc.modified and len(doc.pages) == 4 and doc.pages[0].rotation == 90
    doc.undo()
    assert doc.pages[0].rotation == 0
    doc.undo()
    assert len(doc.pages) == 5 and not doc.modified
    doc.redo()
    assert len(doc.pages) == 4 and doc.modified
    doc.mark_saved("x.pdf")
    assert not doc.modified
    doc.undo()
    assert doc.modified


def test_rotation_keeps_bookmark_target():
    doc, p = make_doc()
    bm = doc.add_bookmark("A", p[2].uid, None, 0)
    doc.rotate_pages([p[2].uid], 90)
    doc.move_pages([p[2].uid], 0)
    assert doc.uid_index()[doc.bookmarks[0].target] == 0
    assert doc.bookmarks[0].id == bm


def test_bookmark_hierarchy_ops():
    doc, p = make_doc()
    a = doc.add_bookmark("A", p[0].uid, None, 0)
    b = doc.add_bookmark("B", p[1].uid, None, 1)
    c = doc.add_bookmark("C", p[2].uid, None, 2)
    doc.bookmark_indent(b)  # B を A の子へ
    doc.bookmark_indent(c)  # C を A の子へ（B の後ろ）
    assert [x.title for x in doc.bookmarks] == ["A"]
    assert [x.title for x in doc.bookmarks[0].children] == ["B", "C"]
    doc.bookmark_indent(c)  # C を B の子へ
    assert doc.bookmarks[0].children[0].children[0].title == "C"
    doc.bookmark_outdent(c)
    assert [x.title for x in doc.bookmarks[0].children] == ["B", "C"]
    doc.bookmark_up(c)
    assert [x.title for x in doc.bookmarks[0].children] == ["C", "B"]
    doc.move_bookmark(a, c, 0)  # 自分の子孫の下には移動できない
    assert doc.bookmarks[0].title == "A"
    doc.move_bookmark(b, None, 0)
    assert [x.title for x in doc.bookmarks] == ["B", "A"]
    doc.delete_bookmarks([a])
    assert [x.title for x in doc.bookmarks] == ["B"]
    doc.undo()
    assert [x.title for x in doc.bookmarks] == ["B", "A"]


def test_nup_remaps_bookmarks_and_split_keeps_uid():
    from pagekobo.ops import NUpOptions

    doc, p = make_doc(4)
    doc.bookmarks = [Bookmark("p2", p[1].uid), Bookmark("p3", p[2].uid)]
    sheets = doc.nup_pages([], NUpOptions(2))
    assert len(doc.pages) == 2
    idx = doc.uid_index()
    assert idx[doc.bookmarks[0].target] == 0 and idx[doc.bookmarks[1].target] == 1
    pieces = doc.split_pages([sheets[1]], "lr", False)
    assert pieces[0] == sheets[1] and len(doc.pages) == 3


def test_insert_with_bookmarks_keeps_order():
    doc, p = make_doc(4)
    doc.bookmarks = [Bookmark("p1", p[0].uid), Bookmark("p4", p[3].uid)]
    new = [Leaf(SRC, 9)]
    doc.insert_pages(2, new, [Bookmark("new", new[0].uid)])
    assert [b.title for b in doc.bookmarks] == ["p1", "new", "p4"]


def test_duplicate_places_copies_after_selection():
    doc, p = make_doc(4)
    new = doc.duplicate_pages([p[0].uid, p[2].uid])
    assert [x.index for x in doc.pages] == [0, 1, 2, 0, 2, 3]
    assert [x.uid for x in doc.pages[3:5]] == new
