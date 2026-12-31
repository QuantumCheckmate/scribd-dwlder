## v1.6.1 Clearer wording and offline Help

- The Help reader uses larger proportional text, bold headings and extra space between wrapped lines.
- Queue and PDF controls use more consistent terminology in English, Romanian, French and German.
- Counts, sizes and percentages follow the selected language. CLI numeric errors and app-owned text editor buttons are translated. Page-range input and settings are unchanged.
- The Help reference covers more conditional controls. Use the arrow or page keys to scroll, and press F1 inside filename and link editors or on PDF results.

- Help beside Settings includes offline guides and a control reference. Press F1 for contextual Help, including inside review dialogs.

- Translated Activity export buttons wrap inside narrow windows. Download controls share available rows to preserve queue space.
- Visible hints explain which queue entries are affected and what happens to saved PDFs.
- PDF Actions explains pending downloads, page extraction, merge inputs and file preservation before you start.
- Activity warns that partial masking can leave titles, IDs and sensitive error details in copied logs.
- Closing the queue import and PDF Actions dialogs releases their controls on the Tk thread.

- Search and filter the queue, reorder pending documents, and preview filenames before applying changes. Queue-wide commands include hidden rows. Use **Download Selected** to restrict a run to the selection.
- Add links for the next batch while downloads run. Automatic start is optional and applies once. Imported lists always require a manual start.
- Queue changes save during the session. **Queue transfer** copies links, folders and names to a file you can review before importing. Transfers can contain private links and paths.
- Preview page ranges and merge order for saved PDFs. **PDF Actions** can schedule exports and a merge after a download batch. Choose fresh output paths. A conflict stops the sequence and preserves the originals and any completed exports.
- Folder checks run in the background. The CLI and Python API keep their existing defaults.

### Upgrade and rollback

1. Close the app. Back up your settings and keep the previous installation.
2. Extract the full ZIP into a new folder or update the source checkout. Existing queues and PDFs need no conversion.
3. To roll back, restore the pre-upgrade settings copy before opening your previous version. Keep a separate copy of the current settings if you plan to return to 1.6.1. A restored queue starts interrupted downloads from the beginning when you request them.

See the changelog in the source archive for details.

## Windows installation

1. Download the **Windows-x64 ZIP** and its **SHA-256** file below. In PowerShell, run `Get-FileHash -Algorithm SHA256 .\ScribdPDFDownloader-v1.6.1-Windows-x64.zip` and compare the result with the first value in the checksum file. Stop if they differ.
2. Extract the entire archive to a permanent folder.
3. Run **ScribdPDFDownloader.exe**. Keep the `_internal` folder beside it.

Python and all Python package dependencies are included. Microsoft Edge, Google Chrome, Chromium, or Brave remains necessary for documents that require browser rendering.

The companion **ScribdDownloaderCLI.exe** provides the command-line interface. Open PowerShell in the extracted folder and run `.\ScribdDownloaderCLI.exe --help`.

The release is not commercially code-signed, so Windows may identify the publisher as unknown. Verify the download with the published checksum. Corresponding source code is available in this release's **Source code** assets and in the repository.

## Script installation

The Python workflow remains supported. See `README.md` in the source archive for Python 3.10+, Tkinter, dependency installation, the VBScript launcher, and CLI instructions.

## License

Scribd PDF Downloader is distributed under **GNU AGPL-3.0-only**. The Windows archive includes the application license and third-party notices.
