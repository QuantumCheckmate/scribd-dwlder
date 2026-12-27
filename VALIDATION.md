# Release validation

## Baseline at c7b0f559ec29fc5a2f2dd11707537307466b45ce

Windows x64, Python 3.12.10, Edge 159.0.4402.78, PyMuPDF 2.3, Pillow 12.3.0, requests 2.34.2, curl_cffi 0.17.1, pytest 9.2.0, coverage 7.18.0 and Ruff 0.17.8.

The complete branch-aware run passed 369 tests and 135 subtests in 14.12 seconds at 69% coverage with Windows filesystem links available. The mixed fixture uses one browser pass, two compressed page responses and one shared generated scan. Run python -m pytest -q tests/test_browser_integration.py with SCRIBD_REQUIRED_BROWSER=1 to repeat it. The performance comparison will use the last patch and the refactored code on the same machine.

All integration documents in this work are generated locally. No authorized live sample was supplied. Live site compatibility remains unverified.

## Checkpoint A · 1.2.2

Windows Python 3.12.10 passed 379 tests and 135 subtests with no skips, 70% branch-aware coverage and a clean Ruff check. The extracted source passed the same tests. The installed wheel and both CLI entry points reported 1.2.2. Real offline Edge printed compressed mixed pages with an original embedded triangle font at batch sizes 1 and 40. The fixture reopens the result and a scan-only sibling, checks content, pixels, metadata, failure and interruption. Queue boundary and native save interruptions were exercised automatically. An initial run exposed a Windows cache cleanup failure after repeated Edge profile reuse. The integration test now creates and verifies cleanup of a fresh private profile per invocation. The application still reuses a persistent profile. Automated tests substitute for interactive launcher and manual document checks. Clean Windows builds and extracted ZIP checks run on GitHub.

Published [v1.2.2](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.2.2) from 734f0cd53448a5f8b39135a6ee478c9c4e080290 after [main tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52156401156) and [packaging](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52156401221). The [tag workflow](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52157075550) built, tested and published ScribdPDFDownloader-v1.2.2-Windows-x64.zip and its .zip.sha256 companion. A fresh download matched SHA-256 08d4c1255aa7590909adf081c9a00af154d7420b8a052e39f27414c277a6ed75. The extracted CLI reported 1.2.2.

## Checkpoint B · 1.2.3

The marked rotation and crop regression passed against PyMuPDF 1.24.14 and 2.3 on Windows. The declared minimum now matches the tested 1.24 patch. The 1.24.0 Windows wheel provided only the older fitz namespace, so it could silently fall back to a newer global pymupdf during a test.
