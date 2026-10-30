import os
import time

from app.jobs import JobStore


def test_capacity_and_lifecycle(tmp_path):
    store = JobStore(tmp_path)
    assert store.create_if_capacity("a", 2) and store.create_if_capacity("b", 2)
    assert not store.create_if_capacity("c", 2)
    store.update("a", "completed", duration_seconds=1.5, segments=3)
    assert store.get("a") == {"status": "completed", "duration_seconds": 1.5, "segments": 3}
    assert store.create_if_capacity("c", 2)
    assert store.get("missing") is None


def test_jobs_survive_restart_and_unfinished_fail(tmp_path):
    store = JobStore(tmp_path)
    store.create_if_capacity("done", 5)
    store.update("done", "completed", duration_seconds=2.0, segments=1)
    store.create_if_capacity("stuck", 5)
    store.update("stuck", "processing")
    again = JobStore(tmp_path)  # simulated restart
    assert again.get("done")["status"] == "completed"
    assert again.get("stuck")["status"] == "failed" and again.get("stuck")["error"]


def test_purge_expired_removes_rows_and_files(tmp_path):
    store = JobStore(tmp_path, ttl_seconds=60)
    for jid in ("old", "fresh", "running"):
        store.create_if_capacity(jid, 5)
        (tmp_path / jid).mkdir()
        (tmp_path / jid / "final.mp3").write_bytes(b"x")
    store.update("old", "completed")
    store.update("fresh", "completed")
    import sqlite3
    with sqlite3.connect(store.db) as c:
        c.execute("UPDATE jobs SET updated_at=? WHERE job_id IN ('old','running')", (time.time() - 3600,))
    assert store.purge_expired() == 1
    assert store.get("old") is None and not (tmp_path / "old").exists()
    assert store.get("fresh") and (tmp_path / "fresh").exists()
    assert store.get("running")["status"] == "queued"  # active jobs are never purged


def test_restart_frees_capacity_even_for_fresh_jobs(tmp_path):
    store = JobStore(tmp_path)
    for jid in ("a", "b"):
        store.create_if_capacity(jid, 2)
        store.update(jid, "processing")
    again = JobStore(tmp_path)  # server restarted seconds later
    assert again.create_if_capacity("c", 2)


def test_dead_worker_is_failed_without_restart(tmp_path):
    store = JobStore(tmp_path)
    store.create_if_capacity("a", 1)
    import sqlite3
    with sqlite3.connect(store.db) as c:
        c.execute("UPDATE jobs SET updated_at=? WHERE job_id='a'", (time.time() - 3600,))
    assert store.create_if_capacity("b", 1)
    assert store.get("a")["status"] == "failed"


def test_cancel_sticks_and_finished_jobs_cannot_be_cancelled(tmp_path):
    store = JobStore(tmp_path)
    store.create_if_capacity("a", 5)
    assert store.cancel("a") and store.is_cancelled("a")
    store.update("a", "completed", duration_seconds=1.0)  # worker finishing late
    assert store.get("a")["status"] == "cancelled"
    store.create_if_capacity("b", 5)
    store.update("b", "completed")
    assert not store.cancel("b") and not store.cancel("missing")
