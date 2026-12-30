"""PageKobo.exe（単体EXE）をビルドする.

使い方:
    python -m venv .venv
    .venv\\Scripts\\python -m pip install -r requirements-dev.txt
    .venv\\Scripts\\python build.py

出力: dist\\PageKobo.exe
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
sys.path.insert(0, str(ROOT / "src"))

# 実行ファイルに同梱するライセンス全文（パッケージ名 → 配布物内のファイル）
# Qt / PySide6 / Shiboken6 は配布物に商用ライセンスの文面しか入っていないため、
# 適用する LGPL-3.0（と、その前提の GPL-3.0）の全文を licenses/ に置いて同梱する
LICENSE_PACKAGES = ["pypdf", "pypdfium2", "pyinstaller", "cryptography", "cffi"]


def make_icon() -> Path:
    from PySide6.QtGui import QGuiApplication

    from pagekobo.ui.icons import app_pixmap

    app = QGuiApplication.instance() or QGuiApplication(["build"])  # noqa: F841
    path = BUILD / "pagekobo.ico"
    # 256px の画像から ico を作る（Qt の ico プラグインを使用）
    if not app_pixmap(256).save(str(path), "ICO"):
        raise RuntimeError("アイコンの作成に失敗しました")
    return path


def collect_licenses() -> Path:
    out = BUILD / "licenses"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)  # OneDrive 等で削除しきれない場合がある
    shutil.copytree(ROOT / "licenses", out, dirs_exist_ok=True)
    for pkg in LICENSE_PACKAGES:
        dist = metadata.distribution(pkg)
        files = [f for f in (dist.files or []) if "licenses/" in str(f).replace("\\", "/") or
                 Path(str(f)).name.upper().startswith(("LICENSE", "COPYING"))]
        for f in files:
            src = Path(dist.locate_file(f))
            if not src.is_file() or src.suffix in (".py", ".pyc"):
                continue
            rel = str(f).replace("\\", "/").split("licenses/", 1)[-1]
            dest = out / pkg / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
    (out / "Python-LICENSE.txt").write_text(
        (Path(sys.base_prefix) / "LICENSE.txt").read_text(encoding="utf-8", errors="replace")
        if (Path(sys.base_prefix) / "LICENSE.txt").exists()
        else "Python Software Foundation License: https://docs.python.org/3/license.html\n",
        encoding="utf-8",
    )
    return out


def write_version_file() -> Path:
    from pagekobo import APP_NAME_FULL, __version__

    nums = tuple(int(x) for x in __version__.split(".")) + (0,)
    v = ", ".join(str(n) for n in nums[:4])
    text = f"""
VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}), prodvers=({v}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041104B0', [
      StringStruct('FileDescription', '{APP_NAME_FULL}'),
      StringStruct('FileVersion', '{__version__}'),
      StringStruct('InternalName', 'PageKobo'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'PageKobo.exe'),
      StringStruct('ProductName', '{APP_NAME_FULL}'),
      StringStruct('ProductVersion', '{__version__}')])]),
    VarFileInfo([VarStruct('Translation', [0x0411, 1200])])
  ]
)
"""
    path = BUILD / "version_info.txt"
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


def main() -> int:
    BUILD.mkdir(exist_ok=True)
    make_icon()
    collect_licenses()
    write_version_file()
    # OneDrive 配下だと中間ファイルがロックされて削除できないことがあるため、作業フォルダは一時領域に置く
    import tempfile

    work = Path(tempfile.gettempdir()) / "PageKobo-build"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--workpath", str(work),
           str(ROOT / "pagekobo.spec")]
    print(" ".join(cmd))
    return subprocess.call(cmd, cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
