"""Report preflight must preserve supplied evidence and avoid inferred results."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from occultation_media.report_input import inspect_report_input


class ReportInputTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "input.json"
        self.config = dict(outcome="POSITIVE", date="2026-01-01", predicted_time="12:00:00",
                           asteroid_number=1, asteroid_name="Synthetic fixture", star_catalog="UCAC4",
                           star_number="000-000000", start_obs="11:59:00", end_obs="12:01:00")

    def inspect(self):
        self.path.write_text(json.dumps(self.config), encoding="utf-8")
        return inspect_report_input(self.path)

    def test_unsure_is_eligible_but_incomplete_metadata_remains_visible(self):
        self.config.update(outcome="UNSURE")
        result = self.inspect()
        self.assertEqual(result["status"], "eligible_for_generation")
        self.assertEqual(result["missing"], [])
        self.assertTrue(any("Unsure" in w for w in result["warnings"]))
        self.assertTrue(any("clouds" in w for w in result["warnings"]))
        self.assertFalse(result["submitted"])

    def test_raw_contacts_do_not_replace_corrected_contacts(self):
        self.config.update(disappearance="12:00:00.123", reappearance="12:00:01.234")
        result = self.inspect()
        self.assertEqual(result["status"], "draft")
        self.assertEqual(result["missing"], ["corrected_disappearance", "corrected_reappearance"])
        self.assertEqual(result["supplied_corrected_contacts"], {})

    def test_supplied_corrected_precision_and_exact_source_hash_are_retained(self):
        self.config.update(corrected_disappearance="12:00:00.123456789", corrected_reappearance="12:00:01.000000001")
        result = self.inspect()
        self.assertEqual(result["status"], "eligible_for_generation")
        self.assertEqual(result["supplied_corrected_contacts"]["corrected_disappearance"], "12:00:00.123456789")
        self.assertEqual(result["source"]["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertFalse(result["content_reviewed"])
        self.assertFalse(result["submitted"])

    def test_no_miss_inference_and_missing_prediction_stays_draft(self):
        del self.config["outcome"]
        result = self.inspect()
        self.assertIn("outcome", result["missing"])
        self.assertIsNone(result["outcome"])
        self.config["outcome"] = "NEGATIVE"
        del self.config["predicted_time"]
        self.assertIn("predicted_time", self.inspect()["missing"])

    def test_invalid_values_and_duplicate_json_are_drafts(self):
        self.config.update(outcome="NEGATIVE", date="2026-02-30", start_obs="24:00:00")
        result = self.inspect()
        self.assertEqual(result["status"], "draft")
        self.assertEqual(len(result["errors"]), 2)
        for text in ('{"outcome":"POSITIVE","outcome":"NEGATIVE"}', '{"value": NaN}', '{"value":1e999}'):
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                result = inspect_report_input(self.path)
                self.assertEqual(result["status"], "draft")
                self.assertTrue(result["errors"])

    def test_non_string_date_and_oversized_uncertainty_return_validation_errors(self):
        self.config.update(outcome="NEGATIVE", date=False, d_accuracy_s=10 ** 400)
        result = self.inspect()
        self.assertEqual(result["status"], "draft")
        self.assertTrue(any("date" in error for error in result["errors"]))
        self.assertTrue(any("d_accuracy_s" in error for error in result["errors"]))

    def test_explicit_miss_requires_supplied_recording_to_cover_prediction(self):
        self.config.update(outcome="NEGATIVE", predicted_time="12:02:00")
        self.assertIn("bracket", self.inspect()["errors"][0])
        self.config.update(start_obs="23:59:00", predicted_time="00:00:00.001", end_obs="00:01:00")
        self.assertEqual(self.inspect()["status"], "eligible_for_generation")


if __name__ == "__main__":
    unittest.main()
