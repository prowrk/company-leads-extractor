import tempfile
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import database
import scan_manager


class ScanManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

        self.db_patch = patch.object(
            database, "DB_FILE", self.temp_path / "test.db"
        )
        self.data_patch = patch.object(
            database, "DATA_DIR", self.temp_path / "data"
        )

        self.db_patch.start()
        self.data_patch.start()
        database.initialize_database()

    def tearDown(self):
        self.data_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def test_create_scan(self):
        scan_id = scan_manager.create_scan("Australia", "Manufacturing")
        status = scan_manager.get_scan_status(scan_id)

        self.assertEqual(status["country"], "Australia")
        self.assertEqual(status["industry"], "Manufacturing")

    def test_add_and_update_tasks(self):
        scan_id = scan_manager.create_scan("Australia", "Manufacturing")
        added = scan_manager.add_scan_tasks(
            scan_id, ["https://example.com", "https://example.org"]
        )

        self.assertEqual(added, 2)
        tasks = scan_manager.get_pending_tasks(scan_id)
        self.assertEqual(len(tasks), 2)

        task_id = tasks[0]["id"]
        scan_manager.update_task_status(task_id, "processing")
        scan_manager.update_task_status(task_id, "completed")

        remaining = scan_manager.get_pending_tasks(scan_id)
        self.assertEqual(len(remaining), 1)

    def test_finish_scan_rejects_pending_tasks(self):
        scan_id = scan_manager.create_scan("Australia", "Manufacturing")
        scan_manager.add_scan_tasks(scan_id, ["https://example.com"])

        with self.assertRaises(RuntimeError):
            scan_manager.finish_scan(scan_id)

    def test_finish_completed_scan(self):
        scan_id = scan_manager.create_scan("Australia", "Manufacturing")
        scan_manager.add_scan_tasks(scan_id, ["https://example.com"])
        task = scan_manager.get_pending_tasks(scan_id)[0]
        scan_manager.update_task_status(task["id"], "completed")

        scan_manager.finish_scan(scan_id)
        status = scan_manager.get_scan_status(scan_id)

        self.assertTrue(json.loads(status["checkpoint_json"])["finished"])


if __name__ == "__main__":
    unittest.main()
