## v1.3.0 Compatibility and maintainability

- Existing commands, Python 3.10 support, download defaults, queue format and output naming are unchanged. The GUI still starts through run.py, the VBS launcher or python -m scribd_dwlder.gui.
- Windows package checks now verify both themes, the native notice files and offline PDF output. Unknown nested libraries fail packaging.

### Internal changes

- Keep the public scribd_dwlder, scribd_dwlder.core and scribd_dwlder.gui entry points. Private helpers moved into modules for parsing, transfers, assets, rendering, storage, PDF operations and scheduling. The GUI separates controls, themes and worker events from window lifetime.
- Check public call signatures, callback types, branch coverage, installed imports and generated PDFs during development.

### Upgrade and rollback

1. Finish active work and close the app. Copy settings.json and keep the previous installation. Existing PDFs need no conversion.
2. Extract the complete Windows ZIP into a new folder or install the new source package in a separate environment. Start it and check the saved queue, language and destinations. No settings migration is required.
3. To roll back, close 1.3.0 and reopen v1.2.3. Use the saved settings copy if needed. Set SCRIBD_CONFIG_PATH to a copy to test recovery without touching current settings.

Windows may retain browser cache files after profile reuse. Automated checks use generated documents. Live site compatibility remains unverified.

See [the changelog](https://github.com/QuantumCheckmate/scribd-dwlder/blob/v1.3.0/CHANGELOG.md) for details.

## Windows installation

1. Download the **Windows-x64 ZIP** and its **SHA-256** file below.
2. Extract the entire archive to a permanent folder.
3. Run **ScribdPDFDownloader.exe**. Keep the `_internal` folder beside it.

Python and all Python package dependencies are included. Microsoft Edge, Google Chrome, Chromium, or Brave remains necessary for documents that require browser rendering.

The companion **ScribdDownloaderCLI.exe** provides the command-line interface. Open PowerShell in the extracted folder and run `.\ScribdDownloaderCLI.exe --help`.

The release is not commercially code-signed, so Windows may identify the publisher as unknown. Verify the download with the published checksum. Corresponding source code is available in this release's **Source code** assets and in the repository.

## Script installation

The Python workflow remains supported. See `README.md` in the source archive for Python 3.10+, Tkinter, dependency installation, the VBScript launcher, and CLI instructions.

## License

Scribd PDF Downloader is distributed under **GNU AGPL-3.0-only**. The Windows archive includes the application license and third-party notices.
