from __future__ import annotations

import shutil
import sqlite3
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


@contextmanager
def sqlite_snapshot_copy(source_db: Path) -> Generator[Path, None, None]:
    """Yield a consistent SQLite snapshot without opening the source database."""
    source_db = Path(source_db)
    if not source_db.is_file():
        raise FileNotFoundError(f"SQLite database is unavailable: {source_db.name}")

    with tempfile.TemporaryDirectory(prefix="e2e-sqlite-snapshot-") as temp_root:
        temp_dir = Path(temp_root)
        copied_db = temp_dir / source_db.name
        shutil.copy2(source_db, copied_db)
        for suffix in ("-wal", "-shm"):
            source_sidecar = Path(f"{source_db}{suffix}")
            if source_sidecar.exists():
                shutil.copy2(source_sidecar, Path(f"{copied_db}{suffix}"))

        snapshot_db = temp_dir / "snapshot.sqlite3"
        copied_connection = sqlite3.connect(copied_db, timeout=5)
        snapshot_connection = sqlite3.connect(snapshot_db, timeout=5)
        try:
            copied_connection.backup(snapshot_connection)
        finally:
            snapshot_connection.close()
            copied_connection.close()
        yield snapshot_db


@contextmanager
def sqlite_snapshot_session(source_db: Path) -> Generator[Session, None, None]:
    with sqlite_snapshot_copy(source_db) as snapshot_db:
        engine = create_engine(
            f"sqlite:///{snapshot_db}",
            connect_args={"check_same_thread": False},
        )
        session = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=engine,
        )()
        try:
            yield session
        finally:
            session.close()
            engine.dispose()
