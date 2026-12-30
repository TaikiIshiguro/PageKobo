"""パスワード付きPDFを、暗号方式ごとに「開く→描画→保存」まで確認する.

白紙ページだけでは復号の失敗に気づけない（AES-128 は開けても保存で失敗していた）ため、
ページ内容とブックマークが正しく保存されることまで確かめる。
"""

import pypdfium2 as pdfium
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from pagekobo.pdfio import PasswordRequired, Source, write_pdf

ALGORITHMS = ["RC4-40", "RC4-128", "AES-128", "AES-256-R5", "AES-256"]


def make_encrypted(path, algorithm, user_password):
    w = PdfWriter()
    page = w.add_blank_page(300, 400)
    stream = DecodedStreamObject()
    stream.set_data(b"1 0 0 rg 0 0 300 400 re f")
    page[NameObject("/Contents")] = w._add_object(stream)
    w.add_outline_item(title="第1章", page_number=0)
    w.encrypt(user_password, "owner", algorithm=algorithm)
    w.write(str(path))
    return str(path)


def check_open_and_save(path, password, out):
    src = Source(path, password)
    try:
        doc = pdfium.PdfDocument(src.work_path, password=password)
        bitmap = doc[0].render(scale=0.1)
        assert tuple(bitmap.buffer[:3]) == (0, 0, 255)  # BGR の赤
        doc.close()
        pages, bookmarks = src.make_pages()
        write_pdf(str(out), pages, bookmarks)
    finally:
        src.close()
    r = PdfReader(out)
    assert not r.is_encrypted
    assert b"300 400 re" in r.pages[0].get_contents().get_data()
    assert [x.title for x in r.outline] == ["第1章"]


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_user_password(tmp_path, algorithm):
    path = make_encrypted(tmp_path / "in.pdf", algorithm, "secret")
    for wrong in (None, "wrong"):
        with pytest.raises(PasswordRequired):
            Source(path, wrong)
    check_open_and_save(path, "secret", tmp_path / "out.pdf")


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_owner_password_only(tmp_path, algorithm):
    """閲覧にパスワードが要らない（編集等だけ制限された）PDFは、尋ねずに開ける."""
    path = make_encrypted(tmp_path / "in.pdf", algorithm, "")
    check_open_and_save(path, None, tmp_path / "out.pdf")


def test_japanese_password(tmp_path):
    path = make_encrypted(tmp_path / "in.pdf", "AES-256", "ひみつ")
    check_open_and_save(path, "ひみつ", tmp_path / "out.pdf")
