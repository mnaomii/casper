"""Retention purge for event logs and recordings (card D5.3, contract 18.7).

Deletes ``*.jsonl`` files older than N days (mtime) under ``data/`` and ``recordings/``.

Usage (repo root):
    python tools/purge.py --days 30
    python tools/purge.py --days 30 --dry-run
    python tools/purge.py --days 7 --dirs data
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

SECONDS_PER_DAY = 86400
DEFAULT_DIRS = ("data", "recordings")


def purge(
    root: Path,
    days: int,
    dirs=DEFAULT_DIRS,
    dry_run: bool = False,
    now: float | None = None,
) -> tuple[int, int]:
    """Delete old .jsonl files under root/<dir>. Returns (file_count, byte_count)."""
    root = Path(root).resolve()
    now = time.time() if now is None else now
    cutoff = now - days * SECONDS_PER_DAY
    files = 0
    total = 0

    for name in dirs:
        base = root / name
        if base.is_symlink() or not base.is_dir():
            continue  # missing dir, or a symlink that could lead outside root
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            # never descend into or act on symlinked directories
            dirnames[:] = [d for d in dirnames if not (Path(dirpath) / d).is_symlink()]
            for fname in filenames:
                path = Path(dirpath) / fname
                if not fname.endswith(".jsonl") or path.is_symlink():
                    continue
                try:
                    st = path.stat()
                except OSError:
                    continue
                if st.st_mtime >= cutoff:
                    continue
                try:
                    rel = path.resolve().relative_to(root)
                except ValueError:
                    continue  # resolves outside root: leave it alone
                age = int((now - st.st_mtime) // SECONDS_PER_DAY)
                if dry_run:
                    print(f"would purge {rel.as_posix()} ({age} days old, {st.st_size} bytes)")
                else:
                    try:
                        path.unlink()
                    except PermissionError:
                        print(f"skip {rel.as_posix()}: in use")
                        continue
                    print(f"purge {rel.as_posix()} ({age} days old, {st.st_size} bytes)")
                files += 1
                total += st.st_size

    if dry_run:
        print(f"would purge {files} file(s), {total} bytes")
    else:
        print(f"purged {files} file(s), {total} bytes")
    return files, total


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be an integer, got {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Delete .jsonl files older than N days (retention).")
    parser.add_argument("--days", type=_positive_int, default=30, help="age threshold in days (>= 1, default 30)")
    parser.add_argument("--dry-run", action="store_true", help="only list what would be deleted")
    parser.add_argument("--dirs", nargs="+", default=list(DEFAULT_DIRS), metavar="DIR",
                        help="directories relative to --root (default: data recordings)")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="repo root (default: parent of tools/)")
    args = parser.parse_args(argv)
    purge(args.root, args.days, dirs=tuple(args.dirs), dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
