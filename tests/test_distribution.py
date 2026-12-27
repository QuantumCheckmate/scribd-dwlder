from __future__ import annotations

import importlib.util
import os
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_distributions", ROOT / "packaging" / "check_distributions.py"
)
assert SPEC is not None and SPEC.loader is not None
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


def test_sdist_extraction_accepts_a_symlinked_parent(tmp_path):
    archive = tmp_path / "source.tar.gz"
    with tarfile.open(archive, "w:gz") as output:
        directory = tarfile.TarInfo("package-1.0")
        directory.type = tarfile.DIRTYPE
        output.addfile(directory)
        payload = b"print('ok')\n"
        script = tarfile.TarInfo("package-1.0/run.py")
        script.size = len(payload)
        import io

        output.addfile(script, io.BytesIO(payload))

    actual = tmp_path / "private"
    actual.mkdir()
    alias = tmp_path / "var"
    try:
        os.symlink(actual, alias, target_is_directory=True)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"directory symlinks are unavailable: {exc}")

    extracted = CHECK.extract_sdist(archive, alias / "source")

    assert (extracted / "run.py").read_text(encoding="utf-8") == "print('ok')\n"


@pytest.mark.parametrize("name", ["scribd_dwlder/gui/widgets.py", "scribd_dwlder/locales/ro.py",
                                  "packaging/windows/notices/sources.json"])
def test_missing_distribution_member_names_the_omission(name):
    with pytest.raises(RuntimeError, match=name):
        CHECK.check_members("test archive", {"LICENSE"}, {"LICENSE", name})
