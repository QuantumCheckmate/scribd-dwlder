# Scribd PDF Downloader

[![Tests on main](https://github.com/QuantumCheckmate/scribd-dwlder/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/QuantumCheckmate/scribd-dwlder/actions/workflows/tests.yml?query=branch%3Amain)
[![Windows package on main](https://github.com/QuantumCheckmate/scribd-dwlder/actions/workflows/windows-release.yml/badge.svg?branch=main)](https://github.com/QuantumCheckmate/scribd-dwlder/actions/workflows/windows-release.yml?query=branch%3Amain)

Save public Scribd documents as PDFs from the [desktop app](#using-the-gui)
or the [command line](#using-the-command-line). Only download documents you
have the right to save.

[Version 1.6.1](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.6.1)
includes clearer controls, offline Help and improved translations. Queue search
and filters, filename previews, queue transfers and PDF actions help you prepare
downloads. Version 1.5.1 clarified download scope, file preservation and privacy.

Version 1.6.0 added offline **Help** beside **Settings**. Browse
task guides or **Controls and shortcuts** in the selected language. Press **F1**
for help with the focused control or panel. In review dialogs, Help expands
inside the dialog and preserves your edits. Selected controls also offer short
tips on hover or keyboard focus. The queue context menu keeps its row actions.
The Help window uses larger text, bold headings and extra space between wrapped
lines. Tab to the topic text and use the arrow keys or Page Up and Page Down
to read longer pages.

Version 1.6.1 expands the reference, aligns queue and PDF terms, localizes
display numbers and CLI errors in all four languages, and improves Help readability.

- Use Scribd links with `/doc/`, `/document/`, `/read/` or `/embeds/`, including
  regional links such as `https://ro.scribd.com/document/490121379/Title`.
  Bare document IDs must contain at least three digits.
- Download several documents at once. Use one shared folder or choose a folder
  and filename for each document. The default filename comes from the title.
- Export page ranges or merge PDFs with bookmarks. Both interfaces keep the
  original downloads.
- Choose English (default), Romanian, French or German in the GUI or with `--lang`.
- Text-based pages are rendered with your installed Microsoft Edge, Google
  Chrome, Chromium or Brave to preserve selectable text and embedded fonts.
- Scanned/image-only pages are placed directly into the PDF at full quality
  when the source is a validated full-page image (original JPEG bytes, without
  recompression). If PyMuPDF cannot insert a format such as WebP, Pillow
  converts it losslessly to PNG and preserves transparency over a white page.
- Mixed documents (scans with a text layer, photo pages, tables, white text on
  dark images, etc.) are supported.

For component, concurrency, security, and persistence details, see
[ARCHITECTURE.md](ARCHITECTURE.md). Contribution and test instructions are in
[CONTRIBUTING.md](CONTRIBUTING.md). The [1.5.0 GUI archive](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/docs/archive/1.5.0/GUI_PROGRESS.md)
contains the GUI review, implementation progress, benchmarks and release checks.
The [1.3.0 review archive](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/docs/archive/1.3.0/PROGRESS.md) records the earlier project review.

## Windows installation without Python

On 64-bit Windows 10 or 11, get the Windows x64 ZIP and its `.zip.sha256` file
from [GitHub Releases](https://github.com/QuantumCheckmate/scribd-dwlder/releases/latest).
The executables are unsigned, so Windows may show an unknown-publisher warning.

1. In PowerShell, open the download folder and compare the hash with the first
   value in the checksum file. Use the filename of the ZIP you downloaded.
   For example, a 1.6.1 bundle uses these filenames. Proceed only if the hashes match.

   ```powershell
   (Get-FileHash -Algorithm SHA256 .\ScribdPDFDownloader-v1.6.1-Windows-x64.zip).Hash
   Get-Content .\ScribdPDFDownloader-v1.6.1-Windows-x64.zip.sha256
   ```

2. Extract the **entire ZIP** into a new folder. Keep `_internal` and all other
   bundled files beside `ScribdPDFDownloader.exe`. Python and its dependencies
   are included. Text and mixed pages still need a supported browser.
3. Double-click `ScribdPDFDownloader.exe` to open the GUI. For the CLI, open
   PowerShell in the folder containing the executables and run
   `.\ScribdDownloaderCLI.exe --help`.

Before upgrading, close the app and back up your [settings file](#settings-and-privacy).
Settings and browser profiles live outside the program folder. Keep the previous
installation and restore its settings copy before rolling back.

## Requirements for the Python version

- Python 3.10 or newer. The GUI also needs Tkinter. On Linux, install your
  distribution's Tcl/Tk package (often `python3-tk`). On Windows, enable
  `tcl/tk and IDLE` in the Python installer.
- The installation commands below install `curl_cffi`, `PyMuPDF`, `requests`,
  `urllib3` and `Pillow`.
- Install Microsoft Edge, Google Chrome, Chromium or Brave for text and HTML
  layout. Validated full-page scans can be saved without a browser.

From the source folder, install the package to use it from any directory.

```powershell
python -m pip install .
```

This installs the `scribd-downloader` console command. If you only want to run
from the checkout, use `python -m pip install -r requirements.txt` instead.

## Using the GUI

After installing the Python package, launch the GUI from a terminal.

```powershell
python -m scribd_dwlder.gui
```

From a source checkout, you can also use `python run.py`. On Windows,
double-click `Scribd Downloader.vbs` or use `pythonw run.py` to start without
a console. The launcher reports startup errors in a dialog when possible
and falls back to standard error when available.

The VBScript launcher starts with the `pythonw.exe` beside the first `python.exe`
on PATH, when available. If that environment is missing Python 3.10+, Tkinter,
or a required package, it checks `python` and `py -3` in the background. The
launcher checks that packages can be found. The app loads the download and PDF
libraries when you first use them. If a package is missing, the error dialog
identifies the interpreter and gives the matching `python -m pip` command.

### Download documents

1. Paste links into **Document links**, separated by spaces or newlines. Put
   each bare numeric ID on its own line. **Paste** appends clipboard text and
   **Load links…** appends a UTF-8 text file to the draft. Review the draft and
   choose **Add to queue** (`Ctrl+Enter`). The app skips duplicate document IDs
   even if their URLs differ. Existing duplicates in saved queues keep their settings.
   Adding links reports how many were added, how many duplicates were skipped
   and how many lines still need review. Lines without a recognized document
   stay in the box. Edit them or choose **Clear input** to discard the draft.
   A line containing a valid link is accepted even if it includes prose.
   The editor folds away after a successful addition if no lines need review.
   **Add links** reopens it with the same undo history. **Keep open** remembers
   your preference across launches.
2. Use **Change…** beside **Shared save folder** to set the destination.
   The initial folder is Downloads, then Documents if Downloads is missing,
   then your home folder. Use `Ctrl` or `Shift` while clicking to select several
   rows. **Set folder…** applies a folder to the selection and **Use shared**
   resets it.
   To choose the output file name, select one or more queued documents and
   use the **Set name…** menu (the app adds `.pdf`). Choose **Default name** or clear
   the name to use the document title. **Document** shows the chosen name,
   a readable part of the link or the document ID until the actual saved name
   is available. **Document ID** identifies the source separately from the
   queue number. **Destination** shows **Shared** or the last folder name.
   On compact displays, **ID** and **%** can stand for **Document ID** and
   **Progress**. Use **Details** for long names and paths.
3. **Download pending** starts all pending rows. With a draft, **Add links and download**
   adds the new documents and starts them **along with all pending rows**.
   The preview counts new, queued and duplicate documents and lines to review.
   If there are no new documents, **Add links and download** is disabled.
   **Download pending only** starts pending rows and keeps the draft for later.
   To download only specific items, select one or more
   queued, failed or cancelled rows and click **Download selected** (or
   right-click a single row and choose **Download this document**). Unselected
   items stay in the queue. By default two documents download at a time, each
   with its own status and progress in the queue, plus an overall progress bar.
   **Download selected** leaves the draft unchanged.
   **Batch processed** gives each document equal weight. It reaches 100% when
   the run is accounted for, including failures and cancellations. Check the
   saved count for successful PDFs. Active and waiting counts cover only this run.
4. Double-click a finished row to open its PDF, even while other documents
   download. **Open PDF** and **Open Folder** act on a single selected row.
   Double-clicking a failed or missing row opens **Details**. For a queued row,
   it opens the folder chooser while idle or **Details** during a download.
   Right-click a row to see the available commands.
   With the table focused, press **Shift+F10** or **Menu** for the same
   commands, including export and cancellation. **Enter** opens the saved PDF
   or performs the same action as a double-click. **F2** edits the output name
   and **Space** toggles the focused row. **Delete** removes selected rows
   from the queue. In the link editor,
   **Enter** inserts a line break and **Tab** or **Shift+Tab** leaves the field.
5. Select a single row and choose **Details** to inspect its full link, destination,
   status and any error. Copy the link or saved path, select **Show in folder**, or open the
   PDF. Details stays on that document as you select other rows. Press Escape to close.
   With several rows selected, the action bar shows eligible counts. For example,
   two saved files and three queued rows offer **Merge… (2)** and
   **Download selected (3)**.

### Recover failed or missing downloads

1. Double-click a failed row to read its last error. The saved queue retains
   the error across restarts.
   **Copy error message**, **Edit link…** and **Change folder…** apply to the document
   shown in Details. Correcting a link keeps its name and position. You can
   edit a failed row while other documents finish. Choose **Retry this item**
   once the queue is idle. Edits alone never start a download.
2. A **Missing** row retains the last saved path. Double-click it and choose
   **Choose existing PDF…** to link a moved file. The app checks that the file opens as
   a PDF without a password and updates the page count and size. Check the
   contents yourself before exporting or merging. When idle, **Download again**
   starts a new copy using the row's folder and name settings. Ordinary and
   selected downloads skip missing rows. Older versions may treat them as
   pending, so back up settings before rolling back.

If a document fails, other downloads continue. Each row shows its stage
and progress. Check **Details** for the full message. Errors also
appear in **Activity** and the batch summary. **Retry failed downloads** retries every
failed row. **Restart cancelled downloads** runs only cancelled rows. To retry a subset
of either group, select the rows and choose **Download selected**.

### Search and organize the queue

Press **Ctrl+F** to search the queue by title, document ID, filename or folder.
Use **Status** to show Failed, Cancelled, Active or Saved rows and check the
shown and total counts beside it. **Clear filters** returns to the full queue.
If a row stops matching, it leaves the selection and any open Details for it
closes. Selecting, downloading or merging visible rows follows queue order.
Queue-wide actions still include hidden rows. For example, **Download all pending**
includes pending rows outside the filter. To limit a download to visible rows,
select them and use **Download selected**.

In the row menu, **Move up**, **Move down** and **Move to top** prioritize
pending rows in the full queue. The relative order of the selected rows stays
the same. The name menu offers **Preview output names** for a selection, with
patterns such as `{index} - {title}` or `Document {id}`. Selected rows are
numbered from 1 in queue order. The title comes from the URL slug, falling
back to the document ID. Use `{{` and `}}` for literal braces. The preview
shows estimated names and duplicate destinations. Downloads reserve their paths
when saving and can add a number to avoid an existing file.

### Manage batches and transfer queues

During a download, you can paste or load more links and add them to the queue.
New rows are marked **Next batch** and can be renamed, redirected, or reordered.
The current run keeps its original rows, settings, and progress total. Enable
**Start next batch automatically** for a one-time start after a clean, unpaused
finish and any completion actions. With a failure, cancellation, pause at
completion or shutdown, the rows stay pending for a manual start.

When a batch starts, the window shows **Checking download folders** while the
app prepares its destinations. You can still browse the queue or add links for
the next batch. **Cancel all** stops launch and leaves the original queue states
intact. A folder the app already created can remain on disk.

Use **Queue transfer…** to export a JSON list of links, per-document folders
and filenames in queue order, including hidden rows. The file can contain
private links and paths. It omits the PDFs and download results. The import
preview skips duplicate IDs and shows proposed folders. Imported rows use
the shared folder unless you select **Use folders from the file**. Transfer
files can hold up to 10,000 rows and 4 MiB. If **Save queue between sessions** is on,
the resulting settings must also fit within 4 MiB. Start imported rows manually,
even when **Start next batch automatically** is on.

**Remove selected** affects just the selection. **Remove saved entries** clears all
saved rows and **Clear queue** removes every row. Saved files stay on disk.
Choose **Undo** beside Clear queue or press Ctrl+Z with the queue focused to
restore the most recent removal, including Delete. This also restores selection,
order and individual settings. If you re-added a link, both rows remain. Review
any duplicates before downloading. The next removal replaces Undo, and closing
the app discards it. Ctrl+Z inside the link editor still edits the draft.

**Pause queue** stops new documents from starting until you click **Resume**.
Documents already downloading finish normally. **Cancel all** requests a stop
for the whole batch. To stop individual documents, select them and choose
**Cancel selected** above the table or use the row menu. Its count includes
only jobs that can still be cancelled. A row shows **Cancelling…** until the
worker confirms the outcome. A PDF already saved when the request arrives
remains available. Other downloads continue after a selection-only cancellation.

The last batch summary stays below the progress meter for the current session.
Use **Open PDF**, **Show folders**, or **Review failures** to choose a saved PDF,
see how many PDFs went to each folder, or open Details for a failed document.
These choices are independent of the current queue selection. The batch dialog
is off by default and can be set to **Never**, **Errors only**, or **Always**.

### PDF actions

Choose **Download with PDF actions…** to configure all pending queue entries,
including any hidden by filters. Draft links stay in the editor. Review the
order and enter ranges for individual
PDFs. Leave a range blank to include a full PDF in a merge. Excluding a row
from these actions leaves it in the download batch. The app saves the full
PDFs first and keeps them. Choose new files for exports and merges.

By default, an invalid source or range stops the PDF actions. You can choose
to skip failures, but a destination conflict always stops the actions. A merge
still needs two usable inputs. **Cancel PDF actions** stops further output.
Files already saved remain available. Use the result window to open or reveal
the merge, or the last completed export if there is no merge. Activity lists
the other outputs and any failures.

To combine PDFs you already downloaded, select two or more
**Saved** rows and click **Merge…** (or **Merge selected PDFs…** in the row
menu) to review the source files. The review starts in queue order, lists skipped
rows with reasons and shows the bookmark name for each included PDF. Use
**Move up** and **Move down** to set the output order, then choose a destination
and click **Save merged PDF**. Each source keeps its existing table of contents
nested below its own bookmark.

To extract pages, select a single **Saved** row and choose **Extract pages…**
below the queue or in the row menu.
The preview shows the source filename, its actual page count and how many pages
will be exported. Enter a range such as `1-3,5,8-`, then choose a destination.
Open-ended ranges are inclusive. The export keeps the order and repetitions
you enter. If a parent bookmark is removed, retained child bookmarks move up.
For standalone exports and merges, choose a new filename if you want to keep
an existing destination. A successful save can replace it. The app protects
the source PDFs. Use **Open result** or **Show in folder** to find the
new PDF independently of the selected queue rows.

### Notifications and Activity

Choose **Play sound**, **Flash taskbar (Windows)**, and **Open folder when
finished** independently. On macOS and Linux, sound uses the system bell.
**Quiet** turns off all automatic completion alerts, folder opens and dialogs.
The old combined sound and flash setting enables both options on upgrade. A
folder opens automatically only if all saved PDFs went to a single destination
and the whole batch was never cancelled.

The queue expands with the window. **Activity** shows the latest event beside
its button. With the panel open, drag the message up or down to resize it, or
focus the button and use the arrow keys. The app remembers the panel size and
visibility. Filter by batch, errors or a single selected queue row.
**Follow latest** keeps the newest entry in view while you are at the bottom.
Scroll up to read older entries, or toggle the option back on to jump to the end.
Activity keeps up to 1,500 entries or 524,288 message characters per session.
Long traces may be shortened. **Copy log** and **Save log…** export all retained
entries with filters ignored. **Copy with partial masking** hides common links and paths
from the clipboard copy. Read it before sharing. Titles, standalone IDs,
unusual path formats, and sensitive details in error text can remain.

### Settings and privacy

The **Dark theme** checkbox is selected by default. Press **Space** or
**Enter** on it to switch themes, even during a download.

Use **Language** to switch between English, Română, Français and Deutsch.
Controls and queue labels update immediately. Existing worker messages can
remain in their original language. The app remembers your choice.

By default the GUI saves your preferences and queue on close. Queue changes
and document results also trigger a background save after a short delay.
Add draft links to the queue before closing if you want to keep them.
Closing during a download asks to cancel and waits for the final queue update.
After an interruption, the app restores the last saved outcomes. Start any
unfinished documents again from the beginning.

| Platform | Default GUI settings file |
| --- | --- |
| Windows | `%APPDATA%\ScribdPDFDownloader\settings.json` |
| macOS | `~/Library/Application Support/ScribdPDFDownloader/settings.json` |
| Linux | `~/.config/scribd-pdf-downloader/settings.json` or `$XDG_CONFIG_HOME/scribd-pdf-downloader/settings.json` if set |

Set `SCRIBD_CONFIG_PATH` to a file path to override the location. Settings
have a 4 MiB limit. The app keeps one previous copy as `settings.json.bak`
when the old file fits and the backup succeeds. If another instance has
changed the file, the app asks before overwriting it. Declining during close
keeps the window open.

In **Settings**, both clipboard suggestions and queue retention start enabled.

- Turn off **Suggest clipboard links at startup** to prevent automatic reads.
  **Use links** appends the suggested links to the draft. Bare IDs require
  explicit entry, paste or file import.
- Turn off **Save queue between sessions** to remove saved rows from settings and the backup
  on the next successful save. If the app reports a privacy save failure,
  history may still be on disk. Resolve the error and choose **Retry saving queue preference**
  when idle.
- **Clear saved queue and Activity…** also disables queue retention and clears Activity, the
  batch summary and queue undo. Your current queue and PDFs stay available.
  Exported queues, saved logs, external backups and temporary files can still
  contain document information.

### Download settings

Open **Settings** to adjust the next batch. Correct highlighted values before
starting. **Reset to saved** restores the three performance values from launch.

| Setting | GUI range | Balanced (default) | Low memory |
| --- | --- | --- | --- |
| Parallel documents | 1–8 | 2 | 1 |
| Workers per document | 1–32 | 8 | 4 |
| Pages per browser pass | 1–100 | 40 | 20 |

Settings shows the detected browser. Use **Browser path (optional)** to choose
an executable or **Reset to automatic** to clear the override. While idle,
**Test local rendering** prints a generated page with a temporary profile.

Open **Troubleshooting** inside Settings for request attempts (default 3),
request timeout (60 seconds), and render timeout (300 seconds per browser
pass). Attempts apply to each request target. **Retry failed** starts the
entire document again. Changes apply to the next batch, and **Restore defaults**
resets these three fields.

Enable **Keep temporary files** only when debugging. Temporary files can
include page content. By default, `DownloadOptions` limits each document to
5,000 pages, 512 MiB of response data and 1 GiB of temporary assets. Each
individual response is limited to 128 MiB. Allow extra space for the browser
profile, rendered pages, converted images and final PDF. The Python API lets
you adjust these limits.

## Using the command line

From the source folder, use `python -m scribd_dwlder`. After installing the
package, you can use `scribd-downloader` instead. With the Windows ZIP, use
`.\ScribdDownloaderCLI.exe` in the extracted program folder. The CLI uses its
own defaults, independent of your saved GUI preferences.

These PowerShell examples use sample links and numeric IDs. Substitute your
own public documents and destinations.

```powershell
# Check the version and display help in Romanian
python -m scribd_dwlder --version
python -m scribd_dwlder --lang ro --help

# Download a single document with a custom filename
python -m scribd_dwlder "https://www.scribd.com/doc/204300289/Title" -o ".\Books" --name "My Book"

# Use one folder for both documents
python -m scribd_dwlder 204300289 "https://ro.scribd.com/document/490121379/Title" -o ".\Books"

# Give the second document a separate folder and name both PDFs
python -m scribd_dwlder 204300289 490121379 -o ".\Books" `
    --dest "2=.\Favorites" --name "1=First Book" --name "2=Second Book"

# Keep the full PDF and export pages 1–3, 5 and 8 onward
python -m scribd_dwlder 204300289 -o ".\Books" --pages "1-3,5,8-"

# Merge the full PDFs in input order
python -m scribd_dwlder 204300289 490121379 -o ".\Books" --merge ".\Books\Combined.pdf"

# Export the first page of each document and merge the exports
python -m scribd_dwlder 204300289 490121379 --pages "1" --merge ".\First pages.pdf"
```

| Option | Effect |
| --- | --- |
| `-o`, `--output PATH` | Shared output folder. Defaults to Downloads, then Documents, then your home folder. |
| `--dest INDEX=PATH` | Override the folder for one input. Positions start at 1. Repeat for other inputs. |
| `--name INDEX=NAME` | Set a filename without `.pdf`. Repeat for other inputs. Omit the index for one document. An empty name such as `--name 2=` restores the document title. |
| `--parallel N` | Download up to N documents at once (default 2). |
| `--workers N` | Use N page and image download workers per document (default 8). |
| `--batch-size N` | Render N pages per browser pass (default 40). |
| `--browser PATH` | Choose the Edge, Chrome, Chromium or Brave executable. |
| `--keep-temp` | Keep temporary files for debugging. |
| `--quiet` | Suppress progress and routine logs. Results and errors still appear. |
| `-l`, `--lang CODE` | Choose `en` (default), `ro`, `fr` or `de` for this invocation. |

All three numeric performance options require positive integers.

### CLI exports, merges and exit codes

- `--pages RANGE` applies the same range to each successful download. It saves
  a separate file beside the original, named `<name> (pages).pdf` in English.
  Automatic exports avoid existing files and the merge destination by adding a
  number. Links and bookmarks point to retained pages. Repeated targets point
  to their first copy and links to omitted pages are dropped.
- `--merge FILE` requires at least two inputs and two successful PDFs. It merges
  in input order with a bookmark per document and nests existing bookmarks
  underneath. **A successful CLI merge can replace an existing destination.**
  Choose a path distinct from every input PDF.
- With both options, the CLI merges the page exports. An export error stops
  further exports and the merge. Files already saved remain available.

A failed download leaves the other downloads running. Unless cancelled, the
CLI can still export or merge the successful files. Check the results list
before using a merged PDF. A partial batch returns `1` even if the merge succeeds.

| Exit code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Download or PDF action failed, invalid `--dest` or `--name` specification, or too few merge inputs |
| `2` | Command syntax error, invalid option value caught by the parser or unexpected download error |
| `130` | Cancelled, including Ctrl+C during a download |

On a legacy Windows code page, terminal output replaces unsupported characters.
For complete localized messages and Unicode paths, use a UTF-8 terminal or set
`PYTHONIOENCODING=utf-8` before running the CLI.

Startup errors shown by the launcher/`run.py` can be localized by setting the
`SCRIBD_LANG` environment variable to `en`, `ro`, `fr` or `de` (default `en`).

## Development and testing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development dependencies, offline
checks, GUI and browser coverage, and package verification. Live compatibility
checks are separate and require documents you have the right to download.

## Troubleshooting

- **“A required package is missing” even after installation** – this usually
  means `pip` and the GUI resolved to different Python installations. Use
  `python -m pip install -r requirements.txt` with the intended interpreter,
  or copy the interpreter-specific command shown in the error dialog. The VBS
  launcher checks available interpreters and chooses one with a complete
  environment.
- **“Scribd returned a bot challenge page”** – wait before trying again.
- **Browser not found** – check the executable in **Settings** or the CLI
  `--browser` argument. A missing explicit path causes an error when rendering
  needs a browser. Clear it to resume automatic detection. The app checks
  `SCRIBD_BROWSER`, `CHROME_PATH` and `BROWSER_PATH` in that order before
  looking for Edge, Chrome, Chromium or Brave in platform-specific locations.
- **Private / removed document** – the tool only works with publicly viewable
  Scribd documents. Pages that Scribd itself shows as blurred previews are
  reproduced as Scribd provides them.
- **Some documents in a batch failed** – double-click a failed row to read its
  error. Use **Edit link…** or **Change folder…**, then **Retry this item**
  when idle. In the CLI, rerun just the failed inputs with corrected values.
- **Settings file exceeds 4 MiB** – back up the file and its `.bak` copy before
  accepting an overwrite. With the app closed, restore a readable backup or
  remove redundant whitespace from a copy of valid JSON before restoring it.
- **Output file name** – the document title is used by default. You can choose
  a custom name in the GUI with **Set name…** or in the CLI with `--name`
  (the `.pdf` extension is added automatically). Use **Default name** in the
  GUI or omit `--name` to go back to the title-based default. Names are made
  safe for Windows (invalid characters such as `\ / : * ? " < > |` become
  spaces). If a file with that name already exists (including from another
  document in the same batch), ` (2)`, ` (3)`, … is appended instead of
  overwriting it.
- **Saving on Linux/macOS** – download into a filesystem that supports hard links.
  Some external drives and network shares lack this feature. Save locally and
  copy the completed PDF to the drive in that case.

## License

Scribd PDF Downloader is distributed under the **GNU Affero General Public
License, version 3** ([AGPL-3.0-only](LICENSE)). Windows packages include the
application license and third-party runtime notices. Corresponding source is
published with every executable GitHub Release.

## Notes

Rendering uses a dedicated browser profile under
`%LOCALAPPDATA%\ScribdPDFDownloader\browser-profile` on Windows or the user
cache directory on macOS and Linux. When the profile is busy, a concurrent
render can use a temporary profile.

### Document completeness

The downloader checks consecutive page numbers and rejects conflicting page
records. A missing final page is detectable only when the source declares a
reliable page count.

Downloaded and inline raster images must decode successfully and contain at
most 64 million pixels each. If every available version of a required image
fails validation, the download stops.
