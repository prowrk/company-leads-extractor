import json
import unittest
from unittest.mock import patch

import scan_runner


class EnrichmentSlotTests(unittest.TestCase):

    def test_reserves_slots_up_to_limit(self):
        checkpoint = {"existing_key": "preserved"}
        saved_checkpoints = []

        def get_status(scan_id):
            return {"checkpoint_json": json.dumps(checkpoint)}

        def save_status(scan_id, updated):
            checkpoint.clear()
            checkpoint.update(updated)
            saved_checkpoints.append(dict(updated))

        with patch.object(
            scan_runner, "get_scan_status", side_effect=get_status
        ), patch.object(
            scan_runner, "save_checkpoint", side_effect=save_status
        ):
            for task_id in range(1, 11):
                self.assertTrue(
                    scan_runner.reserve_enrichment_slot(1, task_id)
                )

            self.assertFalse(
                scan_runner.reserve_enrichment_slot(1, 11)
            )

        saved_checkpoint = saved_checkpoints[-1]
        self.assertEqual(len(saved_checkpoint["enrichment_reserved_task_ids"]), 10)
        self.assertEqual(saved_checkpoint["enrichment_slots_reserved"], 10)
        self.assertEqual(saved_checkpoint["existing_key"], "preserved")

    def test_retry_reuses_existing_slot(self):
        checkpoint = {
            "enrichment_reserved_task_ids": [25],
            "enrichment_slots_reserved": 1,
        }

        with patch.object(
            scan_runner,
            "get_scan_status",
            return_value={"checkpoint_json": json.dumps(checkpoint)},
        ), patch.object(scan_runner, "save_checkpoint") as save:
            self.assertTrue(
                scan_runner.reserve_enrichment_slot(1, 25)
            )

        save.assert_not_called()

    def test_reserves_slot_when_checkpoint_has_fewer_than_ten(self):
        checkpoint = {"previous_stage": "discovery"}

        with patch.object(
            scan_runner,
            "get_scan_status",
            return_value={"checkpoint_json": json.dumps(checkpoint)},
        ), patch.object(scan_runner, "save_checkpoint") as save:
            self.assertTrue(
                scan_runner.reserve_enrichment_slot(1, 7)
            )

        saved_checkpoint = save.call_args.args[1]
        self.assertEqual(saved_checkpoint["previous_stage"], "discovery")
        self.assertEqual(saved_checkpoint["enrichment_reserved_task_ids"], [7])
        self.assertEqual(saved_checkpoint["enrichment_slots_reserved"], 1)


if __name__ == "__main__":
    unittest.main()
