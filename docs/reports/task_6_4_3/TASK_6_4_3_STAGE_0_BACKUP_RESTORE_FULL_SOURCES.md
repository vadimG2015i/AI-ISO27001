# TASK 6.4.3 Stage 0 Full Sources

## `src/iso_assistant/db/connection.py` (diagnostics and backup/restore helpers)

```python
        inspector = inspect(eng)
        if not inspector.has_table("audit_logs"):
            return None
        if eng.dialect.name == "sqlite":
            with eng.connect() as conn:
                rows = conn.execute(text("PRAGMA foreign_key_list('audit_logs')")).fetchall()
            # PRAGMA foreign_key_list columns: id, seq, table, from, to, on_update, on_delete, match
            for row in rows:
                from_col = row[3]
                to_table = row[2]
                if str(from_col) == "project_id" and str(to_table) == "projects":
                    on_delete = row[6]
                    return str(on_delete).upper() if on_delete is not None else None
            return None
        for fk in inspector.get_foreign_keys("audit_logs"):
            constrained = fk.get("constrained_columns") or []
            if "project_id" in constrained and fk.get("referred_table") == "projects":
                opts = fk.get("options") or {}
                on_delete = opts.get("ondelete")
                return str(on_delete).upper() if on_delete else None
    except Exception:  # noqa: BLE001 - diagnostics/inspection must be read-only and resilient
        return None
    return None


def get_database_diagnostics(eng: Engine | None = None) -> dict[str, Any]:
    """Collects read-only SQLite database integrity and schema diagnostics.

    Does not modify data or schema.
    """
    eng = eng or engine
    report: dict[str, Any] = {
        "dialect": eng.dialect.name,
        "database_url": str(eng.url).replace(eng.url.password or "", "***") if eng.url.password else str(eng.url),
        "integrity_check": [],
        "foreign_key_check": [],
        "foreign_keys_enabled": None,
        "journal_mode": None,
        "busy_timeout_ms": None,
        "tables": [],
        "audit_logs_project_fk_ondelete": None,
        "issues": [],
    }
    try:
        inspector = inspect(eng)
        report["tables"] = sorted(inspector.get_table_names())
    except Exception as exc:  # noqa: BLE001 - diagnostics must not raise on partial inspection failures
        report["issues"].append(f"table_inspection_failed:{type(exc).__name__}")

    try:
        with eng.connect() as conn:
            if eng.dialect.name == "sqlite":
                report["foreign_keys_enabled"] = conn.execute(text("PRAGMA foreign_keys")).scalar()
                report["journal_mode"] = conn.execute(text("PRAGMA journal_mode")).scalar()
                report["busy_timeout_ms"] = conn.execute(text("PRAGMA busy_timeout")).scalar()
                report["integrity_check"] = [str(r[0]) for r in conn.execute(text("PRAGMA integrity_check")).fetchall()]
                report["foreign_key_check"] = [str(tuple(r)) for r in conn.execute(text("PRAGMA foreign_key_check")).fetchall()]
            else:
                report["integrity_check"] = ["skipped_non_sqlite"]
                report["foreign_key_check"] = ["skipped_non_sqlite"]
    except Exception as exc:  # noqa: BLE001 - diagnostics must not raise on partial inspection failures
        report["issues"].append(f"pragma_check_failed:{type(exc).__name__}")

    report["audit_logs_project_fk_ondelete"] = get_audit_logs_fk_ondelete(eng)
    if report["audit_logs_project_fk_ondelete"] and str(report["audit_logs_project_fk_ondelete"]).upper() == "CASCADE":
        report["issues"].append(
            "audit_logs.project_id uses ON DELETE CASCADE; audit history durability is not guaranteed by schema"
        )
    if report["integrity_check"] and report["integrity_check"] not in (["ok"], ["skipped_non_sqlite"]):
        report["issues"].append("sqlite_integrity_check_failed")
    if report["foreign_key_check"] and report["foreign_key_check"] != ["skipped_non_sqlite"]:
        report["issues"].append("sqlite_foreign_key_check_violations")
    return report


def _resolve_sqlite_db_path(eng: Engine | None = None) -> Path | None:
    eng = eng or engine
    if eng.dialect.name != "sqlite":
        return None
    db = eng.url.database
    if not db or db == ":memory:":
        return None
    return Path(db).expanduser()


def backup_sqlite_database(destination: str | Path, eng: Engine | None = None, *, overwrite: bool = False) -> Path:
    """Creates a safe SQLite backup copy using sqlite3 backup API.

    Read-only with respect to source data. For file-backed SQLite databases this
    uses the online backup API which is WAL-aware. Destination must not be the
    source path. In-memory databases are not supported.
    """
    eng = eng or engine
    src_path = _resolve_sqlite_db_path(eng)
    if src_path is None:
        raise ValueError("SQLite file backup is only supported for file-backed sqlite databases.")
    src_resolved = src_path.resolve()
    dest_path = Path(destination).expanduser().resolve()
    if dest_path == src_resolved:
        raise ValueError("Backup destination must differ from source database path.")
    if dest_path.exists() and not overwrite:
        raise FileExistsError(f"Backup destination already exists: {dest_path}")
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    # Prefer sqlite3 online backup API for consistency (WAL-aware).
    src_conn = sqlite3.connect(f"file:{src_resolved}?mode=ro", uri=True, timeout=30)
    try:
        dst_conn = sqlite3.connect(str(dest_path), timeout=30)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()
    return dest_path


def restore_sqlite_database_backup(backup_path: str | Path, destination: str | Path, *, overwrite: bool = False) -> Path:
    """Restores a SQLite backup copy to a destination path.

    This is a file copy helper for controlled recovery workflows. It does not run
    against a live production database unless the operator explicitly targets it.
    Callers should stop application processes before restoring over an active DB.
    """
    src = Path(backup_path).expanduser().resolve()
    dest = Path(destination).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Backup file not found: {src}")
    if src == dest:
        raise ValueError("Backup and restore paths must differ.")
    if dest.exists() and not overwrite:
        raise FileExistsError(f"Restore destination already exists: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # WAL/SHM sidecars from destination may be stale after restore.
    for sidecar in (Path(str(dest) + "-wal"), Path(str(dest) + "-shm")):
        if sidecar.exists():
            sidecar.unlink()
    shutil.copy2(src, dest)
    return dest
```

## `tests/unit/test_task_05_5_db_integrity.py` (backup/restore tests)

```python
class TestSQLiteBackupRestore:
    def test_backup_and_restore_preserve_data_and_audit_records(self, tmp_path):
        src_path = tmp_path / "source.db"
        eng = create_engine(f"sqlite:///{src_path}")
        Session = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        db = Session()
        try:
            Base.metadata.create_all(eng)
            project = Project(name="P", organization_name="O")
            db.add(project)
            db.commit()
            db.refresh(project)

            AuditLogger.log_action(
                db=db,
                project_id=project.id,
                action=AuditAction.DOCUMENT_UPLOAD,
                entity_type="Project",
                entity_id=project.id,
                performed_by="admin-user",
                new_state={"name": project.name},
            )
            db.commit()

            project_count = db.query(Project).count()
            audit_count = db.query(AuditLog).count()
            assert project_count == 1
            assert audit_count == 1
        finally:
            db.close()
            eng.dispose()

        backup_path = tmp_path / "backup.db"
        created = backup_sqlite_database(backup_path, create_engine(f"sqlite:///{src_path}"))
        assert created == backup_path.resolve()
        assert backup_path.exists()

        restored_path = tmp_path / "restored.db"
        restore_sqlite_database_backup(backup_path, restored_path)
        assert restored_path.exists()

        eng2 = create_engine(f"sqlite:///{restored_path}")
        Session2 = sessionmaker(bind=eng2, autoflush=False, autocommit=False)
        db2 = Session2()
        try:
            assert db2.query(Project).count() == 1
            assert db2.query(AuditLog).count() == 1
            report = get_database_diagnostics(eng2)
            assert report["integrity_check"] == ["ok"]
        finally:
            db2.close()
            eng2.dispose()

    def test_backup_rejects_same_path_memory_and_existing_destination(self, tmp_path):
        mem = create_engine("sqlite:///:memory:")
        with pytest.raises(ValueError):
            backup_sqlite_database(tmp_path / "x.db", mem)

        src = tmp_path / "db.db"
        eng = create_engine(f"sqlite:///{src}")
        Base.metadata.create_all(eng)
        eng.dispose()

        with pytest.raises(ValueError):
            backup_sqlite_database(src, create_engine(f"sqlite:///{src}"))

        dest = tmp_path / "b.db"
        backup_sqlite_database(dest, create_engine(f"sqlite:///{src}"))
        with pytest.raises(FileExistsError):
            backup_sqlite_database(dest, create_engine(f"sqlite:///{src}"))

    def test_restore_validates_inputs(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            restore_sqlite_database_backup(tmp_path / "missing.db", tmp_path / "out.db")

        src = tmp_path / "db.db"
        src.write_bytes(b"x")
        dest = tmp_path / "out.db"
        dest.write_bytes(b"y")
        with pytest.raises(FileExistsError):
            restore_sqlite_database_backup(src, dest)
        with pytest.raises(ValueError):
            restore_sqlite_database_backup(src, src)

        # overwrite=True must not bypass same-path safety
        src2 = tmp_path / "db2.db"
        src2.write_bytes(b"x")
        with pytest.raises(ValueError):
            restore_sqlite_database_backup(src2, src2, overwrite=True)
```

## `docs/reports/evidence_05_6b_e2e_stabilization/sqlite_evidence.py`

```python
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
```
