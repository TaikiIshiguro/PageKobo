import sys
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

A4 = (595.28, 841.89)


def make_pdf(path: Path, sizes, rotations=None, outline=None) -> Path:
    """サイズ指定の白紙PDF。各ページに識別用のテキスト描画命令を入れる."""
    w = PdfWriter()
    for i, (pw, ph) in enumerate(sizes):
        page = w.add_blank_page(pw, ph)
        stream = DecodedStreamObject()
        stream.set_data(f"0 0 0 rg 10 10 {pw - 20} {ph - 20} re f % page{i}\n".encode())
        page[NameObject("/Contents")] = w._add_object(stream)
        if rotations and rotations[i]:
            page.rotate(rotations[i])
    if outline:
        def add(items, parent=None):
            for title, page_no, children in items:
                ref = w.add_outline_item(title=title, page_number=page_no, parent=parent)
                add(children, ref)
        add(outline)
    with open(path, "wb") as fh:
        w.write(fh)
    return path


@pytest.fixture
def pdf_factory(tmp_path):
    counter = {"n": 0}

    def factory(sizes, rotations=None, outline=None):
        counter["n"] += 1
        return make_pdf(tmp_path / f"in{counter['n']}.pdf", sizes, rotations, outline)

    return factory
