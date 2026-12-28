## v1.3.1 Faster Windows startup

- Double-clicking the VBScript launcher no longer flashes a console window during Python checks.
- The launcher can open the GUI directly with the first Python installation on PATH. It still checks alternate installations when needed. In five trials per build on one Windows PC, median launch time fell from 2.47 seconds before the startup optimizations to 1.73 seconds afterward.
- The GUI loads download and PDF libraries when you first use those features. This also reduces startup work for the bundled Windows executable.

### Upgrade and rollback

1. Close the app and keep a copy of your settings file and previous installation.
2. Extract the complete Windows ZIP into a new folder or update your source checkout. Your settings, queue and existing PDFs need no conversion.
3. To roll back, close 1.3.1 and reopen v1.3.0. Restore the settings copy if needed.

See [the changelog](https://github.com/QuantumCheckmate/scribd-dwlder/blob/v1.3.1/CHANGELOG.md) for details.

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
