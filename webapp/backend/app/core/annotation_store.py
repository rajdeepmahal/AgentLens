"""
SQLite-backed Annotation Store

Persistent storage for human annotations on criterion verdicts.

Design decisions:
- Thread-local connections to avoid creating/destroying connections on every call
- ThreadPoolExecutor with 2 workers to avoid blocking the async event loop
- WAL journal mode for concurrent read/write without blocking
- PRAGMA busy_timeout for graceful handling of lock contention
- PRAGMA synchronous=NORMAL for WAL mode (safe default with good performance)
- Schema versioning for future migrations
- BEGIN IMMEDIATE for all write operations to prevent write starvation
- All SQL uses parameterized queries to prevent injection
"""
import asyncio
import sqlite3
import os
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import List, Optional

from app.core.state import Annotation

logger = logging.getLogger(__name__)

# Database location — inside webapp_data/ which is gitignored
DB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "..", "webapp_data")
DB_PATH = os.path.join(DB_DIR, "annotations.db")

# Thread pool for non-blocking SQLite operations (SQLite is not async-safe)
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="annotation-db")

# Thread-local storage for connection reuse — one connection per thread
_local = threading.local()

# Lock for init_db to prevent concurrent schema creation
_init_lock = threading.Lock()

SCHEMA_VERSION = 1


def _get_connection() -> sqlite3.Connection:
    """Get or create a thread-local SQLite connection with proper pragmas.

    Reuses connections within the same thread for performance.
    Resets any pending transaction state before returning.
    """
    conn = getattr(_local, "conn", None)
    if conn is not None:
        try:
            # Reset any broken transaction state, then verify connection is alive
            if conn.in_transaction:
                conn.rollback()
            conn.execute("SELECT 1")
            return conn
        except sqlite3.Error:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            _local.conn = None

    # isolation_level=None gives us full control over transactions (autocommit mode)
    # We use explicit BEGIN IMMEDIATE for writes
    conn = sqlite3.connect(DB_PATH, timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    # PRAGMAs must be set on every new connection — they are not persisted
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    _local.conn = conn
    return conn


def shutdown() -> None:
    """Shut down the thread pool executor and close connections.

    Call this on application shutdown to flush WAL and release file locks.
    """
    _executor.shutdown(wait=True)
    logger.info("Annotation store executor shut down")


def init_db() -> None:
    """Initialize the annotations database and apply schema migrations.

    Thread-safe via _init_lock. Raises RuntimeError on failure so the
    application can fail fast on startup.
    """
    with _init_lock:
        os.makedirs(DB_DIR, exist_ok=True)

        try:
            conn = sqlite3.connect(DB_PATH, timeout=10.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
        except (PermissionError, OSError, sqlite3.Error) as e:
            logger.error(f"Failed to open annotation database: {e}")
            raise RuntimeError(f"Cannot access annotation database at {DB_PATH}: {e}") from e

        try:
            # Schema version tracking
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at REAL NOT NULL
                )
            """)

            current_version = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] or 0

            # Migration 1: Initial schema
            if current_version < 1:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS annotations (
                        id TEXT PRIMARY KEY,
                        run_id TEXT NOT NULL,
                        testrail_id INTEGER NOT NULL,
                        iteration INTEGER NOT NULL DEFAULT 1,
                        criterion_index INTEGER NOT NULL CHECK(criterion_index >= 0),
                        ai_verdict TEXT NOT NULL CHECK(ai_verdict IN ('pass', 'fail', 'needs_review')),
                        human_verdict TEXT NOT NULL CHECK(human_verdict IN ('agree', 'override_pass', 'override_fail')),
                        notes TEXT CHECK(notes IS NULL OR length(notes) <= 2000),
                        annotator_name TEXT NOT NULL DEFAULT '' CHECK(length(annotator_name) <= 100),
                        created_at REAL NOT NULL,
                        updated_at REAL NOT NULL,
                        UNIQUE(run_id, testrail_id, iteration, criterion_index)
                    )
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_annotations_run_id
                    ON annotations(run_id)
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_annotations_lookup
                    ON annotations(run_id, testrail_id, iteration)
                """)
                conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (1, datetime.utcnow().timestamp()),
                )

            # Future migrations go here:
            # if current_version < 2:
            #     conn.execute("ALTER TABLE annotations ADD COLUMN new_field TEXT")
            #     conn.execute("INSERT INTO schema_version (version, applied_at) VALUES (2, ?)", ...)

            conn.commit()
            logger.info(f"Annotations database initialized at {DB_PATH} (schema v{SCHEMA_VERSION})")
        except sqlite3.DatabaseError as e:
            logger.error(f"Failed to create annotation schema: {e}")
            raise RuntimeError(f"Failed to initialize annotation schema: {e}") from e
        finally:
            conn.close()


def _parse_timestamp(value: object) -> datetime:
    """Parse a timestamp from SQLite — handles both REAL (epoch) and TEXT (ISO) formats."""
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value)
    s = str(value)
    try:
        return datetime.fromtimestamp(float(s))
    except (ValueError, OverflowError):
        pass
    return datetime.fromisoformat(s)


def _row_to_annotation(row: sqlite3.Row) -> Annotation:
    """Convert a SQLite row to an Annotation dataclass."""
    return Annotation(
        id=row["id"],
        run_id=row["run_id"],
        testrail_id=row["testrail_id"],
        iteration=row["iteration"],
        criterion_index=row["criterion_index"],
        ai_verdict=row["ai_verdict"],
        human_verdict=row["human_verdict"],
        notes=row["notes"],
        annotator_name=row["annotator_name"],
        created_at=_parse_timestamp(row["created_at"]),
        updated_at=_parse_timestamp(row["updated_at"]),
    )


# ── Sync operations (run in thread pool) ─────────────────────


def _add_annotation_sync(annotation: Annotation) -> None:
    """Add or update an annotation (upsert). Uses BEGIN IMMEDIATE for write lock."""
    conn = _get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            INSERT INTO annotations (id, run_id, testrail_id, iteration, criterion_index,
                                     ai_verdict, human_verdict, notes, annotator_name,
                                     created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id, testrail_id, iteration, criterion_index)
            DO UPDATE SET
                human_verdict = excluded.human_verdict,
                notes = excluded.notes,
                annotator_name = excluded.annotator_name,
                updated_at = excluded.updated_at
        """, (
            annotation.id,
            annotation.run_id,
            annotation.testrail_id,
            annotation.iteration,
            annotation.criterion_index,
            annotation.ai_verdict,
            annotation.human_verdict,
            annotation.notes,
            annotation.annotator_name,
            annotation.created_at.timestamp(),
            annotation.updated_at.timestamp(),
        ))
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.rollback()
        logger.error(f"Annotation constraint violation: {e}")
        raise ValueError(f"Annotation integrity error: {e}") from e
    except sqlite3.OperationalError as e:
        conn.rollback()
        logger.error(f"Database operational error during add: {e}")
        raise RuntimeError(f"Database error: {e}") from e
    except Exception:
        conn.rollback()
        raise


def _get_annotation_sync(run_id: str, testrail_id: int, iteration: int, criterion_index: int) -> Optional[Annotation]:
    """Get a specific annotation by composite key."""
    conn = _get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM annotations WHERE run_id = ? AND testrail_id = ? AND iteration = ? AND criterion_index = ?",
            (run_id, testrail_id, iteration, criterion_index),
        ).fetchone()
        return _row_to_annotation(row) if row else None
    except sqlite3.OperationalError as e:
        logger.error(f"Database error during get: {e}")
        raise RuntimeError(f"Database error: {e}") from e


def _get_annotation_by_id_sync(annotation_id: str) -> Optional[Annotation]:
    """Get an annotation by its UUID (primary key lookup)."""
    conn = _get_connection()
    try:
        row = conn.execute("SELECT * FROM annotations WHERE id = ?", (annotation_id,)).fetchone()
        return _row_to_annotation(row) if row else None
    except sqlite3.OperationalError as e:
        logger.error(f"Database error during get_by_id: {e}")
        raise RuntimeError(f"Database error: {e}") from e


def _get_annotations_for_result_sync(run_id: str, testrail_id: int, iteration: int) -> List[Annotation]:
    """Get all annotations for a specific scenario result, ordered by criterion_index."""
    conn = _get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM annotations WHERE run_id = ? AND testrail_id = ? AND iteration = ? ORDER BY criterion_index",
            (run_id, testrail_id, iteration),
        ).fetchall()
        return [_row_to_annotation(r) for r in rows]
    except sqlite3.OperationalError as e:
        logger.error(f"Database error during get_for_result: {e}")
        raise RuntimeError(f"Database error: {e}") from e


def _get_annotations_for_run_sync(run_id: str) -> List[Annotation]:
    """Get all annotations for a run, ordered by testrail_id, iteration, criterion_index."""
    conn = _get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM annotations WHERE run_id = ? ORDER BY testrail_id, iteration, criterion_index",
            (run_id,),
        ).fetchall()
        return [_row_to_annotation(r) for r in rows]
    except sqlite3.OperationalError as e:
        logger.error(f"Database error during get_for_run: {e}")
        raise RuntimeError(f"Database error: {e}") from e


def _delete_annotation_sync(annotation_id: str) -> Optional[Annotation]:
    """Delete an annotation by ID. Atomic SELECT+DELETE in a single transaction."""
    conn = _get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM annotations WHERE id = ?", (annotation_id,)).fetchone()
        if not row:
            conn.rollback()
            return None
        annotation = _row_to_annotation(row)
        conn.execute("DELETE FROM annotations WHERE id = ?", (annotation_id,))
        conn.commit()
        return annotation
    except sqlite3.OperationalError as e:
        conn.rollback()
        logger.error(f"Database error during delete: {e}")
        raise RuntimeError(f"Database error: {e}") from e
    except Exception:
        conn.rollback()
        raise


def _delete_annotations_for_run_sync(run_id: str) -> int:
    """Delete all annotations for a run. Uses BEGIN IMMEDIATE for write lock."""
    conn = _get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.execute("DELETE FROM annotations WHERE run_id = ?", (run_id,))
        count = cursor.rowcount
        conn.commit()
        return count
    except sqlite3.OperationalError as e:
        conn.rollback()
        logger.error(f"Database error during delete_for_run: {e}")
        raise RuntimeError(f"Database error: {e}") from e
    except Exception:
        conn.rollback()
        raise


# ── Async wrappers (non-blocking via thread pool) ────────────


async def add_annotation(annotation: Annotation) -> None:
    """Add or update an annotation (upsert). Non-blocking."""
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(_executor, _add_annotation_sync, annotation)


async def get_annotation(run_id: str, testrail_id: int, iteration: int, criterion_index: int) -> Optional[Annotation]:
    """Get a specific annotation. Non-blocking."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _get_annotation_sync, run_id, testrail_id, iteration, criterion_index)


async def get_annotation_by_id(annotation_id: str) -> Optional[Annotation]:
    """Get an annotation by its UUID. Non-blocking."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _get_annotation_by_id_sync, annotation_id)


async def get_annotations_for_result(run_id: str, testrail_id: int, iteration: int) -> List[Annotation]:
    """Get all annotations for a specific scenario result. Non-blocking."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _get_annotations_for_result_sync, run_id, testrail_id, iteration)


async def get_annotations_for_run(run_id: str) -> List[Annotation]:
    """Get all annotations for a run. Non-blocking."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _get_annotations_for_run_sync, run_id)


async def delete_annotation(annotation_id: str) -> Optional[Annotation]:
    """Delete an annotation by ID. Non-blocking."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _delete_annotation_sync, annotation_id)


async def delete_annotations_for_run(run_id: str) -> int:
    """Delete all annotations for a run. Non-blocking."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _delete_annotations_for_run_sync, run_id)
