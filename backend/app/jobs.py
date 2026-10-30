"""SQLite-backed job registry: survives API restarts, expires old jobs and their files."""
from contextlib import closing
from pathlib import Path
from threading import Lock
import shutil
import sqlite3
import time

ACTIVE = ("queued", "processing")
# A job whose heartbeat is older than this while the server is running has a dead worker.
STALE_SECONDS = 600


class JobCancelled(Exception):
    """Raised inside a render when the user asked to stop the job."""


class JobStore:
    def __init__(self, root: Path, ttl_seconds: int = 24 * 3600):
        self.root = root
        self.db = root / "jobs.db"
        self.ttl = ttl_seconds
        self.lock = Lock()
        root.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS jobs (job_id TEXT PRIMARY KEY, status TEXT NOT NULL, error TEXT,"
                " duration_seconds REAL, segments INTEGER, created_at REAL NOT NULL, updated_at REAL NOT NULL)"
            )
            try:
                c.execute("ALTER TABLE jobs ADD COLUMN progress REAL")
            except sqlite3.OperationalError:
                pass  # column already there
        # This process just started, so no job from a previous run can still be rendering:
        # every unfinished job is failed now. Otherwise they would hold the capacity slots forever.
        self.fail_stale(cutoff_seconds=0)
        self.purge_expired()

    def _conn(self):
        # One short-lived connection per call keeps this safe across worker threads.
        return _Conn(self.db)

    def fail_stale(self, cutoff_seconds: int = STALE_SECONDS) -> int:
        """Mark unfinished jobs as failed when their last heartbeat is older than cutoff_seconds.
        cutoff_seconds=0 fails every unfinished job (used at startup)."""
        now = time.time()
        with self._conn() as c:
            cursor = c.execute(
                "UPDATE jobs SET status='failed', error=?, updated_at=? WHERE status IN ('queued','processing') AND updated_at <= ?",
                ("توقفت العملية بسبب انقطاع المعالجة أو إعادة تشغيل الخادم", now, now - cutoff_seconds),
            )
            return cursor.rowcount

    def heartbeat(self, job_id: str) -> None:
        """Keep the job active so concurrent worker restarts do not declare it stale."""
        with self._conn() as c:
            c.execute("UPDATE jobs SET updated_at=? WHERE job_id=?", (time.time(), job_id))

    def create_if_capacity(self, job_id: str, limit: int) -> bool:
        self.fail_stale()  # a worker that died silently must not block new jobs
        with self.lock, self._conn() as c:
            active = c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','processing')").fetchone()[0]
            if active >= limit:
                return False
            now = time.time()
            c.execute("INSERT INTO jobs (job_id, status, created_at, updated_at) VALUES (?, 'queued', ?, ?)", (job_id, now, now))
            return True

    def update(self, job_id: str, status: str, error: str | None = None, duration_seconds: float | None = None, segments: int | None = None) -> None:
        # A cancelled job stays cancelled even if its worker finishes or fails afterwards.
        with self._conn() as c:
            c.execute(
                "UPDATE jobs SET status=?, error=?, duration_seconds=COALESCE(?, duration_seconds),"
                " segments=COALESCE(?, segments), updated_at=? WHERE job_id=? AND status != 'cancelled'",
                (status, error, duration_seconds, segments, time.time(), job_id),
            )

    def cancel(self, job_id: str) -> bool:
        """Ask a queued or running job to stop. Returns False if it is already finished or unknown."""
        with self._conn() as c:
            cursor = c.execute(
                "UPDATE jobs SET status='cancelled', error=?, updated_at=? WHERE job_id=? AND status IN ('queued','processing')",
                ("أُلغيت العملية بطلب من المستخدم", time.time(), job_id),
            )
            return cursor.rowcount == 1

    def is_cancelled(self, job_id: str) -> bool:
        with self._conn() as c:
            row = c.execute("SELECT status FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return row is not None and row[0] == "cancelled"

    def set_progress(self, job_id: str, value: float) -> None:
        """Fraction of passages finished (0..1); also counts as a heartbeat so long chapters are not marked stale."""
        with self._conn() as c:
            c.execute(
                "UPDATE jobs SET progress=?, updated_at=? WHERE job_id=? AND status IN ('queued','processing')",
                (max(0.0, min(1.0, value)), time.time(), job_id),
            )

    def create_completed(self, job_id: str, duration_seconds: float, segments: int) -> None:
        now = time.time()
        with self._conn() as c:
            c.execute(
                "INSERT INTO jobs (job_id, status, duration_seconds, segments, progress, created_at, updated_at)"
                " VALUES (?, 'completed', ?, ?, 1.0, ?, ?)",
                (job_id, duration_seconds, segments, now, now),
            )

    def get(self, job_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT status, error, duration_seconds, segments, progress FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            return None
        record = {"status": row[0]}
        if row[4] is not None and row[0] in ACTIVE:
            record["progress"] = round(row[4], 3)
        if row[1]:
            record["error"] = row[1]
        if row[2] is not None:
            record["duration_seconds"] = row[2]
        if row[3] is not None:
            record["segments"] = row[3]
        return record

    def purge_expired(self) -> int:
        cutoff = time.time() - self.ttl
        with self._conn() as c:
            ids = [r[0] for r in c.execute("SELECT job_id FROM jobs WHERE status NOT IN ('queued','processing') AND updated_at < ?", (cutoff,))]
            c.executemany("DELETE FROM jobs WHERE job_id=?", [(i,) for i in ids])
        for job_id in ids:
            shutil.rmtree(self.root / job_id, ignore_errors=True)  # ids come from our own uuid4 inserts
        return len(ids)


class _Conn:
    """Context manager: commit on success, always close."""

    def __init__(self, path: Path):
        self.conn = sqlite3.connect(path, timeout=10)

    def __enter__(self) -> sqlite3.Connection:
        return self.conn

    def __exit__(self, exc_type, exc, tb) -> None:
        with closing(self.conn):
            if exc_type is None:
                self.conn.commit()
            else:
                self.conn.rollback()
