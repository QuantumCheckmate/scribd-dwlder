# Release validation

## Baseline at c7b0f559ec29fc5a2f2dd11707537307466b45ce

Windows x64, Python 3.12.10, Edge 159.0.4402.78, PyMuPDF 2.3, Pillow 12.3.0, requests 2.34.2, curl_cffi 0.17.1, pytest 9.2.0, coverage 7.18.0 and Ruff 0.17.8.

The complete branch-aware run passed 369 tests and 135 subtests in 14.12 seconds at 69% coverage with Windows filesystem links available. The mixed fixture uses one browser pass, two compressed page responses and one shared generated scan. Run python -m pytest -q tests/test_browser_integration.py with SCRIBD_REQUIRED_BROWSER=1 to repeat it. The performance comparison will use the last patch and the refactored code on the same machine.

All integration documents in this work are generated locally. No authorized live sample was supplied. Live site compatibility remains unverified.
