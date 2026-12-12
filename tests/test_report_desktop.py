"""Report desktop wiring must not write to sources or expose an earlier result."""
import json
from contextlib import chdir
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from occultation_media.gui_report_delivery import ReportDeliveryDialog
from occultation_media import launcher


class ReportDesktopTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.source = self.root / "inputs" / "report.json"
        self.source.parent.mkdir()
        self.source.write_text('{}', encoding="utf-8")
        self.tool = self.root / "report-tool" / "scripts" / "occultation_report.py"
        self.tool.parent.mkdir(parents=True)
        self.tool.write_text('# synthetic CLI fixture', encoding="utf-8")

    def dialog(self, output):
        dialog = ReportDeliveryDialog.__new__(ReportDeliveryDialog)
        dialog.package = False
        dialog.window = Mock()
        dialog.ui = Mock(); dialog.ui.text.side_effect = lambda value: value
        dialog.process = None; dialog.output = None; dialog.delivery = None
        values = dict(config=str(self.source), tool=str(self.tool),
                      python=sys.executable, output=str(output))
        dialog.values = {key: Mock(get=Mock(return_value=value)) for key, value in values.items()}
        dialog.inspect = Mock(return_value={"status": "eligible_for_generation"})
        dialog.display = Mock(); dialog.generate = Mock()
        dialog.inspect_button = Mock(); dialog.reveal = Mock()
        return dialog

    def test_gui_rejects_tool_package_output_before_creating_job(self):
        dialog = self.dialog(self.tool.parent.parent)
        before = set(self.tool.parent.parent.iterdir())
        with patch("occultation_media.gui_report_delivery.start_job") as worker, \
                patch("occultation_media.gui_report_delivery.messagebox.showerror") as error:
            dialog.start()
        worker.assert_not_called()
        error.assert_called_once()
        self.assertEqual(set(self.tool.parent.parent.iterdir()), before)

    def test_new_attempt_clears_previous_delivery(self):
        dialog = self.dialog(self.root / "deliveries")
        dialog.delivery = self.root / "previous-success"
        with patch("occultation_media.gui_report_delivery.start_job", return_value=Mock()):
            dialog.start()
        self.assertIsNone(dialog.delivery)

    def test_relative_inputs_are_normalized_without_losing_venv_interpreter(self):
        interpreter = self.root / "runtime" / "python"
        interpreter.parent.mkdir()
        interpreter.symlink_to(sys.executable)
        dialog = self.dialog("deliveries")
        dialog.values["config"].get.return_value = "inputs/report.json"
        dialog.values["tool"].get.return_value = "report-tool/scripts/occultation_report.py"
        dialog.values["python"].get.return_value = "runtime/python"
        with chdir(self.root), patch("occultation_media.gui_report_delivery.start_job", return_value=Mock()) as worker:
            dialog.start()
        args = worker.call_args.args[0]
        self.assertEqual(args[2], str(self.source))
        self.assertEqual(args[args.index("--tool") + 1], str(self.tool))
        self.assertEqual(args[args.index("--python") + 1], str(interpreter))

    def test_draft_input_never_creates_job(self):
        output = self.root / "draft-output"
        dialog = self.dialog(output)
        dialog.inspect.return_value = {"status": "draft"}
        with patch("occultation_media.gui_report_delivery.start_job") as worker:
            dialog.start()
        worker.assert_not_called()
        self.assertFalse(output.exists())

    def test_rejected_retry_cannot_reopen_an_earlier_run(self):
        dialog = self.dialog(self.root / "deliveries")
        dialog.delivery = self.root / "previous-delivery"
        dialog.output = self.root / "previous-job"
        dialog.inspect.return_value = {"status": "draft"}
        dialog.start()
        self.assertIsNone(dialog.delivery)
        self.assertIsNone(dialog.output)
        dialog.reveal.configure.assert_called_with(state="disabled")

    def test_worker_error_is_visible_even_after_a_truncated_result(self):
        dialog = self.dialog(self.root)
        dialog.output = self.root
        dialog.process = Mock()
        dialog.process.poll.return_value = 1
        (self.root / "result.json").write_text('{"ok":', encoding="utf-8")
        (self.root / "run.log").write_text("incomplete report job", encoding="utf-8")
        dialog.poll()
        self.assertIn("incomplete report job", dialog.display.call_args.args[0])
        (self.root / "result.json").write_text(json.dumps({"ok": False, "error": "Invalid workbook"}),
                                                encoding="utf-8")
        dialog.poll()
        self.assertIn("Invalid workbook", dialog.display.call_args.args[0])

    def test_package_worker_opens_verified_folder_and_surfaces_failure_on_retry(self):
        self.tool.write_text(
            "import hashlib, json, sys\n"
            "from pathlib import Path\n"
            "source = Path(sys.argv[sys.argv.index('--manifest') + 1])\n"
            "output = Path(sys.argv[sys.argv.index('--output') + 1])\n"
            "output.mkdir()\n"
            "record = dict(path=str(source), sha256=hashlib.sha256(source.read_bytes()).hexdigest())\n"
            "(output / 'packet.json').write_text(json.dumps(dict(status='prepared', entries=[], source=record)))\n",
            encoding="utf-8")
        verifier = self.tool.with_name("separate_verifier.py")
        verifier.write_text(
            "import json\nprint(json.dumps(dict(status='verified', photometry_gate_version=1, "
            "artifact_gate_version=1, submitted=False)))", encoding="utf-8")
        dialog = self.dialog(self.root / "deliveries")
        dialog.package = True
        dialog.inspect_button = None
        dialog.values["validator"] = Mock(get=Mock(return_value=str(verifier)))
        dialog.start()
        self.assertEqual(dialog.process.wait(timeout=20), 0)
        dialog.poll()
        dialog.inspect.assert_not_called()
        self.assertEqual(dialog.delivery, dialog.output / "package")
        self.assertTrue((dialog.delivery / "packet.json").is_file())
        self.assertIn("package_done", dialog.display.call_args.args[0])
        self.assertIn(str(dialog.delivery), dialog.display.call_args.args[0])

        previous = dialog.delivery
        verifier.write_text("raise SystemExit('Fixture rejected the package')", encoding="utf-8")
        dialog.start()
        self.assertEqual(dialog.process.wait(timeout=20), 1)
        dialog.poll()
        self.assertIsNone(dialog.delivery)
        self.assertFalse((dialog.output / "package").exists())
        self.assertTrue(previous.is_dir())
        self.assertIn("Fixture rejected the package", dialog.display.call_args.args[0])

    def test_package_dialog_inherits_tool_python_and_output(self):
        dialog = self.dialog(self.root / "deliveries")
        with patch("occultation_media.gui_report_delivery.ReportDeliveryDialog") as create:
            dialog.open_package()
        create.assert_called_once_with(dialog.window, dialog.ui.language, str(self.root / "deliveries"),
                                       package=True, tool=str(self.tool), interpreter=sys.executable)

    def test_package_requires_current_verifier_before_writing_job(self):
        dialog = self.dialog(self.root / "deliveries")
        dialog.package = True
        dialog.values["validator"] = Mock(get=Mock(return_value=""))
        with patch("occultation_media.gui_report_delivery.messagebox.showerror") as error:
            dialog.start()
        error.assert_called_once()
        self.assertFalse((self.root / "deliveries").exists())

    def test_worker_preserves_report_run_path(self):
        job = self.root / "job.json"
        job.write_text(json.dumps({"argv": ["--report-delivery", "generate", "fixture.json"]}))
        delivery = self.root / "actual-report-run"
        with patch("occultation_media.report_delivery_cli.main", return_value=delivery) as report, \
                patch.object(sys, "argv", ["launch.py", "--run-job", str(job)]):
            launcher.main()
        report.assert_called_once_with(["generate", "fixture.json"])
        result = json.loads((self.root / "result.json").read_text())
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"], str(delivery))

    def test_worker_failure_is_never_success(self):
        job = self.root / "job.json"
        job.write_text(json.dumps({"argv": ["--report-delivery", "generate", "fixture.json"]}))
        with patch("occultation_media.report_delivery_cli.main", side_effect=SystemExit(1)), \
                patch.object(sys, "argv", ["launch.py", "--run-job", str(job)]):
            with self.assertRaises(SystemExit):
                launcher.main()
        result = json.loads((self.root / "result.json").read_text())
        self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main()
