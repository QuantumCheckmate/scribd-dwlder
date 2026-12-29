## v1.4.1 Queue recovery and better diagnostics

- In **Details**, fix and retry a failed link, locate a moved PDF, or explicitly download it again. **Undo** restores the last queue cleanup within the current session.
- The latest batch result offers actions for saved files, folders, and failed rows. Choose sound, taskbar flash, summary dialogs, and single-folder auto-open independently.
- Settings adds clipboard and queue privacy, performance presets, browser detection and a local rendering check, and request and rendering limits. The CLI and Python API keep their existing defaults.
- Activity keeps recent entries across runs. Filter by batch, errors, or one selected document. **Copy redacted** masks common links and paths. Always review the copy before sharing.

### Upgrade and rollback

1. Close the app. Back up your settings and keep the previous installation.
2. Extract the full ZIP into a new folder or update the source checkout. Existing queues and PDFs need no conversion.
3. To roll back, restore the pre-upgrade settings copy before opening an older version. Older versions can interpret Missing rows as Pending. Version 1.3.1 also discards the newer privacy, troubleshooting, and layout settings when saving.

See the changelog in the source archive for details.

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
