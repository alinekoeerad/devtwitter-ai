"""Restore SQLite DB and Qdrant collection snapshot from a Google Colab backfill bundle (.zip)."""

import argparse
import sqlite3
import sys
import zipfile
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings


def restore_bundle(bundle_path: Path) -> None:
    settings = get_settings()
    if not bundle_path.exists():
        raise FileNotFoundError(f"Bundle not found: {bundle_path}")

    db_target = Path(settings.sqlite_db_path)
    if not db_target.is_absolute():
        db_target = BACKEND_DIR / db_target
    db_target.parent.mkdir(parents=True, exist_ok=True)

    snapshot_bytes: bytes | None = None
    snapshot_name = "collection.snapshot"

    with zipfile.ZipFile(bundle_path, "r") as zf:
        for name in zf.namelist():
            if name.endswith("devtwitter.db"):
                # Remove stale WAL/SHM sidecars before replacing DB
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(f"{db_target}{suffix}")
                    if sidecar.exists():
                        sidecar.unlink()
                db_target.write_bytes(zf.read(name))
                print(f"Restored SQLite DB -> {db_target}")
            elif name.endswith(".snapshot"):
                snapshot_name = Path(name).name
                snapshot_bytes = zf.read(name)

    if snapshot_bytes is None:
        raise RuntimeError("No Qdrant .snapshot file found inside the bundle.")

    upload_url = (
        f"{settings.qdrant_url.rstrip('/')}/collections/"
        f"{settings.qdrant_collection_name}/snapshots/upload?priority=snapshot"
    )
    print(f"Uploading {snapshot_name} ({len(snapshot_bytes) / (1024 * 1024):.1f} MB) to {upload_url}...")
    with httpx.Client(timeout=180.0) as client:
        resp = client.post(
            upload_url,
            files={"snapshot": (snapshot_name, snapshot_bytes, "application/octet-stream")},
        )
        resp.raise_for_status()

        info_resp = client.get(
            f"{settings.qdrant_url.rstrip('/')}/collections/{settings.qdrant_collection_name}"
        )
        info_resp.raise_for_status()
        points_count = info_resp.json().get("result", {}).get("points_count", 0)

    conn = sqlite3.connect(str(db_target))
    posts_count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    url_count = conn.execute("SELECT COUNT(*) FROM url_cache").fetchone()[0]
    media_count = conn.execute("SELECT COUNT(*) FROM media_cache").fetchone()[0]
    conn.close()

    print("\n=== RESTORE COMPLETE ===")
    print(f"SQLite posts:      {posts_count}")
    print(f"SQLite url_cache:  {url_count}")
    print(f"SQLite media_cache:{media_count}")
    print(f"Qdrant points:     {points_count} (collection={settings.qdrant_collection_name})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore SQLite + Qdrant snapshot from Colab zip bundle")
    parser.add_argument("--bundle", required=True, help="Path to devtwitter_backfill_bundle.zip")
    args = parser.parse_args()
    restore_bundle(Path(args.bundle))


if __name__ == "__main__":
    main()
