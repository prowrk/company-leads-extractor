import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import export_manager
import database
import database


class ExportManagerTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_path = Path(self.temp_dir.name)
        self.data_dir = self.test_path / "data"
        self.export_dir = self.test_path / "exports"
        self.data_dir.mkdir()
        self.export_dir.mkdir()

        self.db_file_patch = patch.object(
            export_manager, "DB_FILE", self.data_dir / "test.db"
        )
        self.base_dir_patch = patch.object(
            export_manager, "BASE_DIR", self.test_path
        )
        self.export_dir_patch = patch.object(
            export_manager, "EXPORT_DIR", self.export_dir
        )

        self.db_file_patch.start()
        self.base_dir_patch.start()
        self.export_dir_patch.start()

        self.database_patch = patch.object(
            database, "DB_FILE", export_manager.DB_FILE
        )
        self.data_patch = patch.object(
            database, "DATA_DIR", self.data_dir
        )
        self.database_patch.start()
        self.data_patch.start()
        database.initialize_database()

        with database.database_session() as conn:
            conn.execute("""
                INSERT INTO companies
                (company_name, domain, website, country, industry)
                VALUES (?, ?, ?, ?, ?)
            """, (
                "Example Ltd", "example.com",
                "https://example.com", "Australia", "Manufacturing"
            ))
            conn.execute("""
                INSERT INTO people
                (company_id, full_name, job_title, person_type, email)
                VALUES (1, ?, ?, ?, ?)
            """, (
                "Alex Example", "Managing Director",
                "executive", "alex@example.com"
            ))

    def tearDown(self):
        self.data_patch.stop()
        self.database_patch.stop()
        self.data_patch.stop()
        self.database_patch.stop()
        self.export_dir_patch.stop()
        self.base_dir_patch.stop()
        self.db_file_patch.stop()
        self.temp_dir.cleanup()

    def test_fetch_table_returns_records(self):
        companies = export_manager.fetch_table("companies")
        self.assertEqual(len(companies), 1)
        self.assertEqual(companies[0]["company_name"], "Example Ltd")

    def test_fetch_table_rejects_unsupported_table(self):
        with self.assertRaises(ValueError):
            export_manager.fetch_table("users")

    def test_export_csv_creates_file(self):
        output = export_manager.export_csv("companies")
        self.assertTrue(output.exists())
        self.assertEqual(output.suffix, ".csv")

    def test_export_excel_creates_file(self):
        output = export_manager.export_excel()
        self.assertTrue(output.exists())
        self.assertEqual(output.suffix, ".xlsx")


if __name__ == "__main__":
    unittest.main(verbosity=2)
