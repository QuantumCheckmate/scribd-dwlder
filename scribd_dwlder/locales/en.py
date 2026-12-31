"""English (default) translation catalog."""

TRANSLATIONS = {
    "help.reader.body": "Use Topics to choose a page and Related topics to follow a link. Tab to the text and use the arrow keys or Page Up and Page Down to scroll. Close or Escape returns to the previous control when it is still available. Hide help folds the explanation inside a dialog.",
    "help.editors.body": "In the filename or link editor, OK accepts the typed value and Cancel discards the edit. Changing a failed link leaves the row failed until you retry it.",
    "help.outcome.body": "After a batch, Open PDF lists the saved files. Show folders lists their destinations. Review failures opens Details for the chosen failed row. Resume allows waiting downloads to start again.",
    "help.privacy.body": "Clear saved history removes saved queue history after confirmation and a successful save. If turning off queue saving could not be saved, retry the privacy save; this leaves the current session intact.",
    "help.transfer.body": "Export writes the whole queue, including rows hidden by filters, to a JSON file with links, names and folder overrides. Import opens a review. Add to queue accepts the new rows and Cancel leaves the queue unchanged.",
    "gui.dialog_ok": "OK",
    "cli.positive_integer": "Expected a positive integer, got {value}.",
    "help.tip.pending": "Includes all pending entries. Leaves the links in the editor in place.",
    "help.tip.pdf": "Review page ranges and merge order before starting the pending downloads.",
    "help.tip.masking": "Common links and paths are masked. Check the copied text before sharing.",
    "help.tip.workers": "Performance settings apply to the next batch.",
    "help.hide": "Hide help",
    "help.transfer.title": "Queue transfer",
    "help.f1": "F1 opens Help for the focused control or panel. In a review dialog, F1 shows help inside that dialog.",
    "help.reference.body": "Choose a screen or task under Related topics. Each page explains the controls you can use there.",
    "help.controls": "Controls on this screen",
    "help.reference.title": "Controls and shortcuts",
    "help.interface.title": "Interface and links",
    "help.interface.body": "Language and theme change the interface. Settings expands preferences. Use Add links to open or fold the editor. Keep open prevents it from folding after you add links. Paste reads the clipboard on demand. Load links reads a text file. Clear input clears the draft only. Use links appends the startup suggestion. Dismiss leaves the draft unchanged.",
    "help.names.title": "Folders and names",
    "help.names.body": "The shared folder applies to rows without an override. Select rows to set or reset their folder or name. Preview output names checks a pattern before applying it. The preview is an estimate because an existing filename can require a numbered suffix.",
    "help.actions.title": "Queue actions help",
    "help.actions.body": "Search matches title, ID, filename or folder. Status filters the view and Clear filters shows every row. The table shows each document, destination, status and progress. Right-click or use the keyboard menu to see row actions. Retry failed downloads and Restart cancelled downloads work across the queue. Remove selected acts on the selection. Remove saved entries and Clear queue can include hidden rows. Undo restores the last removal.",
    "help.runs.title": "Download controls",
    "help.runs.body": "The main button changes with the draft. Download pending leaves draft text in place. Download selected accepts eligible pending, failed and cancelled rows. Pause holds new starts. Cancel selected requests a stop for those running or assigned rows. Cancel all stops the batch. The progress meter and summary describe the batch, including saved PDFs, folders and failures.",
    "help.review.title": "PDF review and results",
    "help.review.body": "Use the range field to preview a page count and choose a destination. Merge review lists usable inputs, skipped rows and bookmarks. Move up and Move down set the order. The after-download review adds per-source inclusion, ranges, outputs, a merge path and a stop or skip policy. Open result opens the created PDF and Show in folder opens its location. Close leaves the completed file in place.",
    "help.activity.title": "Activity and notifications",
    "help.activity.body": "Expand Activity for the log and its filters. Drag the preview or use arrow keys on the Activity button to resize the panel. Filter by batch, errors or a single selected row. Follow latest returns to the end. Completion settings control sound, Windows taskbar flash, folder opening and summary dialogs. Quiet turns all of those off.",
    "help.settings.title": "Settings and troubleshooting",
    "help.settings.body": "Parallel documents controls simultaneous documents. Page workers set the number of parallel page and asset requests per document. Pages per browser pass changes the rendering batch size. Balanced and Low memory set presets. Reset to saved restores the three values from launch. The browser chooser overrides detection. Reset to automatic clears the override. Test local rendering checks the detected browser with an offline fixture. Troubleshooting controls temporary files, request attempts and the download and render time limits. Restore defaults resets these troubleshooting values.",
    "help.keys.title": "Keyboard shortcuts",
    "help.keys.body": "Tab and Shift+Tab move between controls. Space activates buttons and toggles checkboxes. Ctrl+Enter adds links. Ctrl+F searches the queue (Command+F on macOS). In the table, use arrows to move, Space to toggle selection, Enter to activate, F2 to name, Delete to remove, and Ctrl+Z to undo. Shift+F10 or Menu opens the row menu. In PDF Actions, Alt+Up and Alt+Down reorder sources. Escape closes dialogs. In the search field, it clears both the search and the status filter.",
    "help.system.title": "System dialogs",
    "help.system.body": "System-provided file, folder and confirmation controls can follow the operating system language. Startup errors may use the launcher language. Help works offline and does not change your files or settings.",
    "help.related": "Related topics",
    "help.downloads.title": "Download documents",
    "help.downloads.start": "Paste or load one link per line. Add to queue lets you review before downloading. Add links and download starts the new links and existing pending entries. Download pending leaves the editor as it is.",
    "help.downloads.folder": "Set the shared save folder before starting, or use the selection’s folder menu to give individual documents their own destination. Set or reset names from the name menu. Check Details if the file is missing.",
    "help.queue.title": "Manage the queue",
    "help.queue.scope": "Search or filter to narrow the table. Download selected acts on visible eligible selected rows. Queue-wide actions include eligible hidden rows. Move pending entries to change their priority in the full queue.",
    "help.queue.batch": "Pause holds new starts while active downloads continue. Cancel all requests a stop for the batch. Add links during a run for the next batch. Automatic start applies once after a successful finish without a pause at completion. Imported rows always need a manual start.",
    "help.queue.organize": "Queue transfer saves links, names and folders, including hidden rows. Review duplicates and opt in if you trust the folders in the imported file. Use the name preview to review patterns like {index} - {title}. Cleanup keeps saved PDFs. Undo restores the last removal while the app stays open.",
    "help.recovery.title": "Recover a download",
    "help.recovery.steps": "Open Details for the last error, link and save path. Edit the link or change the folder before retrying. For a missing file, select the PDF on disk to reconnect it or download a new copy. Use Show in folder to find the saved file.",
    "help.pdf.title": "Extract pages or merge PDFs",
    "help.pdf.saved": "Select a saved row and enter 1-3,5,8- to extract pages 1 to 3, page 5, and page 8 through the end in that order. Save the result to a new PDF. To merge saved PDFs, select at least two and review their order and destination.",
    "help.pdf.batch": "Download with PDF actions starts pending entries and keeps draft links in the editor. Full originals are saved and kept. A blank range uses the full PDF in the merge. Excluded rows still download. A destination conflict stops the actions.",
    "help.label": "Help",
    "help.topics": "Topics",
    "help.home.title": "Getting started",
    "help.home": "Paste a Scribd link in Document links and choose where to save the PDF. Add links to the queue to review them first, or add links and download to start immediately. Double-click a saved row to open its PDF.",
    "gui.activity_export_help": "Copy and save use all retained entries. Partial masking hides common links and paths. Titles, IDs and sensitive error details may remain.",
    "gui.cleanup_before": "Saved PDFs stay on disk.",
    "gui.stage_help": "Starts once after a successful, unpaused batch. Start imported entries manually.",
    "gui.pause_help": "Pause holds new downloads. Active downloads continue.",
    "gui.start_scope_filtered": "Queue-wide actions include eligible entries hidden by filters.",
    "gui.start_scope_draft": "Add links and download starts new links and pending documents. Pending only leaves the new links in the input box.",
    "gui.start_blocked_busy": "Wait for the current operation to finish.",
    "gui.start_blocked_draft": "Edit or clear the input to start from it. You can also download pending documents separately when available.",
    "gui.start_blocked_empty": "Add a Scribd link or select a pending, failed or cancelled entry.",
    "gui.start_blocked_selection": "To download a selection, choose a pending, failed or cancelled entry.",
    "gui.transfer_error_settings_target": "Choose a different export file. This destination is reserved for application settings.",
    "gui.transfer_error_settings_size": "Importing these rows would exceed the settings file limit. No rows were added.",
    "gui.queue_privacy_pending": "Queue privacy change is waiting to be saved.",
    "gui.queue_privacy_conflict": "Settings changed in another instance. Previously saved queue history may still be on disk.",
    "gui.queue_privacy_failed": "Could not save the queue privacy change. Previously saved queue history may still be on disk.",
    "gui.queue_privacy_retry": "Retry saving queue preference",
    "gui.d07.button": "Download with PDF actions…",
    "gui.d07.cancel_button": "Cancel PDF actions",
    "gui.d07.queue_changed": "The queue changed. Review PDF actions again.",
    "gui.d07.running": "Running PDF actions…",
    "gui.d07.cancelling": "Cancelling PDF actions…",
    "gui.d07.cancelled": "PDF actions cancelled. Published PDFs were kept.",
    "gui.d07.finished": "PDF actions complete.",
    "gui.d07.finished_errors": "PDF actions ended with errors. See Activity for details.",
    "gui.d07.error": "PDF actions failed: {error}",
    "gui.d07.source_failure": "PDF action for source {position}: {error}",
    "gui.d07.output": "Created PDF: {path}",
    "gui.d07.worker_busy": "PDF actions could not start because another PDF operation is active.",
    "gui.d07.title": "PDF actions after download",
    "gui.d07.disclaimer": "Only pending queue entries will download, including any hidden by filters. Links in the editor stay there. Full originals are saved and kept. Excluding a row affects only PDF actions.",
    "gui.d07.action_column": "PDF action",
    "gui.d07.target_column": "New PDF file",
    "gui.d07.source_options": "Selected source",
    "gui.d07.include": "Include in PDF actions",
    "gui.d07.range": "Page range",
    "gui.d07.range_hint": "Enter 1-3,5,8- to extract those pages into a new PDF. A blank range uses the full PDF if you merge. Page counts are checked after download.",
    "gui.d07.export_target": "Extract to new PDF",
    "gui.d07.merge": "Merge included PDFs in the order shown",
    "gui.d07.merge_target": "Merge into",
    "gui.d07.policy": "If a source or export fails",
    "gui.d07.policy_stop": "Stop PDF actions (default)",
    "gui.d07.policy_skip": "Skip the failed item and continue with the rest",
    "gui.d07.policy_hint": "A merge still needs at least two usable PDFs. Target conflicts always stop the actions. Files already saved are kept if you cancel or an action fails.",
    "gui.d07.confirm": "Start downloads",
    "gui.d07.export_range": "Extract {range}",
    "gui.d07.choose_target": "Choose a destination…",
    "gui.d07.use_original": "Merge full PDF",
    "gui.d07.no_row_action": "No action",
    "gui.d07.excluded": "Excluded",
    "gui.d07.target_required": "Choose an absolute .pdf path for {label}.",
    "gui.d07.target_conflict": "This destination overlaps a source or another output: {path}",
    "gui.d07.invalid_range": "Enter a valid page range for {label}, such as 1-3,5,8-.",
    "gui.d07.no_action": "Enter a range to export or enable merging.",
    "gui.d07.review_ready": "Review the order and destinations before confirming. The files will be checked after download.",
    "gui.d07.result_target_exists": "The destination already exists: {path}",
    "gui.d07.result_target_overlap": "The destination {path} conflicts with the reserved path {reserved}.",
    "gui.undo_cleanup": "Undo ({count})",
    "gui.cleanup_hint": "Removed {count} from the queue. PDFs are unchanged. Undo with Ctrl+Z in the queue.",
    "gui.undo_restored": "Restored {count} to the queue.",
    "gui.undo_duplicates": "Restored {count}. Duplicate links kept. Review before downloading.",
    "gui.status_missing": "Missing",
    "gui.locate_pdf": "Choose existing PDF…",
    "gui.download_again": "Download again",
    "gui.locate_hint": "The saved PDF is missing. Locate it on disk or download it again.",
    "gui.checking_pdf": "Checking PDF…",
    "gui.located_pdf": "Located PDF · {path}",
    "gui.invalid_pdf": "Choose a readable .pdf file with at least one page and no password.",
    "gui.source_missing": "The source PDF disappeared. Open Details to locate it or download it again.\n{path}",
    "gui.copy_failure": "Copy error message",
    "gui.edit_link": "Edit link…",
    "gui.repair_folder": "Change folder…",
    "gui.retry_one": "Retry this item",
    "gui.repair_duplicate": "Document {id} is already in the queue.",
    "gui.retry_hint": "Edits apply to the next attempt. Retry when the queue is idle.",
    "gui.last_error": "Last error · {reason}",
    "gui.repair_prompt": "Scribd link or numeric ID",
    "gui.stage_pages": "Page data",
    "gui.stage_fonts": "Fonts",
    "gui.stage_images": "Images",
    "gui.stage_render": "Rendering",
    "gui.stage_build": "Building PDF",
    "gui.stage_save": "Saving",
    "gui.details": "Details",
    "gui.copy_link": "Copy link",
    "gui.copy_path": "Copy path",
    "gui.reveal": "Show in folder",
    "gui.close_details": "Close",
    "gui.copy_error": "Could not copy to clipboard. {error}",
    "gui.file_stats": "Pages: {pages} · {size:.2f} MiB",
    "gui.selected_count": "Selected ({count})",
    "gui.merge_short": "Merge…",
    "gui.merge_checking": "Checking the selected PDFs…",
    "gui.merge_order_hint": "Review the order and bookmarks before saving.",
    "gui.merge_source": "Source PDF",
    "gui.merge_bookmark": "Bookmark name",
    "gui.merge_skipped": "Skipped rows ({count})",
    "gui.merge_skip_reason": "Reason",
    "gui.merge_skip_missing": "File missing",
    "gui.merge_skip_unsaved": "No saved PDF",
    "gui.merge_skip_duplicate": "Already listed",
    "gui.merge_skip_invalid": "PDF cannot be read",
    "gui.merge_move_up": "Move up",
    "gui.merge_move_down": "Move down",
    "gui.merge_destination": "Destination: {path}",
    "gui.merge_no_destination": "Choose a PDF destination",
    "gui.merge_write": "Save merged PDF",
    "gui.transfer_review_title": "Review queue import",
    "gui.transfer_review_hint": "New links will be added in file order. Downloads begin only when you start them.",
    "gui.transfer_review_row": "Row",
    "gui.transfer_review_link": "Document link",
    "gui.transfer_review_name": "File name",
    "gui.transfer_review_imported_folder": "Imported folder",
    "gui.transfer_review_destination": "Save to",
    "gui.transfer_review_use_imported": "Use folders from the file",
    "gui.transfer_review_path_warning": "Use imported folders only if you trust the file and recognize the paths. The app has not checked these folders.",
    "gui.transfer_review_no_override": "No folder override",
    "gui.transfer_review_existing": "Already queued",
    "gui.transfer_review_duplicate": "Duplicate in file",
    "gui.transfer_review_ready": "Ready to add",
    "gui.transfer_review_counts": "{added} to add · {skipped} to skip",
    "gui.transfer_review_empty": "The file contains no queue rows.",
    "gui.input_toggle": "Add links",
    "gui.transfer_menu": "Queue transfer…",
    "gui.transfer_import": "Import queue…",
    "gui.transfer_export": "Export queue…",
    "gui.transfer_filetype": "Queue transfer files",
    "gui.transfer_imported": "Queue import · {count} added · {skipped} skipped",
    "gui.transfer_exported": "Exported {count} queue rows to {path}",
    "gui.transfer_error": "Queue transfer failed. {error}",
    "gui.transfer_error_row": "Row {row} · {error}",
    "gui.transfer_error_too_large": "The transfer exceeds the 4 MiB limit.",
    "gui.transfer_error_too_many_rows": "The transfer contains more than 10,000 rows.",
    "gui.transfer_error_invalid_json": "The transfer contains invalid JSON.",
    "gui.transfer_error_invalid_format": "This file is not a supported queue transfer.",
    "gui.transfer_error_unsupported_version": "This queue transfer version is unsupported.",
    "gui.transfer_error_invalid_row": "The row has missing or unexpected fields.",
    "gui.transfer_error_invalid_url": "The row contains an invalid Scribd link.",
    "gui.transfer_error_invalid_directory": "The row contains an invalid folder.",
    "gui.transfer_error_invalid_name": "The row contains an invalid file name.",
    "gui.autosave_conflict": "Settings changed in another instance. Queue changes are still unsaved.",
    "gui.autosave_error": "Automatic settings save failed. Queue changes are still unsaved.",
    "gui.input_pin": "Keep open",
    "gui.change": "Change…",
    "gui.col_id": "Document ID",
    "gui.document_id": "Document {id}",
    "gui.shared_short": "Shared",
    "gui.processed": "Batch processed {percent}",
    "gui.run_counts": "{saved} saved · {failed} failed · {cancelled} cancelled · {active} active · {waiting} waiting",
    "gui.run_paused": "Paused · {active} finishing · {waiting} waiting · {saved} saved · {failed} failed · {cancelled} cancelled",
    "gui.run_cancelling": "Cancelling… {active} active · {waiting} waiting · {saved} saved · {failed} failed · {cancelled} cancelled",
    "gui.download_pending": "Download pending",
    "gui.add_download": "Add links and download",
    "gui.queued_only": "Download pending only",
    "gui.draft_preview": "{new} new · {pending} queued · {duplicates} duplicates · {rejected} lines to review",
    'image.invalid': 'Invalid or incomplete image.',
    'doc.missing_page': 'Missing metadata for page {page}.',
    'doc.conflicting_page': 'Conflicting records for page {page}.',
    # ---- core: URL handling, errors and progress ----
    "url.empty": "Please paste a Scribd document link.",
    "url.invalid": (
        "That doesn't look like a Scribd document link.\n\n"
        "Paste a link such as:\n"
        "https://www.scribd.com/doc/204300289/Title\n"
        "or\n"
        "https://ro.scribd.com/document/490121379/Title"
    ),
    "url.no_id": "Could not find a document id in that Scribd link.",
    "browser.missing": "Install Edge, Chrome, Chromium or Brave to render text-based documents. You can also set SCRIBD_BROWSER to the browser executable.",
    "browser.not_found": "Browser executable not found at:\n{path}",
    "fetch.challenge": "Scribd returned a bot challenge page.",
    "fetch.no_data": (
        "Scribd returned a page without document data "
        "(the document may be private or removed)."
    ),
    "fetch.http": "Scribd returned HTTP {status}.",
    "fetch.network": "Network error: {error}",
    "fetch.retry_main": "Retrying with the main Scribd site…",
    "fetch.failed": "Could not load the Scribd document.\n{error}",
    "fetch.unknown_error": "Unknown error",
    "fetch.unsafe_url": "Scribd returned an unsafe or unexpected asset URL: {url}",
    "fetch.too_large": "A Scribd response exceeded the {limit} MiB per-asset limit.",
    "page.unexpected_data": "unexpected page data format",
    "page.missing_url": "Scribd did not provide a content URL for page {page}.",
    "page.empty": "Scribd returned empty or invalid content for page {page}.",
    "page.http": "HTTP {status}",
    "page.failed": "Could not download page {page} from Scribd ({error}).",
    "image.unsupported_format": "The server returned an unsupported {format} image.",
    "image.failed": "Could not download a page image from Scribd ({error}).",
    "image.add_failed": "Could not add image for page {page}: {error}",
    "font.warning": (
        "Warning: font {font} could not be downloaded ({error}); "
        "using a fallback font for it."
    ),
    "render.timeout": "The headless browser timed out while rendering the document.",
    "render.browser_failed": (
        "The browser could not render this document to PDF.\n"
        "Browser exit code: {code}\n{tail}"
    ),
    "render.read_pdf": "Could not read the rendered PDF: {error}",
    "render.page_count": (
        "Rendering page {page} produced {count} PDF pages instead of 1."
    ),
    "assemble.progress": "Assembling PDF… {done}/{total} pages",
    "assemble.saving": "Saving PDF…",
    "pages.empty": "Please enter a page range such as 1-3,5,8-.",
    "pages.bad_range": "Invalid page range “{range}” in “{spec}”.",
    "pages.out_of_range": "Page {page} is outside the document (1-{count}).",
    "pages.missing": "File not found:\n{path}",
    "pages.failed": "Could not export the pages: {error}",
    "pages.saved_log": "Saved pages {spec} to {path}.",
    "pages.export_name": "{stem} (pages).pdf",
    "merge.need_two": "Select at least two PDFs to merge.",
    "merge.missing": "Cannot merge — file not found:\n{path}",
    "merge.failed": "Could not merge the PDFs: {error}",
    "merge.empty": "Cannot merge PDFs that contain no pages.",
    "merge.invalid_source": "The reviewed PDF is no longer readable: {path}",
    "pdf.source_alias": "The output PDF must be different from every source PDF.",
    "merge.saved_log": "Merged {count} PDFs into {path}.",
    "doc.contacting_log": "Contacting Scribd: {url}",
    "doc.contacting_progress": "Contacting Scribd…",
    "doc.loaded": "Loaded: {url}",
    "doc.too_many_pages": "The document has {total} pages; the limit is {limit}.",
    "doc.response_budget": "The document exceeded its {limit} MiB downloaded-data limit.",
    "doc.temp_budget": "The document exceeded its {limit} MiB temporary-storage limit.",
    "doc.no_pages": (
        "No downloadable pages were found on that Scribd page. "
        "The document may be private, removed or unavailable."
    ),
    "doc.document_log": "Document: “{title}” — {total} pages",
    "doc.found": "Found “{title}” ({total} pages)",
    "doc.blurred_note": (
        "Note: Scribd marks {count} page(s) as blurred preview pages; "
        "they are reproduced as provided by Scribd."
    ),
    "doc.browser_log": "Browser for text rendering: {browser}",
    "doc.output_error": "Could not use the output folder:\n{path}\n\n{error}",
    "doc.output_not_folder": "Output path is not a folder:\n{path}",
    "doc.page_data_progress": "Downloading page data… {done}/{total}",
    "doc.page_data_missing": "Some page data could not be downloaded.",
    "doc.pages_summary": (
        "Pages: {html} rendered from text/image layers, {images} image-only"
    ),
    "doc.fonts_progress": "Downloading fonts… ({count})",
    "doc.fonts_log": "Embedded fonts to download: {count}.",
    "doc.images_log": "Full-quality page images to download: {count}.",
    "doc.images_progress": "Downloading images… {done}/{total}",
    "doc.rendering_log": (
        "Rendering {pages} page(s) with {browser} in {batches} batch(es)…"
    ),
    "doc.rendering_batch": (
        "Rendering pages with browser… batch {batch}/{total}"
    ),
    "doc.rendering_progress": (
        "Rendering pages with browser… {done}/{total}"
    ),
    "doc.rendered_log": "Rendered {count} page(s).",
    "doc.assembling_progress": "Assembling PDF…",
    "doc.saved_log": "Saved {name} (pages: {pages}, {size:.1f} MiB, {elapsed:.0f} s)",
    "doc.kept_temp": "Temporary files kept at: {path}",
    "doc.locked_files": (
        "Note: a few locked browser files could not be removed automatically: "
        "{path}"
    ),
    "batch.empty": "Please add at least one Scribd document link.",
    "batch.invalid_link": "Invalid link",
    "batch.invalid_folder": "Invalid folder",
    "batch.done": "Done",
    "batch.starting_log": "Starting download: {url}",
    "batch.starting_status": "Starting…",
    "batch.error_log": "Error: {error}",
    "batch.unexpected_log": "Unexpected error: {error}\n{details}",
    "batch.unexpected_error": "Unexpected error: {error}",
    # ---- CLI ----
    "cli.description": "Download public Scribd documents as high-quality PDF files.",
    "cli.url_help": (
        "One or more Scribd document links (doc, document, read or embeds "
        "URL) or numeric ids. Multiple links are downloaded simultaneously."
    ),
    "cli.output_help": "Output folder for documents without a custom destination. The default is Downloads if available, then Documents, then your home folder.",
    "cli.dest_help": (
        "Destination folder for the URL at 1-based INDEX, e.g. "
        "--dest 2=\"D:\\Books\". May be given multiple times. URLs without "
        "--dest use --output."
    ),
    "cli.name_help": (
        "Output PDF file name (without .pdf) for the URL at 1-based INDEX, "
        "e.g. --name 2=\"My Book\". With a single URL, INDEX may be omitted: "
        "--name \"My Book\". May be given multiple times; URLs without "
        "--name use the Scribd document title. Pass an empty value to use "
        "the default."
    ),
    "cli.parallel_help": "Documents downloaded at the same time (default: 2)",
    "cli.browser_help": "Path to an Edge, Chrome, Chromium or Brave executable",
    "cli.workers_help": "Concurrent page/image downloads per document (default: 8)",
    "cli.batch_size_help": "Pages per headless-browser render pass (default: {count})",
    "cli.keep_temp_help": "Keep temporary downloaded files (for debugging)",
    "cli.merge_help": (
        "After downloading, merge all downloaded PDFs (in URL order) into FILE"
    ),
    "cli.pages_help": (
        "After downloading, export only these pages (e.g. 1-3,5,8-) for "
        "each document as a new “<name> (pages).pdf” file"
    ),
    "cli.quiet_help": "Only show errors and the final result",
    "cli.lang_help": (
        "Interface language: en (English), ro (Romanian), fr (French) "
        "or de (German). Default: en."
    ),
    "cli.dest_invalid": (
        "Invalid --dest value: {spec}\n"
        "Use INDEX=PATH, e.g. --dest 2=\"D:\\Books\""
    ),
    "cli.dest_bad_index": (
        "Invalid --dest index in {spec!r}: expected a 1-based number."
    ),
    "cli.dest_out_of_range": "--dest index {index} is out of range (1-{count}).",
    "cli.dest_missing_path": "--dest {index}=... is missing a folder path.",
    "cli.name_invalid_multi": (
        "Invalid --name value: {spec}\n"
        "Use INDEX=NAME, e.g. --name 2=\"My Book\""
    ),
    "cli.name_invalid_single": (
        "Invalid --name value: {spec}\n"
        "With several URLs use INDEX=NAME, e.g. --name 2=\"My Book\""
    ),
    "cli.name_out_of_range": "--name index {index} is out of range (1-{count}).",
    "cli.error": "Error: {message}",
    "cli.unexpected_error": "Unexpected error: {message}",
    "cli.cancelled": "Cancelled.",
    "cli.downloading_multi": (
        "Downloading {total} documents ({parallel} at a time)…"
    ),
    "cli.job_name": "  [{index}] {url}  ->  {target}  [file name: {name}]",
    "cli.job_default": "  [{index}] {url}  ->  {target}",
    "cli.progress_doc_tty": "[{percent}] Documents: {count} · Processing document {index}",
    "cli.progress_docs": "[{percent}] Documents: {count}",
    "cli.saved": "\nSaved: {path}",
    "cli.pages_line": (
        "Pages: {pages} (text/rendered: {text}, image-only: {images})"
    ),
    "cli.size_line": "Size:  {size:.1f} MiB   Time: {elapsed:.1f} s",
    "cli.results_header": "\nResults ({saved}/{total} saved):",
    "cli.result_ok": "  [{index}] OK   {path}  (pages: {pages}, {size:.1f} MiB, {elapsed:.1f} s)",
    "cli.result_cancelled": "  [{index}] CANCELLED  {url}",
    "cli.result_failed": "  [{index}] FAILED  {url}\n       {error}",
    "cli.total_time": "Total time: {elapsed:.1f} s",
    "cli.unknown_error": "Unknown error",
    "cli.merged": "PDFs merged: {count}. Saved to {path}",
    "cli.pages_saved": "Saved pages {spec} to: {path}",
    # ---- GUI ----
    "gui.language": "Language:",
    "gui.import_summary": "{added} added · {duplicates} duplicates · {rejected} lines to review",
    "gui.clear_draft": "Clear input",
    "gui.theme_dark": "Dark theme",
    "gui.theme_light": "Light theme",
    "gui.links_heading": "Document links",
    "gui.load_links": "Load links…",
    "gui.load_links_title": "Choose a text file with Scribd links",
    "gui.file_read_error": "Could not read the file:\n{path}\n\n{error}",
    "gui.file_no_links": "No Scribd links were found in {name}.",
    "gui.links_loaded_log": "Loaded {count} link(s) from {name}.",
    "gui.advanced": "Settings",
    "gui.advanced_parallel": "Parallel documents",
    "gui.advanced_workers": "Workers per document",
    "gui.advanced_batch": "Pages per browser pass",
    "gui.advanced_browser": "Browser path (optional)",
    "gui.advanced_browser_title": "Choose a Chromium-based browser",
    "gui.advanced_keep_temp": "Keep temporary files",
    "gui.paste": "Paste",
    "gui.add_queue": "Add to queue",
    "gui.links_hint": "scribd.com/doc/123456 or one numeric ID per line · Ctrl+Enter to add",
    "gui.shared_folder": "Shared save folder",
    "gui.browse": "Browse…",
    "gui.set_folder": "Set folder…",
    "gui.use_shared": "Use shared",
    "gui.set_name": "Set name…",
    "gui.default_name": "Default name",
    "gui.remove": "Remove selected",
    "gui.clear": "Clear queue",
    "gui.col_link": "Document",
    "gui.col_folder": "Destination",
    "gui.col_status": "Status",
    "gui.col_progress": "Progress",
    "gui.download_selected": "Download selected",
    "gui.download_this_document": "Download this document",
    "gui.cancel": "Cancel all",
    "gui.open_pdf": "Open PDF",
    "gui.open_folder": "Open folder",
    "gui.merge_selected": "Merge selected PDFs…",
    "gui.merge_need_two": "Select at least two finished PDFs to merge.",
    "gui.merge_default_name": "merged.pdf",
    "gui.merged_log": "Merged {count} PDF(s) into: {path}",
    "gui.merged_title": "PDFs merged",
    "gui.merged_body": "Saved the merged PDF:\n\n{path}",
    "gui.merge_error": "Could not merge the PDFs:\n{error}",
    "gui.merging_status": "Merging PDFs…",
    "gui.pages_source_count": "Source pages: {count}",
    "gui.pages_selection_count": "Pages to extract: {count}",
    "gui.pages_save": "Choose destination…",
    "gui.dialog_cancel": "Cancel",
    "gui.open_result": "Open result",
    "gui.reveal_result": "Show in folder",
    "gui.export_pages": "Extract pages…",
    "gui.exporting_pages_status": "Exporting pages…",
    "gui.pages_dialog_title": "Extract pages to a new PDF",
    "gui.pages_prompt": "Pages to extract (e.g. 1-3,5,8-). The original PDF stays.",
    "gui.pages_exported_log": "Exported pages {spec} to: {path}",
    "gui.pages_exported_title": "Pages extracted",
    "gui.pages_exported_body": "Saved the selected pages:\n\n{path}",
    "gui.pages_error": "Could not export the pages:\n{error}",
    "gui.retry_failed": "Retry failed downloads",
    "gui.remove_finished": "Remove saved entries",
    "gui.copy_log": "Copy log",
    "gui.save_log": "Save log…",
    "gui.open_when_finished": "Open folder when finished",
    "gui.restart_cancelled": "Restart cancelled downloads",
    "gui.removed_finished_log": "Saved entries removed from the queue: {count}.",
    "gui.log_copied": "Activity log copied to the clipboard.",
    "gui.log_copy_error": (
        "Could not copy the activity log to the clipboard:\n{error}"
    ),
    "gui.log_saved": "Activity log saved to: {path}",
    "gui.log_save_error": (
        "Could not save the activity log:\n{path}\n\n{error}"
    ),
    "gui.save_log_title": "Save activity log",
    "gui.filetype_text": "Text files",
    "gui.filetype_pdf": "PDF files",
    "gui.filetype_all": "All files",
    "gui.activity": "Activity",
    "gui.ready_status": "Paste a Scribd link to get started.",
    "gui.ready_log": (
        "Ready. Paste one or more Scribd links above, then click Add to queue."
    ),
    "gui.queued": "Queued",
    "gui.stage_next_batch": "Next batch",
    "gui.stage_count": "Next batch · {count}",
    "gui.stage_auto_start": "Start next batch automatically",
    "gui.stage_import_summary": "Next batch · {added} added · {duplicates} duplicates · {rejected} lines to review",
    "gui.status_running": "Downloading…",
    "gui.status_done": "Saved",
    "gui.status_failed": "Failed",
    "gui.status_cancelled": "Cancelled",
    "gui.folder_title_shared": "Choose the shared folder for PDFs",
    "gui.folder_title_many": "Choose a folder for the selected document(s)",
    "gui.folder_title_one": "Choose a folder for this document",
    "gui.no_links_title": "No Scribd links found",
    "gui.no_links_message": (
        "No Scribd document links were found in the text.\n\n"
        "Paste links such as:\n"
        "https://www.scribd.com/doc/204300289/Title\n"
        "or\n"
        "https://ro.scribd.com/document/490121379/Title"
    ),
    "gui.links_empty": "Paste one or more Scribd links into the box first.",
    "gui.skipped_duplicate": "Skipped duplicate link: {url}",
    "gui.added_one": "Added 1 document to the queue.",
    "gui.added_many": "Added {count} documents to the queue.",
    "gui.restored_log": (
        "Restored {count} queue item(s) from the last session."
    ),
    "gui.queue_count_status": "Queue entries: {count}",
    "gui.removed_items": "Entries removed from the queue: {count}.",
    "gui.cleared_items": "Entries cleared from the queue: {count}.",
    "gui.queue_title": "Download queue ({total})",
    "gui.queue_title_done": "Download queue ({total}, {finished} saved)",
    "gui.queue_search": "Search queue",
    "gui.open_shared_folder": "Open shared folder",
    "gui.queue_filter_status": "Status",
    "gui.queue_filter_all": "All",
    "gui.queue_filter_failed": "Failed",
    "gui.queue_filter_cancelled": "Cancelled",
    "gui.queue_filter_active": "Active",
    "gui.queue_filter_saved": "Saved",
    "gui.queue_filter_clear": "Clear filters",
    "gui.queue_filter_count": "Shown: {visible}/{total}",
    "gui.queue_wide_retry_failed": "Retry all failed downloads",
    "gui.queue_wide_restart_cancelled": "Restart all cancelled downloads",
    "gui.queue_wide_remove_finished": "Remove all saved entries",
    "gui.queue_wide_clear": "Clear entire queue",
    "gui.queue_wide_add_download": "Add links and start all pending",
    "gui.queue_wide_download_pending": "Download all pending",
    "gui.queue_wide_queued_only": "Download all pending only",
    "gui.queue_move_up": "Move up",
    "gui.queue_move_down": "Move down",
    "gui.queue_move_top": "Move to top",
    "gui.bulk_name_title": "Preview output names",
    "gui.bulk_name_pattern": "Filename pattern",
    "gui.bulk_name_examples": (
        "Examples: {index} - {title} or Document {id}. Leave blank to use default names."
    ),
    "gui.bulk_name_row": "Queue row",
    "gui.bulk_name_filename": "Estimated filename",
    "gui.bulk_name_notes": "Notes",
    "gui.bulk_name_path": "Estimated path for selected row",
    "gui.bulk_name_estimate_hint": (
        "Titles from links and paths are estimates. Existing files and concurrent downloads can "
        "add a number to the final name."
    ),
    "gui.bulk_name_apply": "Apply names",
    "gui.bulk_name_invalid_pattern": (
        "Use only the tokens shown in the examples. Type each brace twice to include it "
        "literally."
    ),
    "gui.bulk_name_empty": "No eligible rows to rename.",
    "gui.bulk_name_unusable": (
        "At least one row has no usable name. Change the pattern or clear it to use default "
        "names."
    ),
    "gui.bulk_name_summary": "Names ready to apply: {count}",
    "gui.bulk_name_default": "Default naming",
    "gui.bulk_name_title_fallback": "Fallback title",
    "gui.bulk_name_duplicate": "Same estimated destination",
    "gui.bulk_name_applied_log": "Updated output names for {count} queue item(s).",
    "gui.name_dialog_title": "Output file name",
    "gui.name_prompt_one": (
        "File name for document #{id} (without .pdf):\n"
        "Leave empty to use the default (the document title)."
    ),
    "gui.name_prompt_many": (
        "File name for the {count} selected documents (without .pdf):\n"
        "Leave empty to use the default (the document title).\n"
        "If two documents share a folder and name, a number is added."
    ),
    "gui.name_invalid": (
        "That file name has no usable characters.\n\n"
        "Please enter a valid file name."
    ),
    "gui.name_set_one": "Output name for #{id} set to: {name}.pdf",
    "gui.name_set_many": "Output name for {count} items set to: {name}.pdf",
    "gui.name_reset_one": (
        "Output name reset to default (document title) for #{id}."
    ),
    "gui.name_reset_many": (
        "Output name reset to default (document title) for {count} items."
    ),
    "gui.folder_follow_shared": (
        "{count} item(s) now follow the shared folder: {folder}"
    ),
    "gui.folder_set": "Destination for {count} item(s) set to: {folder}",
    "gui.pdf_missing": "The completed PDF could not be found:\n{path}",
    "gui.open_pdf_error": "Could not open the PDF:\n{error}",
    "gui.open_folder_error": "Could not open the folder:\n{error}",
    "gui.no_runnable_selected": (
        "Select one or more queued, failed or cancelled items to download.\n\n"
        "Finished documents are already saved."
    ),
    "gui.shared_folder_error": (
        "Could not create the shared output folder:\n{path}\n\n{error}"
    ),
    "gui.shared_not_folder": "The shared output path is not a folder:\n{path}",
    "gui.custom_folder_error": (
        "Could not use the folder for document #{id}:\n{path}\n\n{error}"
    ),
    "gui.custom_not_folder": (
        "The destination for document #{id} is not a folder:\n{path}"
    ),
    "gui.preparing": "Preparing {count} document(s)…",
    "gui.d08.checking_destinations": "Checking download folders…",
    "gui.d08.destination_check_cancelled": "Folder check cancelled. Downloads did not start.",
    "gui.starting_log": (
        "Starting {count} download(s) to {folder} "
        "(up to {parallel} at a time)…"
    ),
    "gui.cancelling": "Cancelling…",
    "gui.cancelling_log": "Cancelling all downloads…",
    "gui.pause": "Pause queue",
    "gui.resume": "Resume",
    "gui.paused_log": "Paused — no new documents will start until you resume.",
    "gui.resumed_log": "Resumed — continuing with queued documents.",
    "gui.cancel_this_document": "Cancel this document",
    "gui.cancel_selected": "Cancel selected",
    "gui.worker_unexpected": "Unexpected error: {error}",
    "gui.completion_sound": "Play sound",
    "gui.completion_flash": "Flash taskbar (Windows)",
    "gui.clipboard_suggestions": "Suggest clipboard links at startup",
    "gui.remember_queue": "Save queue between sessions",
    "gui.clear_history": "Clear saved queue and Activity…",
    "gui.quiet_completion": "Quiet",
    "gui.batch_summary": "Batch dialog",
    "gui.summary_never": "Never",
    "gui.summary_errors": "Errors only",
    "gui.summary_always": "Always",
    "gui.clipboard_suggestion": "Clipboard · {count} new Scribd link(s)",
    "gui.clipboard_use_links": "Use links",
    "gui.dismiss": "Dismiss",
    "gui.clear_history_confirm": "Stop saving the queue? After settings are saved, stored queue history is removed from settings and its backup. This session’s Activity and Undo are cleared. Current queue entries and PDFs stay.",
    "gui.history_cleared": "Saved queue history and session Activity cleared. The current queue and PDFs were kept.",
    "gui.privacy_help": "Turning off queue saving removes stored queue history from the settings file and its backup after a successful save. The current queue stays. Temporary files kept for troubleshooting may contain page content.",
    "gui.performance_note": "Applies to the next batch. Workers are per document. Pages per pass controls how much the browser renders at once.",
    "gui.performance_balanced": "Balanced (2/8/40)",
    "gui.performance_reset": "Reset to saved",
    "gui.performance_invalid": "Correct the highlighted settings before starting.",
    "gui.performance_range": "Enter {low}–{high}",
    "gui.browser_use_automatic": "Reset to automatic",
    "gui.browser_test": "Test local rendering",
    "gui.browser_automatic": "Browser detection runs when Settings opens.",
    "gui.browser_detected": "Detected browser: {path}",
    "gui.browser_missing": "No browser detected. Validated scans can still be saved.",
    "gui.browser_invalid_path": "Browser path unavailable: {path}",
    "gui.browser_checking": "Testing local rendering…",
    "gui.browser_check_ok": "Local rendering passed: {path}",
    "gui.browser_test_failed": "The browser did not produce a PDF.",
    "gui.browser_check_error": "Local rendering failed: {error}",
    "gui.performance_low_memory": "Low memory (1/4/20)",
    "gui.troubleshooting": "Troubleshooting",
    "gui.troubleshooting_reset": "Restore defaults",
    "gui.advanced_retries": "Request attempts",
    "gui.advanced_timeout": "Request timeout (s)",
    "gui.advanced_render_timeout": "Render timeout (s)",
    "gui.troubleshooting_integer": "Enter a positive integer",
    "gui.troubleshooting_note": "Attempts apply to each request target. Retry failed starts the whole document again. Timeouts are in seconds. The render timeout applies to each browser pass.",
    "gui.saved_log": "[{id}] Saved: {path}  (pages: {pages}, {size:.1f} MiB, {elapsed:.0f} s)",
    "gui.cancelled_log": "[{id}] Cancelled.",
    "gui.failed_log": "[{id}] Failed: {error}",
    "gui.finished_status": "Finished — {saved} of {total} saved",
    "gui.finished_failed_part": ", {failed} failed",
    "gui.show_folders": "Show folders",
    "gui.review_failures": "Review failures",
    "gui.finished_cancelled_part": ", {cancelled} cancelled",
    "gui.error_log": "Error: {error}",
    "gui.close_confirm": (
        "Downloads are still in progress.\n\nCancel them and exit?"
    ),
    "gui.settings_save_failed": "The settings file could not be written.",
    "gui.settings_conflict": "Settings changed in another application instance. Overwrite those newer settings?",
    "gui.settings_save_error": (
        "Could not save your settings and download queue:\n\n{error}"
    ),
    "gui.unknown_error": "Unknown error",
    "gui.language_changed_log": "Language changed to {language}.",
    # ---- run.py startup errors ----
    "run.missing_package": (
        "A required package is missing: {name}\n\n"
        "Python interpreter:\n    {python}\n\n"
        "Open a terminal in this folder and run:\n"
        "    \"{python}\" -m pip install -r requirements.txt\n\n"
        "Then start the app again."
    ),
    "run.missing_tkinter": (
        "Tkinter (Tcl/Tk) is required for the graphical interface but is not "
        "installed.\n\nOn Windows, repair Python and enable 'tcl/tk and IDLE'. "
        "On Linux, install your distribution's python3-tk package. Then start "
        "the app again."
    ),
    "run.unsupported_python": (
        "Python 3.10 or newer is required.\n\nCurrent version: {version}\n\n"
        "Install a supported Python version and start the app again."
    ),
    "run.start_failed": "Could not start Scribd PDF Downloader:\n\n{details}",
    "run.crashed": (
        "Scribd PDF Downloader stopped unexpectedly:\n\n{details}"
    ),
    # ---- argparse built-in strings ----
    "ap.required_invalid_positional": "'required' is an invalid argument for positionals",
    "ap.cant_open": "can't open '%(filename)s': %(error)s",
    "ap.version_help": "show program's version number and exit",
    "ap.default_help": " (default: %(default)s)",
    "ap.heading": "%(heading)s:",
    "ap.error_format": "%(prog)s: error: %(message)s\n",
    "ap.not_callable": "%r is not callable",
    "ap.call_not_defined": ".__call__() not defined",
    "ap.ambiguous_option": "ambiguous option: %(option)s could match %(matches)s",
    "ap.dash_mode": 'argument "-" with mode %r',
    "ap.argument_error": "argument %(argument_name)s: %(message)s",
    "ap.multiple_subparser": "cannot have multiple subparser arguments",
    "ap.merge_groups": "cannot merge actions - two groups are named %r",
    "ap.conflicting_subparser_alias": "conflicting subparser alias: %s",
    "ap.conflicting_subparser": "conflicting subparser: %s",
    "ap.dest_required": "dest= is required for options like %r",
    "ap.expected_at_least_one": "expected at least one argument",
    "ap.expected_at_most_one": "expected at most one argument",
    "ap.expected_one": "expected one argument",
    "ap.ignored_explicit": "ignored explicit argument %r",
    "ap.invalid_type": "invalid %(type)s value: %(value)r",
    "ap.invalid_choice": "invalid choice: %(value)r (choose from %(choices)s)",
    "ap.invalid_conflict": "invalid conflict_resolution value: %r",
    "ap.mutually_exclusive": "mutually exclusive arguments must be optional",
    "ap.not_allowed": "not allowed with argument %s",
    "ap.one_required": "one of the arguments %s is required",
    "ap.options": "options",
    "ap.positional": "positional arguments",
    "ap.help_help": "show this help message and exit",
    "ap.subcommands": "subcommands",
    "ap.required_args": "the following arguments are required: %s",
    "ap.unexpected_option": "unexpected option string: %s",
    "ap.unknown_parser": "unknown parser %(parser_name)r (choices: %(choices)s)",
    "ap.unrecognized_args": "unrecognized arguments: %s",
    "ap.usage": "usage: ",
    "gui.activity_redacted_copy": "Copy with partial masking",
    "gui.activity_errors_only": "Errors only",
    "gui.activity_selected": "Selected document",
    "gui.activity_follow": "Follow latest",
    "gui.activity_all_runs": "All runs",
    "gui.activity_run": "Run {run}",
    "gui.activity_empty": "No activity to show",
    "gui.activity_redacted_copied": "Copied with partial masking. Check the clipboard text before sharing.",
}
