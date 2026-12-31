Scribd PDF Downloader for Windows
=================================

Installation
------------
1. Verify the ZIP checksum as described below. Extract the entire archive to
   a new folder. Do not run the executable from inside the ZIP.
2. Open ScribdPDFDownloader.exe to start the graphical interface.
3. Keep the _internal folder and all other extracted files beside the executable.

Python and Python packages are included. No Python installation or pip command
is required. Microsoft Edge, Google Chrome, Chromium, or Brave is still needed
for documents that need HTML layout or selectable text. A full-page scan can
be saved directly when the app validates the image.

First download
--------------
Paste links into Document links, choose a shared save folder and select Add
to queue. Download pending starts all pending rows, including any hidden by a
filter. Use Download selected for specific rows. Queue cleanup leaves saved
PDFs on disk. Double-click a saved row to open its PDF. For transfer, recovery
and PDF actions, see README.md in this folder.

Help
----
Open Help beside Settings for offline guides and the control reference.
Press F1 for the focused control. Review dialogs show help in place.
Press Tab to reach the Help text, then use the arrow or page keys to scroll.

Command line
------------
Open PowerShell in the extracted folder to check the version and options.

    .\ScribdDownloaderCLI.exe --version
    .\ScribdDownloaderCLI.exe --help

Replace the sample ID with a public document you have permission to save.

    .\ScribdDownloaderCLI.exe 204300289 -o "$HOME\Downloads"

User data
---------
The default settings file is %APPDATA%\ScribdPDFDownloader\settings.json.
The browser uses %LOCALAPPDATA%\ScribdPDFDownloader\browser-profile. PDFs go
to your chosen folder. Settings, queue exports and logs may contain private
links and paths. Review them before sharing.

Before upgrading, close the app, back up settings.json and keep the previous
installation. Extract the new version separately. To roll back, close the new
version and restore the earlier settings copy before opening the old version.
When you restart unfinished downloads, each document starts from the beginning.

Windows security
----------------
This release is not commercially code-signed. Windows SmartScreen may show an
"Unknown publisher" warning. Verify the ZIP against the SHA-256 checksum file
published with the release and download only from the project's GitHub Releases
page. In the download folder, run Get-FileHash -Algorithm SHA256 followed
by the ZIP filename in PowerShell. Compare the result with the first value in
the matching .zip.sha256 file. Stop if they differ.

Source and license
------------------
Find the matching source archive on the release page for the version shown
in BUILD-INFO.json. That file also identifies the exact source revision.
https://github.com/QuantumCheckmate/scribd-dwlder/releases

The application is licensed under GNU AGPL-3.0-only. See LICENSE. Third-party
license notices and installed license texts are included under THIRD_PARTY_NOTICES.md
and the licenses folder.
