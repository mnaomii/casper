import os
import time
from pathlib import Path

import pytest

import purge

DAY = 86400


def make(path: Path, age_days: float, size: int = 10) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    mtime = time.time() - age_days * DAY
    os.utime(path, (mtime, mtime))
    return path


def setup_tree(root: Path) -> dict:
    files = {
        "old_data": make(root / "data" / "events-20240101.jsonl", 40, 100),
        "new_data": make(root / "data" / "events-new.jsonl", 1, 50),
        "old_rec": make(root / "recordings" / "old.jsonl", 31, 200),
        "keep_rec": make(root / "recordings" / "keep.jsonl", 29, 70),
        "gitkeep": make(root / "data" / ".gitkeep", 100, 5),
        "notes": make(root / "data" / "notes.txt", 100, 5),
    }
    return files


def test_purge_deletes_only_old_jsonl(tmp_path):
    f = setup_tree(tmp_path)
    assert purge.purge(tmp_path, 30) == (2, 100 + 200)
    assert not f["old_data"].exists() and not f["old_rec"].exists()
    for key in ("new_data", "keep_rec", "gitkeep", "notes"):
        assert f[key].exists()


def test_dry_run_deletes_nothing(tmp_path):
    f = setup_tree(tmp_path)
    assert purge.purge(tmp_path, 30, dry_run=True) == (2, 300)
    assert all(p.exists() for p in f.values())


def test_missing_recordings_dir_ok(tmp_path):
    make(tmp_path / "data" / "events-old.jsonl", 40, 7)
    assert purge.purge(tmp_path, 30) == (1, 7)


def test_days_zero_is_argparse_error():
    with pytest.raises(SystemExit) as exc:
        purge.main(["--days", "0"])
    assert exc.value.code == 2


def test_main_prints_summary(tmp_path, capsys):
    setup_tree(tmp_path)
    assert purge.main(["--root", str(tmp_path), "--days", "30"]) == 0
    assert "purged 2 file(s)" in capsys.readouterr().out


def test_main_dry_run_output(tmp_path, capsys):
    setup_tree(tmp_path)
    assert purge.main(["--root", str(tmp_path), "--days", "30", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "would purge data/events-20240101.jsonl" in out
    assert "would purge 2 file(s), 300 bytes" in out


def test_symlink_outside_root_is_skipped(tmp_path):
    outside = tmp_path / "outside"
    target = make(outside / "secret.jsonl", 60, 40)
    root = tmp_path / "repo"
    (root / "data").mkdir(parents=True)
    try:
        os.symlink(target, root / "data" / "link.jsonl")
        os.symlink(outside, root / "recordings")  # symlinked dir
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this OS/user")

    assert purge.purge(root, 30) == (0, 0)
    assert target.exists()
    assert (root / "data" / "link.jsonl").is_symlink()


def test_permission_error_prints_skip(tmp_path, monkeypatch, capsys):
    f = make(tmp_path / "data" / "busy.jsonl", 40, 9)

    def locked(self, *args, **kwargs):
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "unlink", locked)
    assert purge.purge(tmp_path, 30) == (0, 0)
    out = capsys.readouterr().out
    assert "skip data/busy.jsonl: in use" in out
    assert "purged 0 file(s), 0 bytes" in out
    assert f.exists()
