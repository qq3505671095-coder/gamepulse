"""Helpers for storing gamepulse.db as a checksummed gzip asset in GitHub Releases."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from .collect import today_china
from .paths import DB_PATH, load_config


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def pack_db(db_path: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    gz_path = out_dir / "gamepulse.db.gz"
    sha_path = out_dir / "gamepulse.db.gz.sha256"
    with db_path.open("rb") as src, gzip.open(gz_path, "wb", compresslevel=9) as dst:
        shutil.copyfileobj(src, dst)
    digest = sha256_file(gz_path)
    sha_path.write_text(f"{digest}  gamepulse.db.gz\n", encoding="utf-8")
    return {
        "db_bytes": db_path.stat().st_size,
        "gz_bytes": gz_path.stat().st_size,
        "sha256": digest,
        "gz_path": str(gz_path),
        "sha_path": str(sha_path),
    }


def unpack_db(gz_path: Path, sha_path: Path, db_path: Path) -> dict:
    expected = sha_path.read_text(encoding="utf-8").strip().split()[0].lower()
    actual = sha256_file(gz_path).lower()
    if expected != actual:
        raise ValueError(f"SHA256 mismatch: expected {expected}, got {actual}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_suffix(".db.tmp")
    with gzip.open(gz_path, "rb") as src, tmp_path.open("wb") as dst:
        shutil.copyfileobj(src, dst)
    tmp_path.replace(db_path)
    return {"db_bytes": db_path.stat().st_size, "sha256": actual, "verified": True}


def check_today_complete(db_path: Path) -> dict:
    cfg = load_config()
    expected_games = len(cfg["games"])
    target_date = today_china()
    if not db_path.exists():
        return {"complete": False, "date": target_date, "count": 0, "expected": expected_games}
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT COUNT(DISTINCT app_id) FROM player_snapshots WHERE snapshot_date = ?",
            (target_date,),
        ).fetchone()
        count = int(row[0]) if row else 0
    finally:
        conn.close()
    return {
        "complete": count >= expected_games,
        "date": target_date,
        "count": count,
        "expected": expected_games,
    }


def check_staleness(db_path: Path, max_hours: float = 26.0) -> dict:
    now = datetime.now(timezone.utc)
    if not db_path.exists():
        return {"stale": True, "age_hours": None, "latest_captured_at": None, "max_hours": max_hours}
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute("SELECT MAX(captured_at) FROM player_snapshots").fetchone()
        latest = row[0] if row else None
    finally:
        conn.close()
    if not latest:
        return {"stale": True, "age_hours": None, "latest_captured_at": None, "max_hours": max_hours}
    dt = datetime.fromisoformat(str(latest).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    age_hours = (now - dt).total_seconds() / 3600.0
    return {
        "stale": age_hours > max_hours,
        "age_hours": round(age_hours, 2),
        "latest_captured_at": dt.isoformat(),
        "max_hours": max_hours,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="GamePulse DB Release asset helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pack = sub.add_parser("pack")
    p_pack.add_argument("--db", default=str(DB_PATH))
    p_pack.add_argument("--out", required=True)

    p_unpack = sub.add_parser("unpack")
    p_unpack.add_argument("--gz", required=True)
    p_unpack.add_argument("--sha", required=True)
    p_unpack.add_argument("--db", default=str(DB_PATH))

    p_today = sub.add_parser("check-today")
    p_today.add_argument("--db", default=str(DB_PATH))

    p_stale = sub.add_parser("check-stale")
    p_stale.add_argument("--db", default=str(DB_PATH))
    p_stale.add_argument("--max-hours", type=float, default=26.0)

    args = parser.parse_args()
    if args.cmd == "pack":
        print(json.dumps(pack_db(Path(args.db), Path(args.out)), ensure_ascii=False))
    elif args.cmd == "unpack":
        print(json.dumps(unpack_db(Path(args.gz), Path(args.sha), Path(args.db)), ensure_ascii=False))
    elif args.cmd == "check-today":
        info = check_today_complete(Path(args.db))
        print(json.dumps(info, ensure_ascii=False))
        sys.exit(0 if info["complete"] else 1)
    elif args.cmd == "check-stale":
        info = check_staleness(Path(args.db), args.max_hours)
        print(json.dumps(info, ensure_ascii=False))
        sys.exit(1 if info["stale"] else 0)


if __name__ == "__main__":
    main()
