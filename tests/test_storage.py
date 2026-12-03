import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database
from storage import save_company


class StorageTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_path = Path(self.temp_dir.name)

        self.db_file_patch = patch.object(
            database, "DB_FILE", self.test_path / "test.db"
        )
        self.data_dir_patch = patch.object(
            database, "DATA_DIR", self.test_path
        )

        self.db_file_patch.start()
        self.data_dir_patch.start()
        database.initialize_database()

    def tearDown(self):
        self.data_dir_patch.stop()
        self.db_file_patch.stop()
        self.temp_dir.cleanup()

    def test_save_company_and_contacts(self):
        company = {
            "company_name": "Example Manufacturing",
            "description": "Industrial equipment manufacturer",
            "address": "Berlin, Germany",
            "emails": ["INFO@EXAMPLE.COM"],
            "phones": ["+49 30 123456"],
            "pages": {
                "contact": "contact.html",
                "team": "team.html",
            },
            "people": [
                {
                    "full_name": "Alex Example",
                    "job_title": "Chief Executive Officer",
                    "department": "Executive Leadership",
                    "emails": ["ALEX@EXAMPLE.COM"],
                    "phones": ["+49 30 111111"],
                    "source_url": "team.html",
                },
                {
                    "full_name": "Jordan Example",
                    "job_title": "Managing Director",
                    "department": "Executive Leadership",
                    "emails": [],
                    "phones": ["+49 30 222222"],
                    "source_url": "team.html",
                },
            ],
        }

        company_id = save_company(
            company,
            "https://www.example.com/",
            "Germany",
            "Manufacturing",
        )

        with database.get_connection() as conn:
            saved_company = conn.execute(
                "SELECT * FROM companies WHERE id = ?",
                (company_id,),
            ).fetchone()

            people = conn.execute(
                "SELECT * FROM people WHERE company_id = ? ORDER BY id",
                (company_id,),
            ).fetchall()

        self.assertEqual(saved_company["domain"], "example.com")
        self.assertEqual(saved_company["country"], "Germany")
        self.assertEqual(saved_company["industry"], "Manufacturing")
        self.assertEqual(
            saved_company["contact_page"],
            "https://www.example.com/contact.html",
        )

        self.assertEqual(len(people), 4)
        self.assertIn("info@example.com", [p["email"] for p in people])
        self.assertIn("alex@example.com", [p["email"] for p in people])
        alex = next(
            p for p in people if p["full_name"] == "Alex Example"
        )
        jordan = next(
            p for p in people if p["full_name"] == "Jordan Example"
        )

        self.assertEqual(alex["department"], "Executive Leadership")
        self.assertEqual(alex["phone"], "+49 30 111111")
        self.assertEqual(jordan["department"], "Executive Leadership")
        self.assertEqual(jordan["phone"], "+49 30 222222")

    def test_saving_same_company_does_not_duplicate_records(self):
        company = {
            "company_name": "Example Manufacturing",
            "emails": ["info@example.com"],
            "phones": ["+49 30 123456"],
            "people": [
                {
                    "full_name": "Alex Example",
                    "job_title": "Director",
                    "emails": ["alex@example.com"],
                }
            ],
        }

        first_id = save_company(
            company, "https://example.com", "Germany", "Manufacturing"
        )
        second_id = save_company(
            company, "https://www.example.com/", "Germany", "Manufacturing"
        )

        with database.get_connection() as conn:
            company_count = conn.execute(
                "SELECT COUNT(*) FROM companies"
            ).fetchone()[0]

            people_count = conn.execute(
                "SELECT COUNT(*) FROM people WHERE company_id = ?",
                (first_id,),
            ).fetchone()[0]

        self.assertEqual(first_id, second_id)
        self.assertEqual(company_count, 1)
        self.assertEqual(people_count, 3)

    def test_missing_company_name_is_rejected(self):
        with self.assertRaises(ValueError):
            save_company({}, "https://example.com")

    def test_invalid_website_is_rejected(self):
        with self.assertRaises(ValueError):
            save_company(
                {"company_name": "Example"},
                "invalid",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
