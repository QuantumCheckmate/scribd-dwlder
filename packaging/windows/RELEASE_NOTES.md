## v1.2.1 download reliability and performance update

This update fixes downloads that failed with “unexpected page data format” on compressed responses. It also protects original PDFs when combining page export and merge, preserves captions and navigation, and runs native PDF operations on one dedicated worker.

Downloads reuse HTTP connections. The browser now renders 40 pages per pass by default. Existing GUI preferences are preserved; reduce this setting on systems with limited memory. See [the changelog](https://github.com/QuantumCheckmate/scribd-dwlder/blob/v1.2.1/CHANGELOG.md) for details.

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
