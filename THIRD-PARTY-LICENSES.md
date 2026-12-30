# サードパーティライセンス（Third-Party Licenses）

頁工房（PageKobo）本体は MIT ライセンスです（`LICENSE` を参照）。
配布する実行ファイル（`PageKobo.exe`）には、以下のソフトウェアが含まれています。
各ライセンスの全文は実行ファイルに同梱しており、アプリの［ヘルプ］→［ライセンス情報］で読めます。

| ソフトウェア | 用途 | ライセンス | 入手先 |
|---|---|---|---|
| Python | 実行環境 | PSF License Agreement | https://www.python.org/ |
| pypdf | PDFの編集・保存 | BSD-3-Clause | https://github.com/py-pdf/pypdf |
| pypdfium2 | サムネイル描画（PDFiumのPythonバインディング） | Apache-2.0 または BSD-3-Clause | https://github.com/pypdfium2-team/pypdfium2 |
| PDFium | PDF描画エンジン | BSD-3-Clause（同梱ライブラリは下記） | https://pdfium.googlesource.com/pdfium/ |
| cryptography | パスワード付きPDFの復号（AES等） | Apache-2.0 または BSD-3-Clause | https://github.com/pyca/cryptography |
| OpenSSL | 暗号処理（cryptography に組み込み） | Apache-2.0 | https://www.openssl.org/ |
| cffi | cryptography が使用する C 言語連携 | MIT-0 | https://github.com/python-cffi/cffi |
| Qt 6 | GUI | LGPL-3.0 | https://www.qt.io/ |
| PySide6 / Shiboken6 | Qt の Python バインディング | LGPL-3.0 | https://doc.qt.io/qtforpython-6/ |
| PyInstaller（ブートローダ） | 実行ファイル化 | GPL-2.0-or-later（ブートローダ例外付き） | https://pyinstaller.org/ |

## PDFium に組み込まれているライブラリ

pypdfium2 が同梱する PDFium バイナリには、以下のライブラリが含まれています。

| ライブラリ | ライセンス |
|---|---|
| Abseil | Apache-2.0 |
| Anti-Grain Geometry 2.3 | AGG License（BSD 系） |
| dragonbox | Apache-2.0 with LLVM Exception / Boost Software License 1.0 |
| fast_float | Apache-2.0 / MIT / BSL-1.0 |
| FreeType | FreeType License（FTL） |
| HarfBuzz | MIT（Old MIT） |
| Highway | Apache-2.0 / BSD-3-Clause |
| ICU | Unicode License v3 |
| Little CMS | MIT |
| libjpeg-turbo | IJG License / BSD-3-Clause / zlib |
| OpenJPEG | BSD-2-Clause |
| libpng | PNG Reference Library License v2 |
| libtiff | libtiff License（BSD 系） |
| simdutf | Apache-2.0 / MIT |
| zlib | zlib License |

## cryptography に組み込まれている Rust ライブラリ

全文は `licenses/cryptography-rust/` と `licenses/OpenSSL-LICENSE.txt` にあります。
MIT と Apache-2.0 の選択式のものは MIT を選択しています。

| ライブラリ | 適用するライセンス |
|---|---|
| base64 / bitflags / cfg-if / foreign-types / foreign-types-shared / itoa / libc / once_cell / openssl-sys / pem / portable-atomic / pyo3 / pyo3-ffi | MIT |
| asn1 | BSD-3-Clause |
| openssl | Apache-2.0 |
| self_cell | Apache-2.0（GPL-2.0 との選択式） |
| Rust 標準ライブラリ | MIT または Apache-2.0 |

## Python に組み込まれているソフトウェア

expat（MIT）、libffi（MIT）、zlib（zlib License）、libmpdec（BSD-2-Clause）、OpenSSL（Apache-2.0）などが含まれています。
全文は `licenses/Python-third-party.txt`（Python 公式文書のライセンスの章）と、Python 本体のライセンス文にあります。

## Qt に組み込まれているソフトウェア

著作権表示とライセンス全文は `licenses/Qt-third-party/` にあります。

| ソフトウェア | ライセンス | ファイル |
|---|---|---|
| D3D12 Memory Allocator | MIT | `d3d12memoryallocator.txt` |
| Vulkan Memory Allocator | MIT | `vulkanmemoryallocator.txt` |
| BLAKE2 (reference implementation) | CC0-1.0 または Apache-2.0 | `blake2.txt` |
| Efficient Binary-Decimal and Decimal-Binary Conversion Routines for IEEE Doubles | BSD-3-Clause | `doubleconversion.txt` |
| Easing Equations by Robert Penner | BSD-3-Clause | `easing.txt` |
| Emoji Segmenter | Apache-2.0 | `emoji-segmenter.txt` |
| Freetype 2 | FTL または GPL-2.0-only | `freetype.txt` |
| Freetype 2 - zlib | Zlib | `freetype-zlib.txt` |
| Freetype 2 - Bitmap Distribution Format (BDF) support | MIT | `freetype-bdf.txt` |
| Freetype 2 - Portable Compiled Format (PCF) support | MIT および MIT-open-group | `freetype-pcf.txt` |
| HarfBuzz-NG | MIT | `harfbuzz-ng.txt` |
| sRGB color profile icc file | ICC-License | `icc-srgb-color-profile.txt` |
| LibJPEG-turbo | IJG および BSD-3-Clause | `libjpeg.txt` |
| LibPNG | Libpng および libpng-2.0 | `libpng.txt` |
| The Public Suffix List | MPL-2.0 | `psl-data.txt` |
| libpsl - C library to handle the Public Suffix List | BSD-3-Clause | `libpsl.txt` |
| MD4 | CC0-1.0 | `md4.txt` |
| MD4C | MIT | `md4c.txt` |
| MD5 | CC0-1.0 | `md5.txt` |
| PCRE2 | BSD-3-Clause-with-PCRE2-Binary-Like-Packages-Exception | `pcre2.txt` |
| PCRE2 - Stack-less Just-In-Time Compiler | BSD-2-Clause | `pcre2-sljit.txt` |
| Secure Hash Algorithms SHA-384 and SHA-512 | BSD-3-Clause | `rfc6234.txt` |
| Secure Hash Algorithm SHA-1 | SHA1-Public-Domain | `sha1.txt` |
| Secure Hash Algorithm SHA-3 - brg_endian | BSD-2-Clause | `sha3_endian.txt` |
| Secure Hash Algorithm SHA-3 - Keccak | CC0-1.0 | `sha3_keccak.txt` |
| SipHash Algorithm | CC0-1.0 | `siphash.txt` |
| TinyCBOR | MIT | `tinycbor.txt` |
| Wintab API | Lcs-Telegraphics | `wintab.txt` |
| Data Compression Library (zlib) | Zlib | `zlib.txt` |
| tl::expected | CC0-1.0 | `tlexpected.txt` |
| Apache Tika MimeType Definitions | Apache-2.0 | `tika-mimetypes.txt` |
| Unicode Character Database (UCD) | Unicode-3.0 | `unicode-character-database.txt` |
| Unicode Common Locale Data Repository (CLDR) | Unicode-3.0 | `unicode-cldr.txt` |
| OpenGL Headers | MIT | `opengl-headers.txt` |
| OpenGL ES 2 Headers | MIT | `opengl-es2-headers.txt` |
| Anti-aliasing rasterizer from FreeType 2 | FTL または GPL-2.0-only | `grayraster.txt` |
| Smooth Scaling Algorithm | BSD-2-Clause および Imlib2 | `smooth-scaling-algorithm.txt` |
| X Server helper | X11 および HPND | `xserverhelper.txt` |
| Mipmap generator for D3D12 | MIT | `rhi-miniengine-d3d12-mipmap.txt` |
| Adobe Glyph List For New Fonts | BSD-3-Clause | `aglfn.txt` |
| Vulkan API Registry | Apache-2.0 または MIT | `vulkan-xml-spec.txt` |
| TIFF Software Distribution (libtiff) | libtiff | `libtiff.txt` |
| WebP (libwebp) | BSD-3-Clause | `libwebp.txt` |
| XSVG（Qt SVG） | HPND-sell-variant | `xsvg.txt` |

Public Suffix List（MPL-2.0）は改変しておらず、ソースは https://publicsuffix.org/list/ から入手できます。

## Qt / PySide6（LGPL-3.0）について

本ソフトウェアは Qt および PySide6 を LGPL-3.0 に基づいて利用しています（改変はしていません）。

- Qt・PySide6 のソースコードは https://download.qt.io/ および https://code.qt.io/ から入手できます。
- 利用者は、LGPL-3.0 で認められた範囲で、同梱の Qt / PySide6 を別バージョンに差し替えることができます。
  本ソフトウェアのソースコードとビルド手順（`build.py`）は公開しているため、
  任意のバージョンの Qt / PySide6 と組み合わせて再ビルドできます。
- LGPL-3.0 と、その前提となる GPL-3.0 の全文は `licenses/Qt-PySide6/` にあります（実行ファイルにも同梱）。

## PyInstaller について

PyInstaller のブートローダは GPL-2.0-or-later ですが、
「PyInstaller で生成した実行ファイルを任意のライセンスで配布してよい」という例外条項が付いています。

## アイコン

アプリ内のアイコンは本プロジェクトで作成したもので、MIT ライセンスです。

---

## pypdf

```
Copyright (c) 2006-2008, Mathieu Fenniak
Some contributions copyright (c) 2007, Ashish Kulkarni <kulkarni.ashish@gmail.com>
Some contributions copyright (c) 2014, Steve Witham <switham_github@mac-guyver.com>

All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

* Redistributions of source code must retain the above copyright notice,
this list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice,
this list of conditions and the following disclaimer in the documentation
and/or other materials provided with the distribution.
* The name of the author may not be used to endorse or promote products
derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```

## PDFium

```
Copyright 2014 The PDFium Authors

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.
   * Neither the name of Google Inc. nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
