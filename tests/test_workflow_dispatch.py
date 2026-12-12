"""Exercise desktop job construction and CLI routing without invoking science apps."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from occultation_media.desktop_app import App
from occultation_media.desktop_project import form_values
from occultation_media.launcher import generate_job
from test_desktop_project import config


class DispatchTests(unittest.TestCase):
    def test_preview_button_serializes_exact_scientific_station(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = config(Path(tmp).resolve())
            app = App.__new__(App); app.canonical_config = original
            app.fields = {k: Mock(get=Mock(return_value=v)) for k, v in form_values(original).items()}
            app.root = Mock(); app.begin_poll = Mock(); app.ui_language = Mock(get=Mock(return_value='English'))
            with patch('occultation_media.desktop_app.start_job') as job:
                app.start(preview_only=True)
            argv, output = job.call_args.args
            self.assertIn('--preview-only', argv)
            saved = json.loads((output/'config.json').read_text())
            self.assertEqual(saved['stations'], original['stations'])
            self.assertEqual(saved['unknown'], original['unknown'])
            app.begin_poll.assert_called_once()

    def test_reports_and_import_are_not_dispatched_to_legacy_renderer(self):
        for flag, module in [('--report-delivery', 'report_delivery_cli'), ('--import-analysis', 'project_cli')]:
            with patch(f'occultation_media.{module}.main', return_value=Path('/output')) as main:
                result = generate_job([flag, 'input'])
                main.assert_called_once_with(['input']); self.assertEqual(result, Path('/output'))

    def test_preview_respects_protected_analysis_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); original = config(root)
            original['analysis_import'] = {'parent_run': str(root)}
            app = App.__new__(App); app.canonical_config = original
            app.fields = {k: Mock(get=Mock(return_value=v)) for k, v in form_values(original).items()}
            app.root = Mock(); app.ui_language = Mock(get=Mock(return_value='English')); app.tr = lambda k: k
            with patch('occultation_media.desktop_app.start_job') as job, patch('occultation_media.desktop_app.messagebox.showerror') as error:
                app.start(preview_only=True)
            job.assert_not_called(); error.assert_called_once()
            self.assertFalse((root/'outputs').exists())


if __name__ == '__main__': unittest.main()
