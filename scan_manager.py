
import json
import logging
import threading

from database import database_session, get_connection

logging.basicConfig(
    filename="logs/scan_manager.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def create_scan(country, industry, scan_name="", mode=None):
    """Create a new scan and save its configuration."""

    config = {
        "country": country,
        "industry": industry,
        "mode": mode,
    }

    with database_session() as conn:
        cursor = conn.execute(
            """
            INSERT INTO scans (
                scan_name,
                country,
                industry,
                status,
                config_json,
                checkpoint_json,
                started_at
            )
            VALUES (?, ?, ?, 'running', ?, '{}', CURRENT_TIMESTAMP)
            """,
            (
                scan_name or f"{country} - {industry}",
                country,
                industry,
                json.dumps(config),
            ),
        )

        scan_id = cursor.lastrowid

    logging.info("Created scan %s", scan_id)
    return scan_id


def add_scan_tasks(scan_id, websites):
    """Add unique company websites to a scan queue."""

    added = 0

    with database_session() as conn:
        for website in websites:
            website = website.strip()

            if not website:
                continue

            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO scan_tasks (
                    scan_id,
                    task_type,
                    task_value,
                    status
                )
                VALUES (?, 'crawl_website', ?, 'pending')
                """,
                (scan_id, website),
            )

            added += cursor.rowcount

    logging.info(
        "Added %s tasks to scan %s",
        added,
        scan_id,
    )

    return added


def get_pending_tasks(scan_id, limit=50):
    """Retrieve websites waiting to be crawled."""

    with database_session() as conn:
        rows = conn.execute(
            """
            SELECT id, task_type, task_value, attempts
            FROM scan_tasks
            WHERE scan_id = ?
            AND status = 'pending'
            ORDER BY id
            LIMIT ?
            """,
            (scan_id, limit),
        ).fetchall()

    return [dict(row) for row in rows]


def update_task_status(task_id, status, error=None):
    """Update the result of an individual scan task."""

    allowed_statuses = {
        "pending",
        "processing",
        "completed",
        "failed",
        "skipped",
    }

    if status not in allowed_statuses:
        raise ValueError(f"Invalid task status: {status}")

    with database_session() as conn:
        conn.execute(
            """
            UPDATE scan_tasks
            SET status = ?,
                attempts = attempts + CASE
                    WHEN ? = 'processing' THEN 1
                    ELSE 0
                END,
                last_error = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (status, status, error, task_id),
        )


def save_checkpoint(scan_id, checkpoint):
    """Save scan progress safely as JSON."""

    with database_session() as conn:
        conn.execute(
            """
            UPDATE scans
            SET checkpoint_json = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (json.dumps(checkpoint), scan_id),
        )


def get_scan_status(scan_id):
    """Return scan information and task counts."""

    with database_session() as conn:
        scan = conn.execute(
            "SELECT * FROM scans WHERE id = ?",
            (scan_id,),
        ).fetchone()

        if scan is None:
            return None

        counts = conn.execute(
            """
            SELECT status, COUNT(*) AS total
            FROM scan_tasks
            WHERE scan_id = ?
            GROUP BY status
            """,
            (scan_id,),
        ).fetchall()

    result = dict(scan)
    result["task_counts"] = {
        row["status"]: row["total"]
        for row in counts
    }

    return result


def resume_interrupted_scans():
    """Find scans interrupted while the program was running."""

    with database_session() as conn:
        rows = conn.execute(
            """
            SELECT id, scan_name, country, industry
            FROM scans
            WHERE status = 'running'
            ORDER BY id
            """
        ).fetchall()

        interrupted_ids = [row["id"] for row in rows]

        if interrupted_ids:
            conn.execute(
                """
                UPDATE scan_tasks
                SET status = 'pending',
                    updated_at = CURRENT_TIMESTAMP
                WHERE status = 'processing'
                AND scan_id IN (
                    SELECT id FROM scans
                    WHERE status = 'running'
                )
                """
            )

            conn.execute(
                """
                UPDATE scans
                SET status = 'paused',
                    updated_at = CURRENT_TIMESTAMP
                WHERE status = 'running'
                """
            )

    interrupted = [dict(row) for row in rows]

    logging.info(
        "Found %s interrupted scans",
        len(interrupted),
    )

    return interrupted


def continue_scan(scan_id):
    """Resume a paused scan and retry its failed tasks."""

    with database_session() as conn:
        cursor = conn.execute(
            """
            UPDATE scans
            SET status = 'running',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            AND status = 'paused'
            """,
            (scan_id,),
        )

        if cursor.rowcount == 0:
            return False

        conn.execute(
            """
            UPDATE scan_tasks
            SET status = 'pending',
                updated_at = CURRENT_TIMESTAMP
            WHERE scan_id = ?
            AND status = 'failed'
            """,
            (scan_id,),
        )

    return True


def finish_scan(scan_id):
    """Complete a scan only when no tasks remain pending or processing."""

    with database_session() as conn:
        scan = conn.execute(
            "SELECT id FROM scans WHERE id = ?",
            (scan_id,),
        ).fetchone()

        if scan is None:
            raise ValueError(f"Scan {scan_id} does not exist.")

        rows = conn.execute(
            """
            SELECT status, COUNT(*) AS total
            FROM scan_tasks
            WHERE scan_id = ?
            GROUP BY status
            """,
            (scan_id,),
        ).fetchall()

        task_counts = {
            row["status"]: row["total"]
            for row in rows
        }

        unfinished = (
            task_counts.get("pending", 0)
            + task_counts.get("processing", 0)
        )

        if unfinished:
            raise RuntimeError(
                f"Cannot finish scan {scan_id}: "
                f"{task_counts.get('pending', 0)} pending and "
                f"{task_counts.get('processing', 0)} processing tasks remain."
            )

        checkpoint = {
            "autosave": False,
            "finished": True,
            "task_counts": task_counts,
        }

        conn.execute(
            """
            UPDATE scans
            SET status = 'completed',
                checkpoint_json = ?,
                finished_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (json.dumps(checkpoint), scan_id),
        )

    stop_autosave(scan_id)
    logging.info("Finished scan %s", scan_id)


# Background autosave workers, one per active scan.
_autosave_workers = {}


def _save_autosave_checkpoint(scan_id):
    """Save progress without erasing existing checkpoint details."""

    with database_session() as conn:
        scan = conn.execute(
            """
            SELECT checkpoint_json
            FROM scans
            WHERE id = ?
            AND status = 'running'
            """,
            (scan_id,),
        ).fetchone()

        if scan is None:
            return False

        try:
            checkpoint = json.loads(scan["checkpoint_json"] or "{}")
        except (json.JSONDecodeError, TypeError):
            checkpoint = {}

        rows = conn.execute(
            """
            SELECT status, COUNT(*) AS total
            FROM scan_tasks
            WHERE scan_id = ?
            GROUP BY status
            """,
            (scan_id,),
        ).fetchall()

        checkpoint["autosave"] = True
        checkpoint["task_counts"] = {
            row["status"]: row["total"]
            for row in rows
        }

        cursor = conn.execute(
            """
            UPDATE scans
            SET checkpoint_json = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            AND status = 'running'
            """,
            (json.dumps(checkpoint), scan_id),
        )

    return cursor.rowcount > 0


def _autosave_loop(scan_id, stop_event, interval_seconds):
    """Save progress independently of the crawler."""

    while not stop_event.wait(interval_seconds):
        try:
            _save_autosave_checkpoint(scan_id)
            logging.info("Autosaved scan %s", scan_id)
        except Exception:
            logging.exception("Autosave failed for scan %s", scan_id)


def start_autosave(scan_id, interval_seconds=120):
    """Start background autosaving. Default interval is two minutes."""

    if interval_seconds <= 0:
        raise ValueError("Autosave interval must be positive.")

    existing = _autosave_workers.get(scan_id)

    if existing and existing["thread"].is_alive():
        return False

    _save_autosave_checkpoint(scan_id)

    stop_event = threading.Event()
    worker = threading.Thread(
        target=_autosave_loop,
        args=(scan_id, stop_event, interval_seconds),
        daemon=True,
        name=f"autosave-scan-{scan_id}",
    )

    _autosave_workers[scan_id] = {
        "event": stop_event,
        "thread": worker,
    }

    worker.start()
    logging.info("Started autosave for scan %s", scan_id)
    return True


def stop_autosave(scan_id):
    """Stop the background autosave worker."""

    worker = _autosave_workers.pop(scan_id, None)

    if worker is None:
        return False

    worker["event"].set()
    worker["thread"].join(timeout=5)

    logging.info("Stopped autosave for scan %s", scan_id)
    return True
