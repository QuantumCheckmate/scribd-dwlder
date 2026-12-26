## v1.1.1 security and reliability update

This release supersedes v1.1.0. It closes local-file inclusion paths in sanitized CSS/font handling, sets CLI cancellation before executor cleanup, adds document-wide resource limits and real offline Chromium tests, and completes native-runtime notices and provenance. Source distributions, extracted release archives, and artifact checksums are now validated explicitly. See `CHANGELOG.md` for the full list of fixes.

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
