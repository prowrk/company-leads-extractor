import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database
import company_enrichment
from storage import save_company


class CompanyEnrichmentTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_path = Path(self.temp_dir.name)

        self.db_patch = patch.object(
            database, "DB_FILE", self.test_path / "test.db"
        )
        self.data_patch = patch.object(
            database, "DATA_DIR", self.test_path
        )
        self.db_patch.start()
        self.data_patch.start()
        database.initialize_database()

        self.env_patch = patch.dict(os.environ, {
            "COMPANY_ENRICHMENT_ENABLED": "true",
            "DISCOVERY_MODE": "live",
            "LIVE_API_APPROVED": "true",
        })
        self.env_patch.start()

    def tearDown(self):
        self.env_patch.stop()
        self.data_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def test_enrichment_fills_blank_fields_and_preserves_existing(self):
        company_id = save_company(
            {
                "company_name": "Example Manufacturing",
                "description": "Existing description",
            },
            "https://example.com",
            country="Germany",
            industry="Manufacturing",
        )

        provider_results = {
            "wikidata": {
                "website": "https://new-example.com",
                "country": "France",
                "address": "Paris",
            },
            "sec": {
                "industry": "Technology",
                "description": "New description",
            },
            "companies_house": None,
            "gleif": None,
        }

        patches = [
            patch.dict(
                company_enrichment.PROVIDERS,
                {
                    name: (lambda company_name, result=result: result)
                    for name, result in provider_results.items()
                },
                clear=True,
            ),
            patch.object(company_enrichment, "_record_usage"),
        ]

        with patches[0], patches[1]:
            updated = company_enrichment.enrich_company_by_id(company_id)

        with database.get_connection() as conn:
            saved = conn.execute(
                "SELECT * FROM companies WHERE id = ?",
                (company_id,),
            ).fetchone()

        self.assertEqual(saved["country"], "Germany")
        self.assertEqual(saved["industry"], "Manufacturing")
        self.assertEqual(saved["description"], "Existing description")
        self.assertEqual(saved["website"], "https://example.com")
        self.assertEqual(saved["address"], "Paris")
        self.assertEqual(updated, ["address"])

    def test_enrichment_rejects_unapproved_live_mode(self):
        company_id = save_company(
            {"company_name": "Example Manufacturing"},
            "https://example.com",
        )

        with patch.dict(os.environ, {"LIVE_API_APPROVED": "false"}):
            with patch.object(company_enrichment, "PROVIDERS") as providers:
                with self.assertRaises(RuntimeError):
                    company_enrichment.enrich_company_by_id(company_id)

                providers.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
