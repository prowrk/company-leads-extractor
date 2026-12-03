import tempfile
import unittest
import sqlite3
from pathlib import Path
from unittest.mock import patch

import backup_manager


class BackupManagerTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_path = Path(self.temp_dir.name)
        self.backup_dir = self.test_path / "backups"
        self.data_dir = self.test_path / "data"
        self.backup_dir.mkdir()
        self.data_dir.mkdir()

        self.db_file = self.data_dir / "test.db"

        with sqlite3.connect(self.db_file) as conn:
            conn.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
            conn.execute("INSERT INTO test VALUES (1)")

        self.patches = [
            patch.object(backup_manager, "BASE_DIR", self.test_path),
            patch.object(backup_manager, "BACKUP_DIR", self.backup_dir),
            patch.object(backup_manager, "DB_FILE", self.db_file),
        ]

        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp_dir.cleanup()

    def test_backup_database_creates_valid_backup(self):
        output = backup_manager.backup_database()
        self.assertTrue(output.exists())

        with sqlite3.connect(output) as conn:
            result = conn.execute("SELECT id FROM test").fetchone()

        self.assertEqual(result[0], 1)

    def test_backup_file_copies_file(self):
        source = self.test_path / "sample.txt"
        source.write_text("backup test", encoding="utf-8")

        output = backup_manager.backup_file(source)

        self.assertTrue(output.exists())
        self.assertEqual(output.read_text(encoding="utf-8"), "backup test")

    def test_missing_database_is_rejected(self):
        backup_manager.DB_FILE = self.data_dir / "missing.db"

        with self.assertRaises(FileNotFoundError):
            backup_manager.backup_database()


if __name__ == "__main__":
    unittest.main(verbosity=2)
