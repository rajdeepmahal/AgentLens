"""
FastAPI Application Entry Point

AgentLens Web Application
"""
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Unique ID generated once per server process.  The frontend compares this
# against a cached value to detect backend restarts and clear stale
# sessionStorage references (uploaded ground truth files, attachments, etc.).
BOOT_ID: str = str(uuid.uuid4())

from app.api import scenarios, runs, websocket, ground_truth, attachments, suggest_criteria, test_plans, annotations, security_plans, criteria_overrides, memory_plans, ir_chat_plans, ir_chat_proxy
from app.core.config import settings
from app.core.state import app_state

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def _purge_upload_dir(upload_dir: Path) -> None:
    """Remove orphaned files from a previous server session."""
    removed = 0
    for child in upload_dir.iterdir():
        if child.is_file():
            child.unlink()
            removed += 1
    if removed:
        logger.info(f"Purged {removed} orphaned file(s) from {upload_dir}")


async def _periodic_cleanup(interval_seconds: int = 3600) -> None:
    """Run cleanup_completed_runs on a fixed interval."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            await app_state.cleanup_completed_runs()
            logger.info("Periodic cleanup of completed runs finished")
        except Exception as e:
            logger.warning(f"Periodic cleanup error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting AgentLens Web App...")

    # Initialize SQLite annotation store (schema v1) and run store (schema v2)
    from app.core.annotation_store import init_db
    from app.core.run_store import init_run_tables, load_recent_runs_sync
    from app.core.criteria_store import init_criteria_table
    init_db()
    init_run_tables()
    init_criteria_table()

    # Restore last 30 runs from SQLite into memory
    try:
        recent_runs = load_recent_runs_sync(limit=30)
        for run in recent_runs:
            app_state._runs[run.id] = run
        logger.info(f"Restored {len(recent_runs)} run(s) from SQLite")
    except Exception as e:
        logger.warning(f"Failed to restore runs from SQLite: {e}")

    # Ensure upload directory exists and purge orphaned files
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    _purge_upload_dir(upload_dir)
    logger.info(f"Upload directory: {upload_dir}")

    # Start periodic cleanup of stale in-memory runs
    cleanup_task = asyncio.create_task(_periodic_cleanup())

    yield

    # Shutdown
    cleanup_task.cancel()
    from app.core.annotation_store import shutdown as shutdown_annotation_store
    from app.core.run_store import shutdown as shutdown_run_store
    shutdown_annotation_store()
    shutdown_run_store()
    logger.info("Shutting down...")


app = FastAPI(
    title="AgentLens",
    description="Web interface for running and managing QAgent scenario tests",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(scenarios.router, prefix="/api/scenarios", tags=["Scenarios"])
app.include_router(runs.router, prefix="/api/runs", tags=["Test Runs"])
app.include_router(websocket.router, prefix="/ws", tags=["WebSocket"])
app.include_router(ground_truth.router, prefix="/api/ground-truth", tags=["Ground Truth"])
app.include_router(attachments.router, prefix="/api/attachments", tags=["Attachments"])
app.include_router(suggest_criteria.router, prefix="/api/suggest-criteria", tags=["Suggest Criteria"])
app.include_router(test_plans.router, prefix="/api/test-plans", tags=["Test Plans"])
app.include_router(criteria_overrides.router, prefix="/api/criteria-overrides", tags=["Criteria Overrides"])
app.include_router(annotations.router, prefix="/api/runs", tags=["Annotations"])
app.include_router(security_plans.router, prefix="/api/security-plans", tags=["Security Plans"])
app.include_router(memory_plans.router, prefix="/api/memory-plans", tags=["Memory Plans"])
app.include_router(ir_chat_plans.router, prefix="/api/ir-chat-plans", tags=["IR Chat Plans"])
app.include_router(ir_chat_proxy.router, prefix="/api/ir-chat", tags=["IR Chat Proxy"])


def _check_db_write_health() -> tuple:
    """Test DB read and write capability. Returns (ok: bool, error: str | None)."""
    import sqlite3 as _sqlite3
    from app.core.annotation_store import DB_PATH
    try:
        conn = _sqlite3.connect(DB_PATH, timeout=3.0)
        # Read test
        conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
        # Write test — acquire lock then immediately release (no data written)
        conn.execute("BEGIN IMMEDIATE")
        conn.rollback()
        conn.close()
        return True, None
    except Exception as e:
        return False, str(e)


@app.get("/api/health")
async def health_check():
    """Health check endpoint — includes a live DB write test."""
    loop = asyncio.get_running_loop()
    db_ok, db_error = await loop.run_in_executor(None, _check_db_write_health)

    # Also surface accumulated write failures from run execution
    write_failures = app_state.db_write_failures
    last_error = app_state.db_last_error

    if not db_ok or write_failures > 0:
        status = "degraded"
        error = db_error or last_error
    else:
        status = "healthy"
        error = None

    return {
        "status": status,
        "version": "0.1.0",
        "boot_id": BOOT_ID,
        "db": {
            "ok": db_ok and write_failures == 0,
            "write_failures": write_failures,
            "error": error,
        },
    }
