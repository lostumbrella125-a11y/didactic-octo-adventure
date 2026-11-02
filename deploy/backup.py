"""Backups of the users DB (SQLite), using SQLite's online backup API.

Runs in the `backup` compose service (same image as the backend, same uid, users volume mounted
at /data, backups volume at /backups). Standard library only.

  python backup.py --loop        daily backup at BACKUP_TIME (UTC, HH:MM), keep the newest BACKUP_KEEP
  python backup.py --once        one backup now, then rotate
  python backup.py --list        list backups, newest first
  python backup.py --restore X   replace the users DB with backup X (file name or "latest").
                                 The backend must be stopped (deploy/restore.sh does that).

Backup files: /backups/users-YYYYMMDD-HHMMSS.sqlite. Each one is integrity-checked after writing.
A restore first saves the current DB as /backups/pre-restore-YYYYMMDD-HHMMSS.sqlite (not rotated;
a raw .corrupt copy if the current DB can't be read).
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

USERS_DB = Path(os.environ.get("USERS_DB_PATH", "/data/users.sqlite"))
BACKUP_DIR = Path(os.environ.get("BACKUP_DIR", "/backups"))
KEEP = int(os.environ.get("BACKUP_KEEP", "7"))
BACKUP_TIME = os.environ.get("BACKUP_TIME", "03:30")
PREFIX = "users-"


def log(msg: str) -> None:
    print(f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ} backup: {msg}", flush=True)


def _stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")


def _copy(src: Path, dst: Path) -> None:
    """Consistent copy of a live SQLite DB (WAL-safe), written to a temp file then renamed."""
    tmp = dst.with_name(dst.name + ".tmp")
    tmp.unlink(missing_ok=True)
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=30)
    d = sqlite3.connect(tmp)
    try:
        s.backup(d)
        d.execute("PRAGMA journal_mode=DELETE")  # self-contained file, no -wal/-shm needed
        check = d.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError(f"integrity_check on the copy failed: {check}")
    except BaseException:
        d.close()
        s.close()
        tmp.unlink(missing_ok=True)
        raise
    d.close()
    s.close()
    os.replace(tmp, dst)


def backups() -> list[Path]:
    """Rotated backups, newest first."""
    files = [p for p in BACKUP_DIR.glob(f"{PREFIX}*.sqlite") if p.is_file()]
    return sorted(files, key=lambda p: (p.stat().st_mtime, p.name), reverse=True)


def rotate() -> None:
    for old in backups()[KEEP:]:
        old.unlink()
        log(f"removed old backup {old.name}")


def backup_once() -> Path | None:
    if not USERS_DB.exists():
        log(f"{USERS_DB} does not exist yet (no users?); nothing to back up")
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dst = BACKUP_DIR / f"{PREFIX}{_stamp()}.sqlite"
    n = 1
    while dst.exists():  # several runs in the same second (tests, manual runs)
        dst = BACKUP_DIR / f"{PREFIX}{_stamp()}-{n}.sqlite"
        n += 1
    _copy(USERS_DB, dst)
    log(f"wrote {dst.name} ({dst.stat().st_size} bytes)")
    rotate()
    return dst


def _seconds_until(hhmm: str) -> float:
    h, m = (int(x) for x in hhmm.split(":"))
    now = dt.datetime.now(dt.timezone.utc)
    nxt = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if nxt <= now:
        nxt += dt.timedelta(days=1)
    return (nxt - now).total_seconds()


def loop() -> None:
    log(f"daily backup of {USERS_DB} at {BACKUP_TIME} UTC into {BACKUP_DIR}, keeping {KEEP}")
    while True:
        wait = _seconds_until(BACKUP_TIME)
        log(f"next backup in {wait / 3600:.1f} h")
        time.sleep(wait)
        try:
            backup_once()
        except Exception as e:  # keep the service alive; the next day tries again
            log(f"ERROR: backup failed: {e}")
        time.sleep(61)  # never twice in the same minute


def restore(name: str) -> None:
    if name == "latest":
        found = backups()
        if not found:
            sys.exit(f"no backups in {BACKUP_DIR}")
        src = found[0]
    else:
        src = BACKUP_DIR / Path(name).name
    if not src.is_file():
        sys.exit(f"backup not found: {src}")
    con = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    try:
        check = con.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        con.close()
    if check != "ok":
        sys.exit(f"refusing to restore {src.name}: integrity_check says {check}")

    if USERS_DB.exists():
        safety = BACKUP_DIR / f"pre-restore-{_stamp()}.sqlite"
        try:
            _copy(USERS_DB, safety)
            log(f"saved the current DB as {safety.name}")
        except Exception as e:  # a corrupt current DB can't be copied; keep the raw file instead
            raw = safety.with_suffix(".corrupt")
            shutil.copyfile(USERS_DB, raw)  # different volume: copy, not rename
            log(f"current DB unreadable ({e}); kept a raw copy as {raw.name}")
    for suffix in ("", "-wal", "-shm", "-journal"):
        Path(f"{USERS_DB}{suffix}").unlink(missing_ok=True)
    _copy(src, USERS_DB)
    log(f"restored {USERS_DB} from {src.name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--loop", action="store_true")
    g.add_argument("--once", action="store_true")
    g.add_argument("--list", action="store_true")
    g.add_argument("--restore", metavar="NAME")
    a = ap.parse_args()
    if a.loop:
        loop()
    elif a.once:
        backup_once()
    elif a.list:
        for p in backups():
            print(f"{p.name}\t{p.stat().st_size}\t"
                  f"{dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}")
    else:
        restore(a.restore)


if __name__ == "__main__":
    main()
