# Localization review

Reviewed December 31, 2026 against `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff` on `main`. The catalogs, CLI and launchers match the 1.5.0 tag. The two intervening application changes concern Tk dialog cleanup. This report proposes wording and tests. It leaves the current application and release unchanged.

## Verdict by language

| Language | Terminology | How it reads | Where to improve first |
| --- | --- | --- | --- |
| English | Good for routine downloads and file handling | Generally natural, though several buttons leave out what they act on | Queue scope, successful versus finished work, and the names of PDF and privacy actions |
| Romanian | Familiar everyday vocabulary, with inconsistent terms for the same feature | Usually understandable. Several visible commands and technical messages read like literal translations | Pick consistent words for folders and merging. Rewrite retry, timeout and privacy language and fix number agreement |
| French | Strong PDF and file terminology | Mostly natural. Queue commands and retry messages are the main places where the English wording shows through | Adopt `file d’attente`, name the downloads explicitly and standardize settings terminology and typography |
| German | Good technical vocabulary, especially for PDF operations | Clear overall. The switch between `du` and `Sie` is conspicuous, and some compact labels sound clipped | Set one register, standardize queue terminology and use `herunterladen` and `zusammenführen` consistently |

All four versions are understandable in ordinary use. The biggest risk is a reader predicting the wrong action, especially with a filtered queue or when sharing an Activity log. French reads most consistently across routine screens among the three translations. German is close once the voice is made consistent. Romanian needs the broadest editing pass. These are editorial judgments informed by code and terminology references. No native-speaker panel was conducted.

## What was reviewed

Read all four [catalogs](../scribd_dwlder/locales/) side by side and checked wording against the [user guide](../README.md) and the relevant action handlers. Scope included link entry and queue statuses, batch controls, import and export, bulk naming, missing and failed downloads, PDF actions, settings, Activity, core messages, CLI help and errors, and startup diagnostics. Captured CLI help and validation errors in all four languages and ran existing localization and Tk tests. English-language repository guides and Windows ZIP documentation were outside the translation scope.

Each catalog has **539 unique keys** with matching Python-format and printf placeholders. This includes 376 GUI, 40 CLI, 35 argparse and 5 Python startup keys, plus 83 for core and batch operations. Seven Romanian, ten French and seven German values are identical to English. These include shared words such as `Document`, `Images` and `Details`, plus technical strings and a default filename. The French `cli.progress_docs` also matches English literally, yielding the understandable but mechanical `document(s)`. No duplicate dictionary keys were found. Coverage measures the catalog. The runtime issues below occur even with complete catalogs.

## Highest-impact findings

### Download and cleanup controls need explicit scope

The [controller](../scribd_dwlder/gui/controller.py#L306), [presentation rules](../scribd_dwlder/gui/presentation.py#L14) and [caption logic](../scribd_dwlder/gui/widgets.py#L1391) establish four distinct operations.

- The ordinary start downloads pending documents. With valid new links in the input box, the main button adds those links and downloads them along with the pending documents. A draft with no acceptable new links cannot launch unrelated pending work through that button.
- The secondary queue-only button leaves the draft intact. It still starts pending rows across the queue when a filter is active.
- Downloads from the selection cover eligible selected rows, including failed and cancelled downloads. The dedicated retry and restart buttons act on every row in their respective status.
- `Remove finished` removes rows in the successful `Done` state. Failed, cancelled and missing rows remain. Cleanup removes queue entries and preserves PDFs on disk. Imports add rows and require a manual start for those rows.

That makes `Download all queued`, `Descarcă toată coada`, `Télécharger toute la file` and `Ganze Liste starten` easy to read as operating on every row. Use the concept **pending downloads**, with an explicit **all** on queue-wide buttons when filters are active. For the queue-only action, say that new links stay out of this run. For example, `Download pending only` with the hint `Leaves new links in the input box`. With draft input present, `Add links and start downloads` can carry a hint that already pending items start too.

Use **Saved** for the successful row state and keep **Batch complete** for a run that can contain failures or cancellations. This aligns the successful state with the existing Saved filter. For cleanup, keep the distinction between removing an entry and deleting a file visible at the point of action. Use shorter buttons with an adjacent hint where a full explanation would crowd the interface.

### Privacy language must describe partial masking

[Activity](../scribd_dwlder/gui/activity.py#L85) masks common URLs and paths. The [README](../README.md#notifications-and-activity) explicitly warns that titles, standalone IDs, unusual paths and sensitive error text can remain. Romanian `Copiază anonimizat` implies anonymization. French `Copier en masquant` omits what is masked, and German `Bereinigt kopieren` can imply all sensitive details were cleaned. English `Copy redacted` is terse and relies on the user knowing what redaction covers here.

Prefer a short button with an adjacent explanation. Make the confirmation state what was masked and retain the instruction to review before sharing. For example, `Common links and paths were masked. Check the log for other sensitive details before sharing it.` The replacement markers currently remain English in every locale. If those markers are localized, preserve the original language of earlier log entries and retain useful technical details.

Also make `Clear history…` name the saved queue in its confirmation, keep the warning that session Activity is cleared, and state that the current queue and PDFs stay. `Retry privacy save` and `Datenschutz erneut speichern` should refer to saving the **queue setting** again. In privacy help, explicitly say the queue is removed from the settings file and its backup **when the change is saved**. The current French version drops that condition and the German version emphasizes only the backup.

### PDF wording should say what happens to the source

The [PDF Actions review](../scribd_dwlder/gui/pdf_actions_dialog.py#L369) shows the full PDF as one input to the merged result when the row is included, has no range and merging is enabled. `Merge full PDF`, `Îmbină PDF-ul complet` and `Fusionner le PDF complet` sound like an operation on one file. Use `Use full PDF in merge` and its equivalents. German `Vollständiges PDF verwenden` already conveys the key distinction and can be aligned with the merge wording if room permits. Apply the same explanation to the blank-range hint.

The launch button can say **Download and process PDFs…** or name **extract and merge** in adjoining text. The [launch handler](../scribd_dwlder/gui/application.py#L649) takes pending rows from the queue and leaves links in the input box untouched. That scope belongs in the hint, especially with a filter active. The existing explanation that full downloads are kept is worth preserving. Say “the same file” for source or output conflicts, since this checks path aliases. For the failure policy, explain that a source can be unavailable or unreadable and a page export can fail. A merge still needs two usable PDFs, and a destination conflict stops the remaining actions. See the [PDF output rules](../ARCHITECTURE.md#pdf-output-transactions).

### Use instructions that match the file manager

[Details and result actions](../scribd_dwlder/gui/application.py#L1284) try to select the PDF in Windows Explorer and otherwise open its containing folder. `Reveal file`, `Arată fișierul`, `Afficher le fichier` and `Datei anzeigen` can be confused with opening the PDF. `Show in folder`, `Arată în dosar`, `Afficher dans le dossier` and `Im Ordner anzeigen` describe the intended action. For **Locate PDF…**, use copy that makes manual selection clear, such as `Choose existing PDF…`, `Alege PDF-ul de pe disc…`, `Sélectionner le PDF existant…` and `Vorhandene PDF-Datei auswählen…`.

## Language notes and proposed edits

### English

Keep `Open PDF`, `Page range`, `Bookmark name`, `Choose destination` and `Settings`. The best explanatory messages already name both the problem and the recovery step. The copies that need work tend to be condensed captions or internal terminology exposed to the user.

| Current wording | Suggested wording | Reason |
| --- | --- | --- |
| Download queued | Download pending | Names the eligible status. |
| Retry failed / Restart cancelled | Retry failed downloads / Restart cancelled downloads | Names the object and keeps the two outcomes distinct. |
| Remove finished | Remove saved entries | Matches the filter and makes clear that the action is on queue entries. |
| Copy error | Copy error message | Reads as an instruction in Details. |
| Queue transfer… | Import or export queue… | Names the operations the menu contains. |
| Shared save folder | Default download folder | Explains the fallback without suggesting a network share. |
| Workers per document | Parallel downloads per document | Describe concurrent page and image work in the hint. Keep the CLI flag `--workers`. |
| Published PDFs were kept | PDFs already saved were kept | Fits a local file operation. |

Use sentence case consistently in buttons such as `Download selected` and `Open folder`. The existing `Cancelled` spelling is valid. Pick a house style consistently if a region-specific English locale is ever adopted.

### Romanian

Keep `Descarcă`, `Salvează`, `În așteptare`, `Setări`, `Depanare` and `link`. Use `dosar` throughout the chooser, destination validation and queue import. `Folder` is understood and could be a deliberate product choice. Using both makes users wonder if two different concepts are involved. Similarly, `invalid` and `nevalid` are intelligible, but one family is enough for validation messages. Use the familiar singular imperative already dominant in the app, including merge and settings-conflict prompts.

| Current wording | Suggested wording | Reason |
| --- | --- | --- |
| Reîncearcă eșuatele | Reîncearcă descărcările eșuate | Supplies the missing noun. |
| Repornește anulatele | Repornește descărcările anulate | Makes the restart target explicit. |
| Elimină finalizatele | Elimină din coadă documentele salvate | Clarifies scope and preserves the distinction between row and file. Shorten with a nearby hint if needed. |
| Combină / Unește / Îmbină | Combină PDF-uri / PDF combinat | Each verb can be understood. One family makes the menu, dialog and CLI recognizable as the same action. |
| Pune coada în pauză | Pune descărcările pe pauză | Reads more naturally. The help should say ongoing downloads finish. |
| Fire de lucru per document / Lucrătorii | Descărcări simultane pe document | Explains the setting directly. `Lucrătorii` sounds like people. |
| Limită cerere (s) / Limită randare (s) | Timp maxim pe cerere (s) / Timp maxim de randare (s) | States what the values measure. |
| Browserul fără interfață a expirat | Browserul a depășit timpul maxim de randare | The timeout concerns the operation. Use `randare` consistently in technical diagnostics. |
| Copiază anonimizat | Copiază cu date mascate | Avoids promising anonymization. Say which data in the hint. |

`Exportă pagini` works, especially alongside the CLI page-export feature. `Extrage pagini…` is more concrete for the operation that copies selected pages to a new PDF. `Marcaj PDF` is a concise alternative to `semn de carte`. See Adobe’s Romanian Acrobat material for further terminology comparison ([combine and merge][adobe-ro-merge], [extract pages][adobe-ro-extract]).

Numeric agreement needs attention even for ordinary counts. Use `1 pagină`, `2 pagini` and `20 de pagini` in prose, or a label such as `Pagini: {count}`. `S-au golit {count} element(e)` also uses the wrong object for `goli`. The queue is emptied and entries are removed.

### French

Keep `Fusionner`, `Plage de pages`, `Signets`, `Dossier` and `Enregistrer`. Use infinitives for control labels and the existing `vous` register for instructions. `File` can work in a compact queue context once `file d’attente` has been introduced. In a standalone command, say what is managed or downloaded. Use `Paramètres` consistently to match the Settings button. `État` and `Statut` both work. Choosing `État` for both the filter and column makes the relationship clearer.

| Current wording | Suggested wording | Reason |
| --- | --- | --- |
| Télécharger la file / Télécharger la file sans la saisie | Télécharger les documents en attente / Télécharger uniquement les documents en attente | Describes downloading the documents. Use a hint to say newly entered links are left untouched. |
| Réessayer les échecs / Relancer les annulés | Relancer les téléchargements en échec / Relancer les téléchargements annulés | Natural noun phrases for two distinct groups. |
| Retirer les terminés | Retirer de la file les documents enregistrés | Makes the outcome and the action’s scope explicit. |
| Transférer la file… | Importer ou exporter la file… | Names the two options instead of suggesting movement. |
| Fusionner le PDF complet | Utiliser le PDF complet pour la fusion | Explains the role of this source. |
| Si une source ou une exportation échoue | En cas d’échec du téléchargement ou de l’exportation | Names the operations that can fail. |
| Tâches par document | Téléchargements simultanés par document | Explains what is parallel. |
| Copier en masquant | Copier le journal avec masquage | Names the object. Explain that common paths and links are masked. |

`Exporter des pages` is clear. `Extraire des pages…` also aligns with familiar PDF tools and expresses the concrete operation ([Adobe Acrobat][adobe-fr]). Use a consistent French spacing rule for colons, guillemets, percent signs and units, including nonbreaking spaces where the text must stay together. For example, `Affichés : {visible}/{total}` already uses a nonbreaking space before the colon, while `Destination : {path}` uses an ordinary space. OQLF’s [spacing guidance][oqlf] is useful here. For signs whose spacing varies regionally, adopt an explicit house convention. The app currently offers a single French locale.

### German

Keep `Zusammenführen`, `Lesezeichen`, `Ordner`, `Einstellungen`, `Abbrechen` and `Dateiname`. Use `Warteschlange` for the feature. Shorten around it where space is limited. The interface currently shifts from `du` in link entry and import to `Sie` in PDF actions and bulk naming. Use neutral infinitives on buttons and consistent `du` in direct instructions, matching onboarding and the launcher. Keep `die PDF-Datei` for the file in prose or use `das PDF` consistently if shortening it. The existing feminine and neuter forms are understandable when their full nouns are clear.

| Current wording | Suggested wording | Reason |
| --- | --- | --- |
| Mit PDF-Aktionen laden… | Herunterladen und PDFs bearbeiten… | Avoids the ambiguous `laden`. Explain page export and merging in the nearby copy. |
| Warteschlange starten / Ganze Liste starten | Wartende Dokumente herunterladen / Alle wartenden Dokumente herunterladen | Makes the eligible state and filter scope clear. |
| Fehlgeschlagene wiederholen | Fehlgeschlagene Downloads erneut starten | Supplies the missing noun. |
| Fertige entfernen | Gespeicherte Einträge entfernen | Signals which records will be removed. |
| Verbinden… | PDFs zusammenführen… | Matches the dialog and CLI, and established German PDF terminology ([Adobe Acrobat][adobe-de]). |
| Taskleiste blinken (Windows) | Symbol in der Taskleiste blinken lassen (Windows) | The window’s taskbar indicator flashes. A shorter button can use this as help text. |
| Neueste Einträge folgen | Neuesten Einträgen folgen | Fixes the dative. `Neueste Einträge im Blick behalten` is a more descriptive variant if it fits. |
| Bereinigt kopieren | Protokoll mit Maskierung kopieren | Avoids implying that all sensitive data has been removed. |

`Stapel` is established in technical expressions such as `Stapelverarbeitung`. For user-facing downloads, `Nächste Downloads` and `Nächste Downloads automatisch starten` are easier to scan than repeatedly using it alone. Where the log needs a run identifier, `Durchlauf` works and can be qualified as a download run on first use. Keep the one-time and successful-completion conditions in the accompanying hint. `Weniger Speicher` is also ambiguous. `Geringerer Speicherbedarf` says what the preset changes.

## Shared glossary for the first revision

| Concept | English | Romanian | French | German |
| --- | --- | --- | --- | --- |
| Queue | Download queue | Coadă de descărcare | File d’attente | Warteschlange |
| Pending row | Pending | În așteptare | En attente | Wartend |
| Successful row | Saved | Salvat | Enregistré | Gespeichert |
| Finished run | Batch complete | Lot încheiat | Téléchargements terminés | Downloadvorgang abgeschlossen |
| Default folder | Default download folder | Dosar implicit de descărcare | Dossier de téléchargement par défaut | Standardordner für Downloads |
| Merge | Merge PDFs | Combină PDF-uri | Fusionner les PDF | PDFs zusammenführen |
| Export a page range into a new PDF | Extract pages | Extrage pagini | Extraire des pages | Seiten extrahieren |
| Bookmark | Bookmark | Marcaj PDF | Signet | Lesezeichen |
| Activity | Activity log | Jurnal de activitate | Journal d’activité | Aktivitätsprotokoll |

These are proposed house terms. Control captions may be shorter if the immediate context preserves the meaning. For French and Romanian, adapt gender and number to the noun visible on the screen. If the GUI uses **Extract pages**, align help and documentation with it while leaving the flag `--pages` unchanged.

## Other workflow wording to review

| Surface | Recommended clarification |
| --- | --- |
| Queue import and export | Call the file a queue list or a queue JSON file. An export can contain links, custom filenames and paths, including hidden rows. In the import review, label the two folder columns as the one from the file and the one the app will actually use. Preserve the warning that the imported paths were not checked. |
| Next batch and pause | State that automatic start applies once after the current batch finishes successfully and is not paused. Imported rows still require a manual start. The pause action stops new downloads from starting while active downloads continue. Keep these explanations near the controls in all four languages. |
| Bulk filenames | Use **Preview file names** and **Apply names** in English, and match those concepts in every locale. Label the examples as estimates for future downloads. Explain that a number may be added to avoid a collision. Keep `{index}`, `{title}` and `{id}` literal. |
| Diagnostics and completion | Distinguish attempts per request, the per-pass browser time limit and retrying an entire document. In Activity, use one term for the batch selector and entries. For the **Quiet** preset, explain that it disables automatic folder opens and dialogs as well as sound and taskbar alerts. German `Lautlos` and Romanian `Silențios` can suggest sound alone. |

## Runtime and formatting gaps

| Finding | Evidence and recommendation |
| --- | --- |
| English in numeric CLI errors | `python -m scribd_dwlder --lang ro --parallel zero 123`, repeated with `fr` and `de`, returned exit code 2 with `positive integer` inside the translated error. [The validator](../scribd_dwlder/cli.py#L122) passes an English value into a translated template. Translate the full validation message and verify all three positive-integer options with malformed and nonpositive input. Keep CLI flag names unchanged. |
| App-owned dialogs can show English buttons | The filename and failed-link editors call Tkinter `simpledialog.askstring` ([filename](../scribd_dwlder/gui/application.py#L995), [failed link](../scribd_dwlder/gui/details.py#L70)). Python 3.12.10’s button implementation hardcodes `OK` and `Cancel`. Supply translated captions in app-owned dialogs. Treat OS-provided dialog buttons as a separate check, since they may follow the operating system. |
| Plural endings are hardcoded | `gui.file_stats` rendered `1 pages`, `1 pagini`, `1 pages` and `1 Seiten`. `doc.fonts_log` and similar templates use `font(s)`, `font(uri)` and other mechanical suffixes. Use count labels in dense views and language-aware variants in sentences. Test 0, 1, 2, 19, 20, 21 and 101, including Romanian’s `de` distinction. See [Unicode CLDR’s plural rules][cldr-plurals]. |
| Decimal displays use a period in every locale | The formatting method in [i18n.py](../scribd_dwlder/i18n.py#L65) uses Python format strings. All four catalogs have eight fixed-point templates. French, Romanian and German prose should display `1,25` where English displays `1.25`. Apply locale-aware display formatting to sizes, elapsed times and percentages, including space before unit symbols as appropriate. Keep the literal syntax of inputs such as `1-3,5,8-`. See [Unicode CLDR number formatting][cldr-numbers]. |
| Displayed size units disagree with the calculation | The [core](../scribd_dwlder/core.py#L566) and [CLI](../scribd_dwlder/cli.py#L440) divide byte counts by 1,048,576. These values and the per-asset limit are called MB or Mo in some catalog entries. Use MiB or Mio for the binary values, consistently with existing document budgets and queue-file limits. Alternatively, change the calculation where the product deliberately displays decimal MB or Mo. Preserve storage limits, settings and public API fields when correcting display copy. See [NIST’s binary-prefix definitions][nist]. |
| Some CLI help overstates or understates behavior | The default folder resolver [tries Downloads, Documents and then the home folder](../scribd_dwlder/filesystem.py#L47). French `Téléchargements` is a natural display term, but help should describe the actual fallback or give the resolved default. The `--browser` help omits Brave, which [browser discovery supports](../scribd_dwlder/browser.py#L65). Core missing-browser help and the GUI chooser caption are also narrower than discovery. Explain which browsers the app can use without renaming executables, flags or environment variables. |
| Older diagnostics can stay in the earlier language | The [user guide](../README.md#settings-and-privacy) already documents this. Preserve retained Activity and worker text. Translate app-authored labels around it, and use a localized summary before raw OS or library errors where it helps. Python launcher fallbacks are English if the catalog cannot be imported. The separate [Windows launcher](<../Scribd Downloader.vbs>) has localized strings selected by `SCRIBD_LANG`, with fewer accepted aliases than Python. Test the existing language mechanism and state any limits before claiming full startup localization. |

## Recommended implementation order

1. **Match wording to behavior.** Update queue-wide and selected actions, successful status and cleanup, log masking, history retention, file reveal and the PDF review. Compare each wording change to the actual click outcome. Update documented labels in the README as part of a future copy change.
2. **Apply the glossary in each language.** Begin with the English copy where ambiguity affects all four catalogs, then edit each locale in context. Do a separate Romanian reading pass for agreement and natural phrasing, a French pass for terminology and typography, and a German pass for voice and compounds. Preserve flags, filenames used as technical identifiers, placeholder syntax and examples containing valid commands.
3. **Fix gaps in rendering.** Add localized validation and app-dialog buttons, then handle counts, number formatting and display units. Use count-label rewrites where they read naturally and limit code changes. Where full sentences need plurals, use locale-specific variants and test the real formatted output.
4. **Verify with people and with the UI.** Ask one native reader per translated locale to predict what a labeled control does before clicking. Cover the filtered versus selected queue, draft versus pending-only start, cleanup with one saved PDF, failed-link repair, choosing a moved PDF, page extraction and merging, and reviewing a masked log. Then check keyboard flows, wrapping and truncation in longer dialogs at 96, 120 and 144 DPI. Preserve the existing automated structure and add assertions for the runtime gaps.

## Verification and limits

- Catalog integrity and formatting were checked with [test_i18n.py](../tests/test_i18n.py) and a separate inventory of the four source dictionaries. The dedicated localization cases are part of the focused run below.
- The combined offline run covered localization, CLI, launcher, GUI presentation, real Tk widgets, queue filtering, queue transfer, PDF Actions and batch journeys. It first reported **132 passes and 32 passing subtests**, with no skips. One hard-link setup was denied and two Windows Script Host subtests timed out under the sandbox. Both affected tests passed on the unrestricted rerun, which reported **2 passes and 4 passing subtests**. A separate non-GUI run of localization, CLI, launcher and presentation tests also passed **71 tests and 36 subtests**.
- Reproduced help output, invalid integer and unknown-argument behavior in every language on Python 3.12.10. Cross-checked core and GUI count and unit formatting and inspected the app-owned text dialogs. Tested queue and dialog fit through the existing Windows Tk suites. This was not a manual visual tour of every screen or a native-speaker usability study.
- Checked repository link targets and anchors. External references are included for terminology and formatting. Their live availability could not be confirmed in this run.
- No live Scribd downloads, Chromium integration tests, macOS or Linux desktop checks, or packaged Windows ZIP rebuild were needed for this report. No application code, catalogs, version or published assets changed.

[adobe-ro-merge]: https://www.adobe.com/ro/acrobat/how-to/merge-combine-pdf-files-online.html
[adobe-ro-extract]: https://www.adobe.com/ro/acrobat/online/extract-pdf-pages.html
[adobe-fr]: https://www.adobe.com/fr/learn/acrobat/web/combine-merge-split-extract-pdf-files
[adobe-de]: https://www.adobe.com/de/acrobat/online/merge-pdf.html
[oqlf]: https://vitrinelinguistique.oqlf.gouv.qc.ca/22039/la-typographie/espacement/espacement-avant-et-apres-les-signes-de-ponctuation-et-les-symboles
[cldr-plurals]: https://www.unicode.org/cldr/charts/44/supplemental/language_plural_rules.html
[cldr-numbers]: https://www.unicode.org/reports/tr35/tr35-numbers.html
[nist]: https://pml.nist.gov/cuu/Units/binary.html
