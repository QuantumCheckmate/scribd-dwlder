## v1.4.0 Live results and a larger download queue

- **Download queued** starts pending documents only. Use **Retry failed** or **Restart cancelled** to run previous attempts again. **Add & download** includes new links and shows the count before starting. The CLI and Python API keep their existing defaults.
- Open each saved PDF as soon as it finishes. See how many documents are saved, failed, cancelled, active or waiting. A full progress bar means every document has an outcome.
- Review duplicates and keep unrecognized lines for correction. Pin the link editor or collapse it and resize Activity to see more rows.
- Select a row and choose **Details** to copy its full link or saved path. Use Shift+F10 for row actions, F2 to edit a filename and Enter to open a saved PDF.
- Larger text and translated controls fit better in small windows. The dark theme has clearer button labels.

### Upgrade and rollback

1. Close the app and back up your settings file. Keep the previous installation.
2. Extract the full ZIP into a new folder or update the source checkout. Existing queues and PDFs need no conversion. Review failed and cancelled rows separately before restarting them.
3. To roll back, close 1.4.0 and reopen 1.3.1. Saving in 1.3.1 drops the editor pin and Activity preferences. Restore the backup if needed. The older Download action can restart failed and cancelled rows.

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
