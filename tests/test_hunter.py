import unittest
from unittest.mock import patch

import hunter


class HunterTests(unittest.TestCase):

    def test_mock_mode_skips_api_request(self):
        with patch.object(hunter, "DISCOVERY_MODE", "mock"), \
             patch.object(hunter, "LIVE_API_APPROVED", False), \
             patch.object(hunter, "HUNTER_API_KEY", "test-key"), \
             patch.object(hunter.requests, "get") as mock_get:

            result = hunter.find_domain_emails(
                "https://example.com",
                1,
            )

        self.assertEqual(result, 0)
        mock_get.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
