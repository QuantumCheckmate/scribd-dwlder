# Scribd PDF Downloader

[![Tests on main](https://github.com/QuantumCheckmate/scribd-dwlder/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/QuantumCheckmate/scribd-dwlder/actions/workflows/tests.yml?query=branch%3Amain)
[![Windows package on main](https://github.com/QuantumCheckmate/scribd-dwlder/actions/workflows/windows-release.yml/badge.svg?branch=main)](https://github.com/QuantumCheckmate/scribd-dwlder/actions/workflows/windows-release.yml?query=branch%3Amain)

A simple GUI (and command-line) tool that saves public Scribd documents as
high-quality PDF files, including several documents at once.

- Works with `https://www.scribd.com/doc/…`, `https://www.scribd.com/document/…`,
  `read` and `embeds` links, and locale links such as
  `https://ro.scribd.com/document/…`. Bare numeric document IDs are accepted.
- Downloads multiple documents simultaneously, all into one shared folder or
  with a separate folder for each document anywhere on the PC.
- Downloads the whole queue, selected items, or one item at a time; one folder
  (or file name) can be applied to several selected items at once.
- Merges selected finished PDFs into one bookmarked PDF and exports custom
  page ranges (GUI and CLI).
- Keeps the document title as the default PDF file name, with an optional
  custom output name for any document.
- Available in English (default), Romanian, French and German, with a language
  selector in the GUI and `--lang` in the command line.
- Text-based pages are rendered with your installed Microsoft Edge, Google
  Chrome, or Chromium, so text stays sharp and selectable and embedded fonts
  are preserved.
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

For the easiest installation on 64-bit Windows 10/11, download the latest
**ScribdPDFDownloader-v…-Windows-x64.zip** from
[GitHub Releases](https://github.com/QuantumCheckmate/scribd-dwlder/releases/latest).

1. Extract the **entire ZIP** to a permanent folder. Do not run the program from
   inside the ZIP, and keep `_internal` and the other bundled files beside
   `ScribdPDFDownloader.exe`.
2. Double-click **`ScribdPDFDownloader.exe`**. Python and its package
   dependencies are included; no `pip` installation is needed.
3. Optional: use **`ScribdDownloaderCLI.exe`** in that folder for the same
   command-line workflow described below.

Microsoft Edge, Google Chrome, Chromium, or Brave is still required for browser
rendering. The release is not commercially code-signed, so Windows may show an
unknown-publisher warning. Each release also publishes a detached `.sha256`
file; compare it with `Get-FileHash -Algorithm SHA256 <downloaded ZIP>` and
download only from the project's GitHub Releases page.

User settings and browser profiles remain in the normal per-user AppData
locations, not in the program folder. Updating or replacing the extracted
program does not remove them.

## Requirements for the Python version

- Python 3.10+ (tested with Python 3.12 on Windows), including Tkinter/Tcl-Tk
  for the GUI. On minimal Linux installations, install the distribution's
  `python3-tk` package; on Windows, enable `tcl/tk and IDLE` in the Python
  installer.
- [curl_cffi](https://pypi.org/project/curl-cffi/), [PyMuPDF](https://pypi.org/project/PyMuPDF/), `requests` and `Pillow`
- Microsoft Edge (normally preinstalled on Windows), Google Chrome, or Chromium
  for documents with a text layer or images that need HTML layout. Validated
  image-only documents do not need a browser.

Install the Python packages for a source checkout:

```powershell
python -m pip install -r requirements.txt
```

Alternatively, install the package and its `scribd-downloader` console command:

```powershell
python -m pip install .
```

For development, use `python -m pip install -e ".[dev]"` and the instructions in
[CONTRIBUTING.md](CONTRIBUTING.md).

## Using the GUI

Double-click **`Scribd Downloader.vbs`** (it launches the GUI without any
console window) or run:

```powershell
pythonw run.py
```

If you prefer to use `python run.py` from a terminal, that works too. Startup
errors are normally shown in a dialog; if a dialog cannot be created, the
launcher falls back to stderr where available. Missing Tkinter has specific
installation guidance, and the Windows launcher has a native error-dialog
fallback for `pythonw`.

The VBScript launcher starts with the `pythonw.exe` beside the first `python.exe`
on PATH, when available. If that environment is missing Python 3.10+, Tkinter,
or a required package, it checks `python` and `py -3` in the background. The
launcher checks that packages can be found. The app loads the download and PDF
libraries when you first use them. If a package is missing, the error dialog
identifies the interpreter and gives the matching `python -m pip` command.

1. Paste one or more Scribd links into **Document links** (one per line or
   separated by spaces). **Paste** reads links from your clipboard, and
   **Add to queue** (or `Ctrl+Enter`) puts them in the queue. Links that are
   already queued are skipped. Put each numeric ID on its own line.
   Adding links reports how many were added, how many duplicates were skipped
   and how many lines still need review. Lines without a recognized document
   stay in the box. Edit them or choose **Clear input** to discard the draft.
   A line containing a valid link is accepted even if it includes prose.
   The editor folds away after a successful addition if no lines need review.
   **Add links** reopens it with the same undo history. **Keep open** remembers
   your preference across launches. **Change…** stays beside the shared folder.
2. Choose a **Shared save folder** for the queue (defaults to your Downloads
   folder). Select a row and open the **Set folder…** menu to choose another
   destination. Choose **Use shared** in the same menu to reset it.
   `Ctrl`/`Shift`-click selects several queue items at once; with several items
   selected, **Set folder…** applies the same chosen folder to all of them and
   **Use shared** resets all of them at once.
   To choose the output file name, select one or more queued documents and
   use the **Set name…** menu (the app adds `.pdf`). Choose **Default name** or clear
   the name to use the document title. **Document** shows the chosen name,
   a readable part of the link or the document ID until the actual saved name
   is available. **Document ID** identifies the source separately from the
   queue number. **Destination** shows **Shared** or the last folder name.
   On compact displays, **ID** and **%** can stand for **Document ID** and
   **Progress**. Use **Details** for long names and paths.
3. **Download queued** starts pending items. Paste a link and choose
   **Add & download** to include new documents in one step. The preview shows
   new, queued, duplicate and unmatched counts. A draft with no new documents
   disables that action. **Download queued only** keeps the draft for later.
   To download only specific items, select one or more
   queued, failed or cancelled rows and click **Download Selected** (or
   right-click a single row and choose **Download this document**). Unselected
   items stay in the queue. Up to two documents download at the same time, each
   with its own status and progress in the queue, plus an overall progress bar.
   **Download Selected** leaves the draft unchanged.
   **Batch processed** gives each document equal weight. It reaches 100% when
   the run is accounted for, including failures and cancellations. Check the
   saved count for successful PDFs. Active and waiting counts cover only this run.
4. Double-click a finished item to open its PDF, or use **Open PDF** /
   **Open Folder** for the selected item. Double-click a failed row for Details
   or a waiting row for its folder. Right-click any queue row for a
   menu with download, folder, name and remove actions.
   With the table focused, press **Shift+F10** or **Menu** for the same
   commands, including export and cancellation. **Enter** opens the saved PDF
   or performs the same action as a double-click. **F2** edits the output name
   and **Space** toggles the focused row. **Delete** removes selected rows
   from the queue. In the link editor,
   **Enter** inserts a line break and **Tab** or **Shift+Tab** leaves the field.
5. Select a single row and choose **Details** to inspect its full link, destination,
   status and any error. Copy the link or saved path, reveal the file or open the
   PDF. Details stays on that document as you select other rows. Press Escape to close.
   With several rows selected, the action bar shows eligible counts. For example,
   two saved files and three queued rows offer **Merge… (2)** and **Download Selected (3)**.
   Select just one row to open a file or folder.
6. Double-click a failed row to read its last error, even after restarting.
   **Copy error**, **Edit link** and **Change folder** apply to the document
   shown in Details. Correcting a link keeps its name and position. You can
   edit a failed row while other documents finish. Choose **Retry this item**
   once the queue is idle. Edits alone never start a download.
7. A **Missing** row retains the last saved path. Double-click it and choose
   **Locate PDF…** to link a moved file. The app checks that the file opens as
   a PDF without a password and updates the page count and size. Check the
   contents yourself before exporting or merging. When idle, **Download again**
   starts a new copy using the row's folder and name settings. Ordinary and
   selected downloads skip missing rows. Older versions may treat them as
   pending, so back up settings before rolling back.

Each row updates as soon as its document finishes. You can open a saved PDF
with **Open PDF** or by double-clicking its row while other downloads continue.
If one document fails (for example a removed or mistyped link), the other
documents continue. **Status** shows short stages and outcomes alongside each
percentage. Open **Details** to see the full worker message. Errors also appear
in **Activity** and the end-of-batch summary. Select failed or
cancelled rows and click **Download Selected** to retry those items.
**Retry failed** runs all failures in the queue and leaves cancellations alone.
**Restart cancelled** runs only cancelled rows. Each button shows its count.
Press **Ctrl+F** to search the queue by title, document ID, filename or folder.
Use **Status** to show Failed, Cancelled, Active or Saved rows and check the
shown and total counts beside it. **Clear filters** returns to the full queue.
If a row stops matching, it leaves the selection and any open Details for it
closes. Selecting, downloading or merging visible rows follows queue order.
While filters are on, the queue-wide buttons are labeled explicitly and still
include hidden rows. To open a saved PDF from the table, select a visible row.
In the row menu, **Move up**, **Move down** and **Move to top** prioritize
pending rows in the full queue. The relative order of the selected rows stays
the same. The name menu offers **Preview output names** for a selection, with
patterns such as `{index} - {title}` or `Document {id}`. The preview shows
estimated names and duplicate destinations. Downloads still reserve their paths
when saving and can add a number to avoid an existing file.
During a download, you can paste or load more links and add them to the queue.
New rows are marked **Next batch** and can be renamed, redirected, or reordered.
The current run keeps its original rows, settings, and progress total. Enable
**Start next batch automatically** for a one-time start after a clean, unpaused
finish and any completion actions. With a failure, cancellation, pause at
completion or shutdown, the rows stay pending for a manual start.

When a batch starts, the window shows **Checking download folders** while the
app prepares its destinations. You can still browse the queue or add links for
the next batch. **Cancel** stops launch and leaves the original queue states
intact. A folder the app already created can remain on disk.

Use **Queue transfer…** to export links, per-document folders and filenames in
queue order, including rows hidden by search or filters. A transfer file can
contain private links and paths. The import preview skips duplicate document
IDs and shows proposed folders before anything is added. The new rows use the
shared folder unless you explicitly accept the imported folders. Transfer files
can hold up to 10,000 rows and 4 MiB. Imported rows always need a manual start.

**Remove selected** affects just the selection. **Remove finished** clears all
saved rows and **Clear queue** removes every row. Saved files stay on disk.
Choose **Undo** beside Clear queue or press Ctrl+Z with the queue focused to
restore the most recent removal, including Delete. This also restores selection,
order and individual settings. If you re-added a link, both rows remain. Review
any duplicates before downloading. The next removal replaces Undo, and closing
the app discards it. Ctrl+Z inside the link editor still edits the draft.
For a mistyped link, open the failed row and choose **Edit link**.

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

Choose **Download with PDF actions…** to configure the queued documents. Draft
links stay in the editor. Review the order, enter ranges for individual PDFs,
and optionally merge the exports and any included full PDFs. The app saves
the full downloads first and keeps those originals. Confirmed targets must be
new PDF files. If a source or range is invalid, the default stops the PDF
actions. You can explicitly choose to skip failures. A merge still needs two
usable inputs. **Cancel PDF actions** stops before further output is published.
Any files already published remain available. The result window opens or
reveals the merge, or the last completed export if there is no merge. Activity
lists the other outputs and any failures.

Choose **Play sound**, **Flash taskbar (Windows)**, and **Open folder when
finished** independently. On macOS and Linux, sound uses the system bell.
**Quiet** turns off all automatic completion alerts, folder opens and dialogs.
The old combined sound and flash setting enables both options on upgrade. A
folder opens automatically only if all saved PDFs went to a single destination
and the whole batch was never cancelled.

Open **Activity** to filter by batch, errors, or a single selected queue row.
**Follow latest** keeps the newest entry in view while you are at the bottom.
Scroll up to read older entries, or toggle the option back on to jump to the end.
Activity is session-only and keeps up to 1,500 entries or 512 Ki characters.
Long traces may be shortened. **Copy log** and **Save log…** export all retained
entries with filters ignored. **Copy redacted** removes common links and paths
from the clipboard copy. Read it before sharing. Titles, standalone IDs,
unusual path formats, and sensitive details in error text can remain.

The **Dark theme** checkbox is selected by default. Press **Space** or
**Enter** on it to switch themes, even during a download.

Use the **Language** selector in the top-right corner to switch between
English, Română, Français and Deutsch at any time. Controls and new status
messages use the selected language. Existing Activity history remains in the
language used when each message was generated, so switching during a run can
produce a mixed-language log. English is the default.

Your preferences and queue are saved when you close the window and restored
the next time you launch the app. Queue edits and item outcomes also trigger a
background save after a short delay. On Windows the settings file is
`%APPDATA%\ScribdPDFDownloader\settings.json`. `SCRIBD_CONFIG_PATH` can override it.

In **Settings**, turn off **Suggest clipboard links at startup** to prevent
automatic clipboard reads. The suggestion shows where the links came from and
waits for **Use links**. Bare numeric IDs require an explicit paste or entry.
Turn off **Remember queue** to exclude it from settings and remove saved queue
records after any pending write finishes. **Clear history…** also clears this
session’s Activity, prior batch summary and queue undo. The current queue and
PDFs stay available. The backup also omits queue records after a privacy save.
Manually saved logs, external backups and temporary debugging files are
separate and may still contain document information.
Active downloads are cancelled before shutdown. On restart, saved queue entries
retain completed outcomes. In-progress work is available to start again from
the beginning. An abrupt interruption can lose changes after the latest save.
If settings cannot be written, the application reports the error instead of
closing silently with unsaved queue changes. The previous file is retained as
`settings.json.bak` when the previous file fits the 4 MiB limit and the backup succeeds.
If another running instance changed the settings since they
were loaded, the application asks before overwriting those newer changes.

Click **Load links…** to import Scribd links from a `.txt` file into the
**Document links** box (you can then review or edit them before clicking
**Add to queue**). Use **Settings** in the header to change how
downloads run: **Parallel documents** (default 2), **Workers per document**
(default 8), and **Pages per browser pass** (default 40). Choose **Balanced**
for 2/8/40, **Low memory** for 1/4/20, or **Reset to saved** to undo changes
since launch. Lower settings can take longer to finish. Invalid values are
marked beside their fields. Valid edits apply to the next batch and are saved.
Settings shows the detected browser path. Use **Reset to automatic** to clear
a custom path. **Test local rendering** uses a generated page and a temporary
profile. No browser is needed for validated image-only documents.

Open **Troubleshooting** inside Settings for request attempts (default 3),
request timeout (60 seconds), and render timeout (300 seconds per browser
pass). Attempts apply to each request target. **Retry failed** starts the
entire document again. Changes apply to the next batch, and **Restore defaults**
resets these three fields.

Use **Keep temporary files** for debugging. The core API limits each document to 5,000 pages,
512 MiB of downloaded response data, and 1 GiB of temporary assets by default;
`DownloadOptions` can adjust these limits for unusually large authorized
documents. The temporary budget covers the working folder. Chromium output and
converted images are checked after creation, so allow additional free space for
these files, the browser profile, and the destination PDF. Existing GUI settings
retain their saved batch size. Try 20 pages per pass on memory-constrained PCs.

Progress, page counts and errors are shown in the Activity panel.

Finished PDFs can be combined and trimmed from the queue: select two or more
**Done** rows and click **Merge…** (or **Merge selected PDFs…** in the row
menu) to review the source files. The review starts in queue order, lists skipped
rows with reasons and shows the bookmark name for each included PDF. Use
**Move up** and **Move down** to set the output order, then choose a destination
and click **Save merged PDF**. Each source keeps its existing table of contents
nested below its own bookmark. Select a single
**Done** row and choose **Export pages…** below the queue or in the row menu.
The preview shows the source filename, its actual page count and how many pages
will be exported. Enter a range such as `1-3,5,8-`, then choose a destination.
Open-ended ranges are inclusive. The export keeps the order and repetitions
you enter. After either operation, use **Open result** or **Reveal result** to
find the new PDF independently of the selected queue rows.

## Using the command line

The examples use the source-tree module command. After `python -m pip install .`,
replace `python -m scribd_dwlder` with `scribd-downloader` if desired. With the
Windows package, use `.\ScribdDownloaderCLI.exe` from the extracted folder in
place of `python -m scribd_dwlder`.

```powershell
# one document
python -m scribd_dwlder "https://www.scribd.com/doc/204300289/Title"

# choose an output folder
python -m scribd_dwlder "https://ro.scribd.com/document/490121379/Title" -o "D:\Books"

# several documents at once, all into one folder
python -m scribd_dwlder "URL1" "URL2" "URL3" -o "D:\Books"

# different folders per document (INDEX is the 1-based URL position)
python -m scribd_dwlder "URL1" "URL2" "URL3" -o "D:\Books" `
    --dest 2="D:\Favorites" --dest 3="E:\Archive"

# custom output file name for one document
python -m scribd_dwlder "URL1" -o "D:\Books" --name "My Book"

# custom names in a batch
python -m scribd_dwlder "URL1" "URL2" -o "D:\Books" `
    --name 1="First Book" --name 2="Second Book"

# export only pages 1-3, 5 and 8 onward to a new "(pages)" PDF
python -m scribd_dwlder "URL1" -o "D:\Books" --pages "1-3,5,8-"

# merge the downloaded PDFs into one file (in URL order)
python -m scribd_dwlder "URL1" "URL2" "URL3" -o "D:\Books" `
    --merge "D:\Books\Combined.pdf"

# interface language (en = English, ro = Romanian, fr = French, de = German)
python -m scribd_dwlder --lang ro "URL1" -o "D:\Books"

# options and version
python -m scribd_dwlder --help
python -m scribd_dwlder --version
```

With several URLs, documents download simultaneously — two at a time by
default (`--parallel N` changes this). `-o/--output` is the shared folder;
`--dest INDEX=PATH` (repeatable) gives the URL at position `INDEX` its own
folder. `--name INDEX=NAME` (repeatable) sets that URL's output PDF file name
(without `.pdf`); with a single URL you can omit the index and just write
`--name "My Book"`. Without `--name`, the Scribd document title is used, and
passing an empty name such as `--name 2=` also selects the default title. A
single URL without `--dest` works the same as before. Bare numeric Scribd
document ids are accepted too. A failure on one document does not stop the
rest; the final results list shows which succeeded and why any failed.

Other useful options: `--lang {en,ro,fr,de}` (interface language, default `en`;
short form `-l`), `--browser PATH` (choose Edge/Chrome/Chromium explicitly),
`--workers N` (concurrent page/image downloads per document, default 8),
`--batch-size N` (pages per browser render pass, default 40), `--keep-temp`
(keep temporary files for debugging), `--quiet`. Numeric worker, parallelism,
and batch-size options must be positive integers.

Exit statuses are `0` for success, `1` for a download or post-action failure,
`2` for an unexpected error or argument error (argparse may also use `2` for
usage errors), and `130` for cancellation.

Optional post-download actions: `--pages "RANGE"` also exports the selected
pages of every downloaded document as a new `<name> (pages).pdf` file next to
the original (`1-3,5,8-` means pages 1–3, page 5 and page 8 to the end);
`--merge FILE` merges the downloaded PDFs in URL order into `FILE`, adding a
bookmark per document and nesting each source PDF's existing table of contents.
At least two successful PDFs are required, and a known one-URL merge is
rejected before downloading. A successful merge can replace an existing file at the requested path.
The requested path must be distinct from every input PDF. Automatic page exports
avoid existing files and the merge path by adding a numeric suffix. Original downloaded PDFs are kept. If both actions are given, the
page-range exports are merged. Exports remap internal links and bookmarks to
retained pages. A repeated target points to its first copy. Links to omitted
pages are dropped.

On a legacy Windows code page, terminal output replaces unsupported characters.
For complete localized messages and Unicode paths, use a UTF-8 terminal or set
`PYTHONIOENCODING=utf-8` before running the CLI.

Startup errors shown by the launcher/`run.py` can be localized by setting the
`SCRIBD_LANG` environment variable to `en`, `ro`, `fr` or `de` (default `en`).

## Development and testing

Install development dependencies and run the deterministic, network-free test
suite and basic lint checks:

```powershell
python -m pip install -e ".[dev]"
python -m pytest
python -m ruff check .
```

CI runs the same checks on Windows and Ubuntu with Python 3.10 and 3.12, adds
macOS and newer-Python smoke jobs, and reports branch coverage. Use
`python packaging/check_distributions.py` to validate the wheel and extracted
sdist. `python -m pytest tests/test_browser_integration.py` exercises a real
local Chromium browser without network access when one is installed. Live Scribd
compatibility remains a separate manual integration test with documents you
have the right to download; see [CONTRIBUTING.md](CONTRIBUTING.md).

## Troubleshooting

- **“A required package is missing” even after installation** – this usually
  means `pip` and the GUI resolved to different Python installations. Use
  `python -m pip install -r requirements.txt` with the intended interpreter,
  or copy the interpreter-specific command shown in the error dialog. The VBS
  launcher checks available interpreters and chooses one with a complete
  environment.
- **"Scribd returned a bot challenge page"** – wait a moment and try again;
  Scribd occasionally rate-limits requests.
- **Browser not found** – install Edge or Chrome, or set the
  `SCRIBD_BROWSER` environment variable to the full path of
  `msedge.exe` / `chrome.exe` (or pass `--browser`).
- **Private / removed document** – the tool only works with publicly viewable
  Scribd documents. Pages that Scribd itself shows as blurred previews are
  reproduced as Scribd provides them.
- **Some documents in a batch failed** – the other documents still finish.
  Failed rows stay in the queue with their error shown in the Activity panel
  (CLI: listed at the end of the results). Fix the folder and select the failed
  rows and click **Download Selected** or use **Retry failed** for all failures.
  For a mistyped link, remove the row and add the corrected link
  (CLI: rerun with the corrected links).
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

- Rendering reuses a browser profile under
  `%LOCALAPPDATA%\ScribdPDFDownloader\` (Linux/macOS: user cache directory), so
  repeated downloads are fast. It contains no personal browsing data.
- Only download documents you have the right to save.

### Document completeness

The downloader checks consecutive page numbers and rejects conflicting page records. A missing final page is detectable only when the source declares a reliable page count.

Downloaded and inline raster images must decode successfully and contain at most 64 million pixels each. A required image that fails validation after the available alternatives stops the document.

If an older Windows queue file exceeds 4 MiB, copy it and its .bak file to a safe location before accepting any overwrite. Recover from a readable backup or remove redundant whitespace from a copy of valid JSON before restoring it with the application closed.

## Queue and export behavior

The queue expands to fill the window. **Activity** shows the latest event
beside its button. Open it and drag the message up or down to resize the log,
or use the arrow keys with the button focused. The app remembers its size and
visibility. Transfer controls stay in place while the workspace scrolls.
Adding another URL for the same document ID skips the new
entry. Existing duplicate rows in saved queues retain their individual settings.
When exporting pages, retained child bookmarks move up if a parent was removed.

Language changes refresh controls, queue labels and GUI messages stored with
translation keys. Text already received from a worker stays in its original
language. The next launch restores the saved language. Closing during work waits
for the final queue update. Declining a settings overwrite leaves the window open.
