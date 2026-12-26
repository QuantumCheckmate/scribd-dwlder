# Third-party notices

The Windows distribution includes unmodified third-party runtime components. Python distribution license texts are collected into `licenses/` during the build. Versioned native-component notices and their upstream provenance are in `licenses/native/`; `native-inventory.json` records the hash of every bundled executable, DLL, and Python extension. The respective projects retain their own copyrights.

## Python and application dependencies

- Python — Python Software Foundation License: https://docs.python.org/3/license.html
- Tcl/Tk — Tcl/Tk license: https://www.tcl.tk/software/tcltk/license.html
- PyInstaller bootloader — GPL with a special exception permitting bundled applications: https://pyinstaller.org/
- PyMuPDF / MuPDF — GNU AGPL-3.0 or commercial licensing: https://pymupdf.readthedocs.io/
- Pillow — HPND license: https://python-pillow.github.io/
- Requests — Apache-2.0: https://requests.readthedocs.io/
- certifi — MPL-2.0: https://github.com/certifi/python-certifi
- cffi — MIT: https://cffi.readthedocs.io/
- charset-normalizer — MIT: https://github.com/jawah/charset_normalizer
- idna — BSD-3-Clause: https://github.com/kjd/idna
- pycparser — BSD-3-Clause: https://github.com/pycparser/pycparser
- urllib3 — MIT: https://urllib3.readthedocs.io/
- setuptools — MIT: https://setuptools.pypa.io/

Optional transitive distribution notices are included when those distributions are present in the build environment. Unused optional packages are excluded from the frozen application by the PyInstaller specifications.

## curl-cffi and native curl payload

- curl-cffi and curl-impersonate — MIT; see the curl-cffi distribution notice and `licenses/native/curl-impersonate-2.4.2/`.
- curl 8.23.0 — curl license; see `licenses/native/curl-8.23.0/`.
- BoringSSL at curl-impersonate 2.4.2's recorded commit — see `licenses/native/boringssl-156c7b75/`.
- zlib 1.4, Brotli 1.2.1, zstd 1.6.0, c-ares 1.34.9, nghttp2 1.63.0, ngtcp2 1.20.0, and nghttp3 1.15.0 — see their versioned directories under `licenses/native/`.
- Brotli Python binding — MIT; see the Brotli distribution notice when its extension is bundled.

Upstream URLs and SHA-256 values for these texts are recorded in `licenses/native/sources.json`.

## Interpreter and other native components

- OpenSSL 3.0.16 (`libcrypto-3.dll`, `libssl-3.dll`) — Apache-2.0; see `licenses/native/openssl-3.0.16/`.
- Standalone zlib 1.3.1 (`zlib1.dll`) — zlib license; see `licenses/native/zlib-1.3.1/`.
- Tcl 8.6.15 — see `licenses/native/tcl-8.6.15/`; Tk's corresponding `license.terms` is collected from the interpreter.
- Microsoft VC/UCRT runtime files — redistribution remains subject to Microsoft's terms; see `licenses/native/microsoft/` and https://visualstudio.microsoft.com/license-terms/vs2022-cruntime/ .

## MuPDF third-party components and resources

The MuPDF 1.28.7 payload notice set includes the enabled FreeType, HarfBuzz, jbig2dec, OpenJPEG, Little CMS, libjpeg, zlib, MuJS, and Gumbo components, plus Charis SIL, Droid, Han, Noto, and hyphenation resource notices. These texts are under `licenses/native/mupdf-1.28.7/` with commit-pinned provenance. PyMuPDF/MuPDF's own AGPL texts remain in `licenses/pymupdf/`.

This notice is informational and does not replace the included license texts or the terms of any component.
