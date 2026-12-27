## v1.2.3 Queue and PDF tools

- Keep queue actions accessible on short displays and preserve completed work when closing during a download.
- Match new GUI links by document ID. Existing duplicate rows keep their names and destinations.
- Preserve rotated and cropped PDF links and promote surviving bookmarks when a parent is omitted. PyMuPDF 1.24.14 or newer is required.
- Reserve the requested merge filename before naming page exports. Automatic exports receive unique names. An explicit merge replaces an existing non-source destination only after success.
- Verify scan and searchable text output in both the built and extracted Windows applications.

See [the changelog](https://github.com/QuantumCheckmate/scribd-dwlder/blob/v1.2.3/CHANGELOG.md) for details. Offline fixtures cover the release checks. Live site compatibility remains unverified.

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
