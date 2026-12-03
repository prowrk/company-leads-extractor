import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import discovery


class DiscoveryTests(unittest.TestCase):

    def test_normalize_url(self):
        self.assertEqual(
            discovery.normalize_url("http://www.example.com/"),
            "https://example.com"
        )

    def test_invalid_url_is_rejected(self):
        self.assertIsNone(discovery.normalize_url("example.com"))

    def test_ip_addresses_are_rejected(self):
        self.assertIsNone(
            discovery.normalize_url("https://192.168.1.1")
        )

    def test_blocked_domain_subdomains_are_rejected(self):
        self.assertTrue(
            discovery.is_blocked_domain("https://m.facebook.com/example")
        )

    def test_blocked_domains_are_rejected(self):
        self.assertTrue(
            discovery.is_blocked_domain("https://www.facebook.com/example")
        )
        self.assertTrue(
            discovery.is_blocked_domain("https://company.gov.au")
        )

    def test_business_domains_are_allowed(self):
        self.assertFalse(
            discovery.is_blocked_domain("https://example.com")
        )

    def test_live_search_is_blocked_without_approval(self):
        with patch.object(discovery, "DISCOVERY_MODE", "mock"), \
             patch.object(discovery, "LIVE_API_APPROVED", False), \
             patch.object(discovery.requests, "post") as mock_post:
            result = discovery.search_serper("manufacturing companies")
            self.assertEqual(result, [])
            mock_post.assert_not_called()


    def test_live_search_is_capped_and_prefers_serper(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_file = Path(temp_dir) / "discovered_urls.txt"

            with patch.object(discovery, "OUTPUT_FILE", output_file), \
                 patch.object(discovery, "DISCOVERY_MODE", "live"), \
                 patch.object(discovery, "LIVE_API_APPROVED", True), \
                 patch.object(discovery, "SERPER_API_KEY", "test-key"), \
                 patch.object(discovery, "BRAVE_API_KEY", ""), \
                 patch.object(
                     discovery,
                     "search_serper",
                     return_value=["https://example.com"],
                 ) as serper, \
                 patch.object(discovery, "search_brave") as brave:
                result = discovery.discover_urls(
                    [f"query-{number}" for number in range(12)]
                )

            self.assertEqual(serper.call_count, 5)
            brave.assert_not_called()
            self.assertEqual(result, ["https://example.com"])

    def test_urls_accumulate_across_scans(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_file = Path(temp_dir) / "discovered_urls.txt"

            with patch.object(discovery, "OUTPUT_FILE", output_file), \
                 patch.object(discovery, "DISCOVERY_MODE", "mock"), \
                 patch.object(
                     discovery,
                     "search_mock",
                     side_effect=[
                         ["https://first-company.example"],
                         ["https://second-company.example"],
                     ],
                 ):
                first_scan = discovery.discover_urls(["first"])
                second_scan = discovery.discover_urls(["second"])

            saved_urls = output_file.read_text(encoding="utf-8").splitlines()

            self.assertEqual(first_scan, ["https://first-company.example"])
            self.assertEqual(second_scan, ["https://second-company.example"])
            self.assertEqual(
                set(saved_urls),
                {
                    "https://first-company.example",
                    "https://second-company.example",
                },
            )



if __name__ == "__main__":
    unittest.main(verbosity=2)
