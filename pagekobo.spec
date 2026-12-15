# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 設定。build.py から実行する（アイコン等を先に生成するため）。

from pathlib import Path

ROOT = Path(SPECPATH)
BUILD = ROOT / "build"

# 使わない Qt モジュールを除外してサイズと起動時間を減らす
QT_EXCLUDES = [
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuickControls2",
    "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtXml", "PySide6.QtConcurrent", "PySide6.QtDBus", "PySide6.QtPrintSupport",
    "PySide6.QtHelp", "PySide6.QtDesigner", "PySide6.QtUiTools", "PySide6.QtMultimedia",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtSvgWidgets", "PySide6.QtStateMachine",
]

a = Analysis(
    [str(ROOT / "src" / "pagekobo" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (str(ROOT / "LICENSE"), "."),
        (str(ROOT / "THIRD-PARTY-LICENSES.md"), "."),
        (str(BUILD / "licenses"), "licenses"),
    ],
    hiddenimports=["pagekobo.ui.mainwindow"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc", "pytest", "PIL", "numpy"] + QT_EXCLUDES,
    noarchive=False,
    optimize=1,
)

# 不要な Qt 翻訳ファイル（日本語以外）と大きな未使用DLLを除外
def _keep(entry):
    name = entry[0].replace("\\", "/")
    if "/translations/" in name and name.endswith(".qm"):
        return name.endswith("qtbase_ja.qm")
    for dll in ("Qt6Quick", "Qt6Qml", "Qt6Pdf", "opengl32sw", "Qt6OpenGL", "Qt6VirtualKeyboard"):
        if dll.lower() in name.lower():
            return False
    return True

a.datas = [d for d in a.datas if _keep(d)]
a.binaries = [b for b in a.binaries if _keep(b)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PageKobo",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=str(BUILD / "pagekobo.ico"),
    version=str(BUILD / "version_info.txt"),
)
