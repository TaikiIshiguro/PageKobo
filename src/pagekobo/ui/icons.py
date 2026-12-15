"""アプリ内蔵の線画アイコン（本プロジェクトで作成。MITライセンス）."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

TEXT = "#1A1A1C"
PRIMARY = "#0017C1"
DISABLED = "#B4B4B7"

# 24x24 の stroke ベース。{c} を色で置き換える。
_PATHS: dict[str, str] = {
    "open": '<path d="M3 6.5V18a1.5 1.5 0 0 0 1.5 1.5h15A1.5 1.5 0 0 0 21 18V9a1.5 1.5 0 0 0-1.5-1.5H12L10 5H4.5A1.5 1.5 0 0 0 3 6.5z"/>',
    "save": '<path d="M5 3.5h11l3.5 3.5v12a1.5 1.5 0 0 1-1.5 1.5H6A1.5 1.5 0 0 1 4.5 19V5A1.5 1.5 0 0 1 6 3.5z"/><path d="M8 3.5v5h7v-5"/><rect x="7.5" y="13" width="9" height="7.5"/>',
    "save_as": '<path d="M13 20.5H6A1.5 1.5 0 0 1 4.5 19V5A1.5 1.5 0 0 1 6 3.5h10l3.5 3.5v4"/><path d="M8 3.5v5h7v-5"/><path d="M15 21l1-3 4.5-4.5 2 2L18 20z"/>',
    "undo": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "redo": '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    "rotate_right": '<path d="M20 4v5h-5"/><path d="M19.4 9A8 8 0 1 0 20 14"/>',
    "rotate_left": '<path d="M4 4v5h5"/><path d="M4.6 9A8 8 0 1 1 4 14"/>',
    "duplicate": '<rect x="8.5" y="8.5" width="12" height="12" rx="1.5"/><path d="M15.5 8.5V5A1.5 1.5 0 0 0 14 3.5H5A1.5 1.5 0 0 0 3.5 5v9A1.5 1.5 0 0 0 5 15.5h3.5"/>',
    "delete": '<path d="M4 6.5h16"/><path d="M9.5 6.5V4h5v2.5"/><path d="M6 6.5l1 13.5a1.5 1.5 0 0 0 1.5 1.5h7a1.5 1.5 0 0 0 1.5-1.5l1-13.5"/><path d="M10 10.5v7M14 10.5v7"/>',
    "insert": '<path d="M14 3.5H6.5A1.5 1.5 0 0 0 5 5v14a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 19V8.5z"/><path d="M14 3.5v5h5"/><path d="M12 11v7M8.5 14.5h7"/>',
    "extract": '<path d="M14 3.5H6.5A1.5 1.5 0 0 0 5 5v14a1.5 1.5 0 0 0 1.5 1.5H11"/><path d="M14 3.5v5h5V12"/><path d="M14 17.5h7M18 14.5l3 3-3 3"/>',
    "nup": '<rect x="2.5" y="5" width="19" height="14" rx="1.5"/><path d="M12 5v14"/><path d="M5.5 9h3.5M5.5 12h3.5M15 9h3.5M15 12h3.5"/>',
    "split": '<rect x="2.5" y="5" width="19" height="14" rx="1.5"/><path d="M12 3v3M12 9v2M12 13v2M12 18v3" />',
    "blank": '<path d="M14 3.5H6.5A1.5 1.5 0 0 0 5 5v14a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 19V8.5z"/><path d="M14 3.5v5h5"/>',
    "bookmark_add": '<path d="M6 3.5h9V21l-4.5-3.5L6 21z"/><path d="M19 5v6M16 8h6"/>',
    "bookmark_child": '<path d="M4 4v9a2 2 0 0 0 2 2h4"/><path d="M12 9h8v12l-4-3-4 3z"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "indent": '<path d="M4 6h16M10 12h10M10 18h10M4 9.5l3.5 2.5L4 14.5"/>',
    "outdent": '<path d="M4 6h16M10 12h10M10 18h10M7.5 9.5L4 12l3.5 2.5"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "window": '<rect x="3" y="4.5" width="18" height="15" rx="1.5"/><path d="M3 8.5h18"/>',
    "warning": '<path d="M12 3.5l9.5 16.5h-19z"/><path d="M12 10v4.5M12 17v.5"/>',
    "chevron_left": '<path d="M14.5 6l-6 6 6 6"/>',
    "chevron_right": '<path d="M9.5 6l6 6-6 6"/>',
    "bookmark": '<path d="M7 3.5h10V21l-5-3.8L7 21z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    "app": '<rect x="5" y="2.5" width="12" height="16" rx="1.5"/><path d="M9 21.5h10.5A1.5 1.5 0 0 0 21 20V7"/><path d="M8 7h6M8 10.5h6M8 14h4"/>',
}


def svg(name: str, color: str = TEXT, width: float = 1.6) -> str:
    body = _PATHS[name]
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    )


def _render(name: str, color: str, size: int, width: float = 1.6) -> QPixmap:
    r = QSvgRenderer(QByteArray(svg(name, color, width).encode()))
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, size, size))
    p.end()
    return QPixmap.fromImage(img)


@lru_cache(maxsize=None)
def icon(name: str, color: str = TEXT) -> QIcon:
    ic = QIcon()
    for s in (16, 20, 24, 32, 48):
        ic.addPixmap(_render(name, color, s), QIcon.Mode.Normal)
        ic.addPixmap(_render(name, DISABLED, s), QIcon.Mode.Disabled)
    return ic


@lru_cache(maxsize=None)
def pixmap(name: str, color: str, size: int) -> QPixmap:
    return _render(name, color, size, 2.0)


def app_icon() -> QIcon:
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(app_pixmap(s))
    return ic


def app_pixmap(size: int) -> QPixmap:
    """青地に白い書類のアプリアイコン."""
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    from PySide6.QtGui import QColor

    p.setBrush(QColor(PRIMARY))
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.18, size * 0.18)
    inner = _render("app", "#FFFFFF", int(size * 0.8), 1.8)
    p.drawPixmap(int(size * 0.1), int(size * 0.1), inner)
    p.end()
    return QPixmap.fromImage(img)


ICON_SIZE = QSize(24, 24)
