from pypdf import PdfReader

from conftest import A4
from pagekobo import ops
from pagekobo.geometry import PAPER_SIZES
from pagekobo.model import Bookmark, display_size, rotated
from pagekobo.pdfio import Source, write_pdf


def outline_tree(reader):
    def conv(items):
        out = []
        for it in items:
            if isinstance(it, list):
                out[-1][2].extend(conv(it))
            else:
                out.append((it.title, reader.get_destination_page_number(it), []))
        return out

    return conv(reader.outline)


def sizes(reader):
    out = []
    for p in reader.pages:
        w, h = float(p.mediabox.width), float(p.mediabox.height)
        out.append((round(h), round(w)) if p.rotation % 180 else (round(w), round(h)))
    return out


def test_load_reads_sizes_and_outline(pdf_factory):
    path = pdf_factory(
        [A4, (842, 595)],
        rotations=[0, 90],
        outline=[("第1章", 0, [("1.1", 1, [])])],
    )
    src = Source(str(path))
    assert src.page_count == 2
    assert src.sizes[1] == (595, 842)  # 90度回転で縦長に見える
    pages, bms = src.make_pages()
    assert bms[0].title == "第1章" and bms[0].target == pages[0].uid
    assert bms[0].children[0].target == pages[1].uid
    src.close()


def test_reorder_rotate_duplicate_and_bookmarks(pdf_factory, tmp_path):
    path = pdf_factory([A4, (500, 500), (300, 400)])
    src = Source(str(path))
    pages, _ = src.make_pages()
    p0, p1, p2 = pages
    new = ops.move_pages(pages, {p2.uid}, 0)  # p2, p0, p1
    new[1] = rotated(new[1], 90)
    new.append(new[0])  # 複製（同じノードを再利用しても書ける）
    bms = [Bookmark("A", p0.uid, [Bookmark("B", p1.uid)]), Bookmark("消えたページ", 999)]
    out = tmp_path / "out.pdf"
    write_pdf(str(out), new, bms)
    r = PdfReader(out)
    assert sizes(r) == [(300, 400), (842, 595), (500, 500), (300, 400)]
    assert r.pages[1].rotation == 90
    tree = outline_tree(r)
    assert tree[0][:2] == ("A", 1)
    assert tree[0][2][0][:2] == ("B", 2)
    assert tree[1][0] == "消えたページ"
    src.close()


def test_overwrite_source_file(pdf_factory):
    path = pdf_factory([A4, A4, A4])
    src = Source(str(path))
    pages, _ = src.make_pages()
    write_pdf(str(path), pages[:1])  # 開いているファイル自身への上書き
    assert len(PdfReader(path).pages) == 1
    src.close()


def test_nup_auto_a3(pdf_factory, tmp_path):
    path = pdf_factory([A4] * 3)
    src = Source(str(path))
    pages, _ = src.make_pages()
    sheets, mapping = ops.nup(pages, ops.NUpOptions(per_sheet=2))
    assert len(sheets) == 2
    assert sheets[0].uid == pages[0].uid and mapping[pages[1].uid] == pages[0].uid
    w, h = display_size(sheets[0])
    a3w, a3h = PAPER_SIZES["A3"]
    assert abs(w - a3h) < 1 and abs(h - a3w) < 1  # A3横
    out = tmp_path / "nup.pdf"
    write_pdf(str(out), sheets)
    r = PdfReader(out)
    assert len(r.pages) == 2
    assert round(float(r.pages[0].mediabox.width)) == round(a3h)
    assert r.pages[0].get_contents().get_data().count(b" cm") == 2  # 2ページ分を配置
    src.close()


def test_nup_rtl_and_paper(pdf_factory):
    path = pdf_factory([A4] * 4)
    src = Source(str(path))
    pages, _ = src.make_pages()
    sheets, _ = ops.nup(pages, ops.NUpOptions(per_sheet=4, rtl=True, paper="A4"))
    sheet = sheets[0]
    assert len(sheets) == 1 and display_size(sheet) == PAPER_SIZES["A4"]
    first = sheet.items[0]
    assert first.node is pages[0] and first.x >= sheet.width / 2 - 1e-6  # 右上が1ページ目
    assert first.y > sheet.height / 2
    src.close()


def test_split_then_write(pdf_factory, tmp_path):
    a3 = (PAPER_SIZES["A3"][1], PAPER_SIZES["A3"][0])  # A3横
    path = pdf_factory([a3], rotations=[0])
    src = Source(str(path))
    pages, _ = src.make_pages()
    pieces = ops.split(pages[0], "lr")
    assert pieces[0].uid == pages[0].uid
    for p in pieces:
        w, h = display_size(p)
        assert abs(w - PAPER_SIZES["A4"][0]) < 1 and abs(h - PAPER_SIZES["A4"][1]) < 1
    # 分割した結果をさらに面付け（入れ子の切り抜きが必要なケース）
    sheets, _ = ops.nup([rotated(pieces[1], 90), pieces[0]], ops.NUpOptions(per_sheet=2))
    out = tmp_path / "split.pdf"
    write_pdf(str(out), pieces + sheets)
    r = PdfReader(out)
    assert len(r.pages) == 3
    assert round(float(r.pages[0].mediabox.width)) == round(PAPER_SIZES["A4"][0])
    src.close()


def test_split_of_crop_is_flattened(pdf_factory):
    path = pdf_factory([(800, 400)])
    src = Source(str(path))
    pages, _ = src.make_pages()
    left = ops.split(pages[0], "lr")[0]
    quarter = ops.split(left, "tb")[1]
    assert quarter.inner is pages[0]
    assert quarter.rect == (0.0, 0.0, 400.0, 200.0)
    src.close()


def test_blank_page(tmp_path):
    out = tmp_path / "blank.pdf"
    write_pdf(str(out), [ops.blank_like(None)])
    assert len(PdfReader(out).pages) == 1
