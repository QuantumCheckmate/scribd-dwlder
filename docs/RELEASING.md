# Releasing Scribd PDF Downloader

A push to main builds a Windows candidate. **Pushing a v-prefixed tag can
publish binaries immediately.** The [Windows package workflow](../.github/workflows/windows-release.yml)
waits for its own build. The [Tests workflow](../.github/workflows/tests.yml)
runs independently. Check both on the same main commit before tagging.
Use a branch for manual verification. Running the workflow on an existing
release tag can overwrite public assets and notes.

## Prepare the candidate

- [ ] Review changes since the last published tag. Match fixes to regression
  tests, record skips and known limitations, and describe upgrade and rollback
  steps in the [changelog](../CHANGELOG.md#upgrade-and-rollback).
- [ ] Set the version in `scribd_dwlder/__init__.py`. Keep the dynamic version
  in `pyproject.toml`. Check the changelog, [Windows notes](../packaging/windows/RELEASE_NOTES.md),
  versioned links, CLI output and intended tag against that version.
- [ ] Run the [focused tests](../CONTRIBUTING.md#test-map) and all
  [contributor checks](../CONTRIBUTING.md#checks) in a development environment.
  Check `git diff --check` before committing. The distribution check runs the
  installed CLI outside the checkout. Keep automated fixtures offline.
- [ ] After merging, record the full main commit ID and links to both passing
  workflow runs. Inspect the platform matrix, coverage, real Tk and Chromium
  results, frozen application tests and artifact validation.

## Verify the exact source

Use a disposable, clean checkout of that commit on Windows x64 with a fresh
Python 3.12 virtual environment, Tk and Edge or Chromium. The builder replaces
previous output under `dist/windows`. Keep older archives in a separate location.
Run the following blocks in the same PowerShell 7.4+ session at the repository
root. Stop on any error. Supply the reviewed commit and version independently.

~~~powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$revision = Read-Host 'Full reviewed main commit (40 hex digits)'
$version = Read-Host 'New version (major.minor.patch)'
if ($revision -cnotmatch '^[a-f0-9]{40}$' -or $version -notmatch '^\d+\.\d+\.\d+$') {
    throw 'Invalid revision or version'
}
$tag = "v$version"
function Confirm-ReleaseSource {
    git fetch origin --tags
    if ((git status --porcelain) -or (git rev-parse HEAD) -ne $revision -or
        (git rev-parse origin/main) -ne $revision) { throw 'Check the tree and revision' }
    if ((git tag --list $tag) -or (git ls-remote --tags origin "refs/tags/$tag")) {
        throw 'Tag already exists'
    }
}
Confirm-ReleaseSource
~~~

## Build and test Windows x64

~~~powershell
python -m pip install --require-hashes -r packaging/windows/requirements-release.lock
python -m pip install --no-deps -e ".[dev,packaging]"
python -m scribd_dwlder --version
scribd-downloader --version
$env:SCRIBD_REQUIRED_BROWSER = '1'
$env:SCRIBD_REQUIRE_TK = '1'
python -m pytest -q tests/test_browser_integration.py tests/test_gui_widgets.py
python packaging/windows/build.py
python packaging/windows/smoke_test.py
python packaging/windows/validate_release.py --directory dist/windows --tag $tag --revision $revision
$metadata = Get-Content -Raw dist/windows/release-metadata.json | ConvertFrom-Json
$extract = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
Expand-Archive -LiteralPath (Join-Path dist/windows $metadata.archive) -DestinationPath $extract
python packaging/windows/smoke_test.py --bundle (Join-Path $extract 'ScribdPDFDownloader')
~~~

- [ ] Confirm both CLI versions and the generated tag. Verify the frozen GUI,
  CLI and offline PDF fixture in the build folder and extracted ZIP.
- [ ] Use isolated settings to test `run.py`, the VBS launcher and both executables.
  Exercise pause, resume, selected cancellation, retry, close while busy,
  language changes, persistence, merge and page export. Check upgrades and
  rollback with copies of settings.
- [ ] Inspect page order, clipping, selectable text, images, transparency,
  bookmarks and links. Check for stray files and browser processes after
  success, failure, timeout and cancellation.
- [ ] Record any unverified scenarios. Keep live checks outside CI and use only
  documents you have permission to download. Keep personal data and documents
  out of Git.

## Publish an approved tag

Review the evidence with the maintainer and obtain approval for this version
and commit. Confirm the remote points to the intended repository. Recheck the
source, create the annotated tag and inspect its target before pushing.

~~~powershell
git remote get-url origin
Confirm-ReleaseSource
git tag -a $tag $revision -m "Scribd PDF Downloader $tag"
git show --no-patch $tag
~~~

Run this separate publication command only after verifying the displayed commit.

~~~powershell
git push origin "refs/tags/$tag"
~~~

## Verify the public downloads

Watch both tag workflows. Confirm the Windows build, archive validation,
extracted smoke test, artifact upload and **Publish GitHub Release** job
succeeded. Inspect the public title, notes, unsigned-executable warning,
source archives and exact Windows asset names. Use GitHub CLI to download
both published files into a fresh folder.

~~~powershell
gh release view $tag --json name,url,assets,isDraft,isPrerelease
$public = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
gh release download $tag --dir $public --pattern $metadata.archive --pattern $metadata.checksum
$zip = Join-Path $public $metadata.archive
$digest = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
$record = (Get-Content -Raw (Join-Path $public $metadata.checksum)).Trim() -split '\s+'
if ($record.Count -ne 2 -or $record[0] -ne $digest -or $record[1] -cne $metadata.archive) {
    throw 'Public checksum or filename mismatch'
}
Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $public 'unpacked')
$bundle = Join-Path $public 'unpacked/ScribdPDFDownloader'
& (Join-Path $bundle 'ScribdDownloaderCLI.exe') --version
python packaging/windows/smoke_test.py --bundle $bundle
~~~

Check the displayed version and the source revision in the extracted
`BUILD-INFO.json`. Record the release URL, tag, commit, run links, public SHA-256,
smoke results and remaining limitations. Keep the evidence before disposing
of the checkout and temporary folders.

## Recover from a failure

- **Before tagging**, fix or revert the responsible change and repeat the
  checks on the new commit. Keep unverified local builds out of releases.
- **If the tag build fails**, check whether publication already happened.
  Retrying can replace existing assets. Keep public tags immutable and get
  explicit approval before replacing a published binary.
- **If a release is faulty**, document symptoms and affected versions. Point
  users to the last verified release and explain how to preserve PDFs and
  back up settings. Test recovery on copies. Add a regression and publish the
  correction under a new version.
