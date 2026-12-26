Scribd PDF Downloader for Windows
=================================

Installation
------------
1. Extract the entire ZIP archive to a folder you can keep, such as
   Documents\ScribdPDFDownloader. Do not run the executable from inside ZIP.
2. Open ScribdPDFDownloader.exe to start the graphical interface.
3. Keep the _internal folder and all other extracted files beside the executable.

Python and Python packages are included. No Python installation or pip command
is required. Microsoft Edge, Google Chrome, Chromium, or Brave is still needed
for documents that require browser rendering. Image-only documents do not need
a browser.

Command line
------------
Open PowerShell in the extracted folder, then run:

    .\ScribdDownloaderCLI.exe --help

Example:

    .\ScribdDownloaderCLI.exe "https://www.scribd.com/document/DOCUMENT_ID/Title" -o "$HOME\Downloads"

User data
---------
Settings are stored in %APPDATA%\ScribdPDFDownloader. The browser rendering
profile is stored under %LOCALAPPDATA%\ScribdPDFDownloader. Downloaded PDFs go
to your chosen output folder. Updating the program folder does not remove them.

Windows security
----------------
This release is not commercially code-signed. Windows SmartScreen may show an
"Unknown publisher" warning. Verify the ZIP against the SHA-256 checksum file
published with the release and download only from the project's GitHub Releases
page.

Source and license
------------------
Source code and the corresponding source archive are available from:
https://github.com/QuantumCheckmate/scribd-dwlder

The application is licensed under GNU AGPL-3.0-only. See LICENSE. Third-party
license notices and installed license texts are included under THIRD_PARTY_NOTICES.md
and the licenses folder.
