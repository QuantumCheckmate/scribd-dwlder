## v1.2.2 download reliability update

- Reject gaps and conflicting page records. Detect missing trailing pages when the source declares a reliable total.
- Validate downloaded and inline images before saving. A required image that cannot be decoded or exceeds 64 million pixels stops the download if alternatives fail.
- Preserve page dimensions with styled borders, retry missing font families on alternate hosts and report unresolved fonts.
- Allow normal response header latency while retaining cancellation and transfer deadlines.
- Write Windows queue settings within the same 4 MiB limit used when restoring them. Advance filename suffixes after repeated collisions.
- Wait for native PDF work before cleanup. Interrupted CLI PDF actions now return exit code 130.

See [the changelog](https://github.com/QuantumCheckmate/scribd-dwlder/blob/v1.2.2/CHANGELOG.md) for details. Offline fixtures cover the release checks. Live site compatibility remains unverified.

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
