"""Isolated deliveries retain original inputs and never equate format with review."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from occultation_media.report_delivery import generate_report_delivery
from occultation_media.report_input import source_record


TOOL = Path(os.environ.get("OCCULTATION_REPORT_TOOL", str(
    Path.home() / ".codex/skills/asteroid-occultation-reporting/scripts/occultation_report.py")))


class ReportDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.config = self.inputs / "report.json"
        self.output = self.root / "deliveries"
        self.config.write_text(json.dumps(dict(
            outcome="NEGATIVE", date="2026-01-01", predicted_time="12:00:00",
            asteroid_number=1, asteroid_name="Synthetic fixture", star_catalog="UCAC4",
            star_number="000-000000", start_obs="11:59:00", end_obs="12:01:00")), encoding="utf-8")
        self.tool = self.root / "tool" / "scripts" / "report.py"
        self.tool.parent.mkdir(parents=True)
        self.tool.write_text("import json\nprint(json.dumps({'format_identical': False}))\n", encoding="utf-8")

    def test_draft_never_invokes_tool_or_creates_output(self):
        self.config.write_text('{"outcome":"POSITIVE"}', encoding="utf-8")
        with patch("occultation_media.report_delivery.subprocess.run") as run:
            result = generate_report_delivery(self.config, self.tool, self.output)
        self.assertEqual(result["status"], "draft")
        run.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_input_and_tool_directories_and_symlink_alias_are_rejected(self):
        alias = self.root / "input-alias"
        alias.symlink_to(self.inputs, target_is_directory=True)
        for output in (self.inputs, self.inputs / "reports", alias / "reports", self.tool.parent,
                       self.tool.parent.parent / "reports"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                generate_report_delivery(self.config, self.tool, output)

    def test_failed_verification_is_retained_and_not_marked_verified(self):
        result = generate_report_delivery(self.config, self.tool, self.output)
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["content_reviewed"])
        self.assertFalse(result["submitted"])
        run = Path(result["run_dir"])
        self.assertTrue((run / "receipt.json").is_file())
        self.assertEqual((run / "source_input.json").read_bytes(), self.config.read_bytes())
        self.assertTrue((run / "generate.stdout.log").is_file())

    def test_child_environment_suppresses_external_bytecode(self):
        def execute(command, **kwargs):
            self.assertEqual(kwargs["env"]["PYTHONDONTWRITEBYTECODE"], "1")
            self.assertIn("-B", command)
            self.assertTrue(Path(kwargs["cwd"]).is_relative_to(self.output.resolve()))
            raise OSError("Deliberate fixture failure")
        with patch("occultation_media.report_delivery.subprocess.run", side_effect=execute):
            result = generate_report_delivery(self.config, self.tool, self.output)
        self.assertEqual(result["status"], "failed")

    def test_external_error_and_receipt_path_reach_desktop_worker(self):
        from occultation_media.report_delivery_cli import main
        from contextlib import redirect_stdout
        from io import StringIO
        self.tool.write_text("raise SystemExit('Invalid equipment profile')", encoding="utf-8")
        stdout = StringIO()
        with redirect_stdout(stdout), self.assertRaises(SystemExit) as failure:
            main(["generate", str(self.config), "--tool", str(self.tool), "--output-root", str(self.output)])
        receipt = json.loads(stdout.getvalue())
        self.assertIn("Invalid equipment profile", str(failure.exception))
        self.assertIn(receipt["receipt_path"], str(failure.exception))

    def test_independent_verify_failure_blocks_delivery(self):
        self.tool.write_text(
            "import json, pathlib, sys\n"
            "if sys.argv[1] == 'generate':\n"
            "    output = pathlib.Path(sys.argv[sys.argv.index('--output') + 1])\n"
            "    output.write_bytes(b'synthetic workbook fixture')\n"
            "    output.with_suffix('.inputs.json').write_text('{}')\n"
            "    output.with_suffix('.format-qa.json').write_text('{}')\n"
            "    print(json.dumps({'format_identical': True}))\n"
            "else:\n"
            "    print(json.dumps({'format_identical': False}))\n", encoding="utf-8")
        result = generate_report_delivery(self.config, self.tool, self.output)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(result["generation"]["format_identical"])
        self.assertIn("verify", result["error"])
        self.assertTrue((Path(result["run_dir"]) / "verify.stdout.log").exists())

    def test_source_changes_are_reported_even_if_child_fails(self):
        def execute(*args, **kwargs):
            self.config.write_text('{"changed":true}', encoding="utf-8")
            raise OSError("Deliberate fixture failure")
        with patch("occultation_media.report_delivery.subprocess.run", side_effect=execute):
            result = generate_report_delivery(self.config, self.tool, self.output)
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["source_integrity"][0]["unchanged"])
        self.assertIn("changed during", result["error"])

    @unittest.skipUnless(TOOL.is_file(), "Portable original report tool is not installed")
    def test_real_original_writer_roundtrip_preserves_evidence_and_uses_unique_runs(self):
        fixture = TOOL.parent.parent / "test_positive.json"
        if not fixture.is_file():
            self.skipTest("Existing positive report evidence fixture unavailable")
        self.config.write_bytes(fixture.read_bytes())
        analysis = self.inputs / "analysis-evidence.json"
        analysis.write_text('{"note":"opaque provenance; must never become report values"}', encoding="utf-8")
        before = source_record(self.config)
        first = generate_report_delivery(self.config, TOOL, self.output, {"analysis": analysis})
        second = generate_report_delivery(self.config, TOOL, self.output)
        self.assertEqual(first["status"], "format_verified", first)
        self.assertEqual(second["status"], "format_verified", second)
        self.assertNotEqual(first["run_dir"], second["run_dir"])
        self.assertEqual(source_record(self.config), before)
        self.assertTrue(all(item["unchanged"] for item in first["source_integrity"]))
        self.assertEqual(first["analysis_refs"][0]["sha256"], source_record(analysis)["sha256"])
        run = Path(first["run_dir"])
        self.assertTrue((run / "report.xlsx").is_file())
        self.assertTrue((run / "report.format-qa.json").is_file())
        self.assertTrue((run / "independent-format-qa.json").is_file())
        supplied = json.loads(self.config.read_text())
        effective = json.loads((run / "report.inputs.json").read_text())
        for field in ("corrected_disappearance", "corrected_reappearance", "d_error_95", "r_error_95"):
            self.assertEqual(effective[field], supplied[field])
        self.assertFalse(first["timing_correction_applied_by_delivery"])
        self.assertFalse(first["content_reviewed"])
        self.assertFalse(first["submitted"])


if __name__ == "__main__":
    unittest.main()
