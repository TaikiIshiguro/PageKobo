"""デジタル庁デザインシステム（DADS）のカラートークンに基づくスタイル."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# DADS カラートークン（主要なもの）
BLUE_900 = "#0017C1"  # キーカラー
BLUE_1000 = "#00118F"  # ホバー
BLUE_1100 = "#000082"  # 押下
BLUE_100 = "#D9E6FF"  # 選択背景
BLUE_50 = "#E8F1FE"
TEXT = "#1A1A1C"  # 本文
TEXT_SUB = "#626264"  # 補足
BORDER = "#949497"  # 区切り（強）
DIVIDER = "#D8D8DB"  # 区切り（弱）
BG = "#FFFFFF"
BG_SUB = "#F2F2F2"
CANVAS = "#E6E6E6"  # サムネイル一覧の地
FOCUS = "#FFD43D"  # フォーカスリング（黄）
ERROR = "#EC0000"
WARNING = "#B78F00"

FONT_FAMILIES = ["Yu Gothic UI", "Meiryo UI", "Segoe UI"]

QSS = f"""
QWidget {{
    color: {TEXT};
}}
QMainWindow, QDialog {{
    background: {BG};
}}
QToolBar {{
    background: {BG};
    border: none;
    border-bottom: 1px solid {DIVIDER};
    padding: 4px 8px;
    spacing: 2px;
}}
QToolBar::separator {{
    background: {DIVIDER};
    width: 1px;
    margin: 6px 6px;
}}
QToolButton {{
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px 6px;
    background: transparent;
}}
QToolButton:hover {{
    background: {BLUE_50};
    border-color: {BLUE_100};
}}
QToolButton:pressed, QToolButton:checked {{
    background: {BLUE_100};
}}
QToolButton:focus {{
    border: 2px solid {TEXT};
    background: {FOCUS};
}}
QPushButton {{
    border: 1px solid {BLUE_900};
    border-radius: 8px;
    padding: 6px 16px;
    min-height: 22px;
    background: {BG};
    color: {BLUE_900};
}}
QPushButton:hover {{
    background: {BLUE_50};
    color: {BLUE_1000};
    border-color: {BLUE_1000};
}}
QPushButton:pressed {{
    background: {BLUE_100};
}}
QPushButton:default {{
    background: {BLUE_900};
    color: white;
}}
QPushButton:default:hover {{
    background: {BLUE_1000};
}}
QPushButton:default:pressed {{
    background: {BLUE_1100};
}}
QPushButton:focus {{
    outline: none;
    border: 2px solid {TEXT};
}}
QPushButton:disabled {{
    color: #B4B4B7;
    border-color: #B4B4B7;
    background: {BG_SUB};
}}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 4px 8px;
    min-height: 22px;
    background: {BG};
    selection-background-color: {BLUE_900};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 2px solid {BLUE_900};
}}
QComboBox::drop-down {{
    border: none;
    width: 20px;
}}
QComboBox QAbstractItemView {{
    border: 1px solid {BORDER};
    selection-background-color: {BLUE_100};
    selection-color: {TEXT};
}}
QTreeWidget {{
    border: none;
    background: {BG};
    outline: none;
}}
QTreeWidget::item {{
    padding: 3px 2px;
}}
QTreeWidget::item:selected {{
    background: {BLUE_100};
    color: {TEXT};
}}
QTreeWidget::item:hover:!selected {{
    background: {BLUE_50};
}}
QStatusBar {{
    background: {BG_SUB};
    border-top: 1px solid {DIVIDER};
    color: {TEXT_SUB};
}}
QStatusBar QLabel {{
    color: {TEXT_SUB};
    padding: 0 8px;
}}
QMenuBar {{
    background: {BG};
    border-bottom: 1px solid {DIVIDER};
}}
QMenuBar::item {{
    padding: 4px 10px;
    background: transparent;
}}
QMenuBar::item:selected {{
    background: {BLUE_50};
}}
QMenu {{
    background: {BG};
    border: 1px solid {BORDER};
    padding: 4px 0;
}}
QMenu::item {{
    padding: 6px 28px 6px 40px;
}}
QMenu::icon {{
    position: absolute;
    left: 8px;
}}
QMenu::item:selected {{
    background: {BLUE_100};
    color: {TEXT};
}}
QMenu::item:disabled {{
    color: #B4B4B7;
}}
QMenu::separator {{
    height: 1px;
    background: {DIVIDER};
    margin: 4px 0;
}}
QSplitter::handle {{
    background: {DIVIDER};
}}
QGroupBox {{
    border: 1px solid {DIVIDER};
    border-radius: 8px;
    margin-top: 14px;
    padding: 12px 10px 8px 10px;
    font-weight: bold;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}}
QRadioButton, QCheckBox {{
    spacing: 8px;
    padding: 2px 0;
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: {DIVIDER};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {BLUE_900};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {BLUE_900};
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{
    background: {BLUE_1000};
}}
QProgressBar {{
    border: 1px solid {BORDER};
    border-radius: 4px;
    text-align: center;
    background: {BG_SUB};
    min-height: 14px;
}}
QProgressBar::chunk {{
    background: {BLUE_900};
    border-radius: 3px;
}}
QToolTip {{
    background: {TEXT};
    color: white;
    border: none;
    padding: 4px 8px;
}}
#paneHeader {{
    font-weight: bold;
    padding: 8px 10px 4px 10px;
}}
#paneRail {{
    background: {BG};
    border-right: 1px solid {DIVIDER};
}}
#paneToolbar {{
    border: none;
    border-top: 1px solid {DIVIDER};
    padding: 2px 2px;
    spacing: 0px;
}}
#paneToolbar QToolButton {{
    padding: 3px;
}}
#paneToolbar::separator {{
    margin: 4px 3px;
}}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSizeF(10.5)
    app.setFont(font)
    pal = app.palette()
    pal.setColor(QPalette.ColorRole.Window, QColor(BG))
    pal.setColor(QPalette.ColorRole.Base, QColor(BG))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(BG_SUB))
    pal.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.Button, QColor(BG))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(BLUE_900))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("white"))
    pal.setColor(QPalette.ColorRole.Link, QColor(BLUE_900))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(TEXT_SUB))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
