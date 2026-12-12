"""Canonical desktop edits must preserve imported scientific configuration."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from occultation_media.desktop_project import form_values, presentation_config, read_project, write_project
from occultation_media.protect_observation_inputs import protect_destination
from occultation_media.gui_saved_station import SavedStationDialog
from occultation_media.desktop_project_actions import ProjectActions
from occultation_media.make_station_media import load_config
from occultation_media.gui_observer import DEFAULTS


def config(root):
    """Include fields intentionally absent from the presentation editor."""
    return dict(event='Example', target='Star', date_utc='2026-10-18', language='en',
        output_root=str(root/'outputs'), alignment='absolute_utc', step_s=.1,
        start_utc='2026-10-18T23:59:58', end_utc='2026-10-19T00:00:05',
        desktop_ui={'future_option': 5}, unknown={'preserve': True},
        stations=[dict(name='A', curve=str(root/'curve.csv'), source=str(root/'frames.ser'),
            exposure_s=.04000001, timestamp_reference='end', source_timestamp_reference='start',
            source_minus_curve_s=.1234, source_first_frame=17, native_mode='C3',
            target_column='signal-3', source_sha256='a'*64, custom_metadata={'unit': 'ADU'},
            image_stretch={'mode': 'auto', 'strength': 8, 'future_option': 'keep'})])


class ProjectTests(unittest.TestCase):
    def test_canonical_save_open_edit_keeps_scientific_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); original = config(root); path = root/'project.json'
            fields = form_values(original); fields.update(language='zh', formats='mp4', event='New title')
            edited = presentation_config(original, fields)
            self.assertEqual(edited['stations'], original['stations'])
            self.assertEqual(edited['unknown'], original['unknown'])
            write_project(path, edited, '中文')
            reopened, form, _, language = read_project(path)
            self.assertEqual(reopened['stations'], original['stations'])
            self.assertEqual(reopened['desktop_ui'], {'language': '中文', 'future_option': 5})
            self.assertEqual(form['formats'], 'mp4'); self.assertEqual(language, '中文')
            self.assertEqual(original, config(root))

    def test_legacy_config_defaults_and_clock_window(self):
        cfg = config(Path('/tmp'))
        form = form_values(cfg)
        self.assertEqual(form['window_mode'], 'manual')
        form.update(start_utc='23:59:59.4', end_utc='2026-10-19T00:00:02')
        result = presentation_config(cfg, form)
        self.assertEqual(result['start_utc'], '2026-10-18T23:59:59.400000000')
        self.assertEqual(result['end_utc'], '2026-10-19T00:00:02.000000000')
        self.assertEqual(result['stations'], cfg['stations'])

    def test_date_and_target_are_not_reinterpreted(self):
        cfg = config(Path('/tmp'))
        for key, value in [('date_utc', '2026-10-19'), ('target', 'Another star')]:
            form = form_values(cfg); form[key] = value
            with self.assertRaisesRegex(ValueError, 'read-only'): presentation_config(cfg, form)

    def test_shadow_false_string_and_unknown_fields_survive(self):
        cfg = config(Path('/tmp'))
        cfg['shadow_simulation'] = dict(enabled='false', view_mode='full_path', future='keep')
        fields = form_values(cfg); self.assertEqual(fields['shadow_enabled'], '0')
        fields['shadow_view_mode'] = 'follow_shadow'
        result = presentation_config(cfg, fields)
        self.assertIs(result['shadow_simulation']['enabled'], False)
        self.assertEqual(result['shadow_simulation']['future'], 'keep')

    def test_legacy_gui_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); path = root/'project.json'
            path.write_text(json.dumps(dict(gui_version=1, event={}, observers=[dict(name='Old', curve='curve.csv', source='frames.ser')])))
            cfg, fields, observers, _ = read_project(path)
            self.assertIsNone(cfg); self.assertEqual(fields['window_mode'], 'manual')
            self.assertEqual(observers[0]['curve'], str(root/'curve.csv'))

    def test_save_incomplete_manual_project_and_reopen_for_editing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root/'draft.json'
            app = ProjectActions()
            app.root = Mock()
            app.tr = str
            app.ui_language = Mock(get=Mock(return_value='中文'))
            app.fields = {'event': Mock(get=Mock(return_value='Draft'))}
            app.observers = []
            app.canonical_config = None
            with patch('occultation_media.desktop_project_actions.filedialog.asksaveasfilename', return_value=str(path)):
                self.assertTrue(app.save_project())
            cfg, event, stations, language = read_project(path)
            self.assertIsNone(cfg)
            self.assertEqual((event['event'], stations, language), ('Draft', [], '中文'))
            app.fields['event'].get.return_value = 'Updated'
            with patch('occultation_media.desktop_project_actions.messagebox.askyesnocancel', return_value=None):
                self.assertFalse(app.confirm_project_change())
            self.assertEqual(read_project(path)[1]['event'], 'Draft')

    def test_draft_protects_source_and_completed_manual_project_runs_in_cli(self):
        from occultation_media.desktop_project import write_manual_project
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source, curve = root/'recording.ser', root/'curve.csv'
            source.touch()
            curve.touch()
            obs = dict(DEFAULTS, curve=str(curve), source=str(source), exposure_mode='manual', exposure_ms='200')
            fields = dict(event='Manual', target='Star', date_utc='2026-10-18', step_s='.2',
                          window_mode='full', language='en', output_root=str(root), formats='gif')
            with self.assertRaisesRegex(ValueError, 'read-only'):
                write_manual_project(curve, fields, [obs], 'English')
            self.assertEqual(curve.read_bytes(), b'')
            path = root/'manual.json'
            write_manual_project(path, fields, [obs], 'English')
            cfg = load_config(path)
            self.assertEqual(cfg['formats'], ['gif'])
            self.assertEqual(cfg['stations'][0]['exposure_s'], .2)
            self.assertIsNone(read_project(path)[0])

    def test_incomplete_export_settings_are_rejected_before_launch(self):
        cfg = config(Path('/tmp'))
        fields = dict(form_values(cfg), output_root='  ')
        with self.assertRaisesRegex(ValueError, 'output folder'):
            presentation_config(cfg, fields)
        cfg['stations'].clear()
        with self.assertRaisesRegex(ValueError, 'stations'):
            presentation_config(cfg, form_values(cfg))

    def test_all_evidence_paths_and_directory_children_are_protected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); frames = root/'fits'; frames.mkdir()
            alias = root/'alias'; alias.symlink_to(frames, target_is_directory=True)
            cfg = config(root); station = cfg['stations'][0]
            station.update(source=str(frames), camera_settings_file=str(root/'camera.txt'),
                coordinate_source_file=str(root/'coordinates.json'), source_manifest=str(root/'manifest.json'),
                exposure_evidence={'path': str(root/'exposure.json')})
            cfg['shadow_simulation'] = {'prediction_file': str(root/'prediction.xml')}
            cfg['analysis_import'] = {'parent_run': str(frames), 'source_files': [{'path': str(root/'result.json')}]}
            for path in [alias/'0.fits', root/'curve.csv', root/'camera.txt', root/'coordinates.json',
                         root/'manifest.json', root/'prediction.xml', root/'exposure.json', root/'result.json']:
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'read-only'):
                    protect_destination(cfg, path)
            self.assertEqual(protect_destination(cfg, root/'exports'/'new.json'), root/'exports'/'new.json')

    def test_label_edit_preserves_unknown_stretch_parameters(self):
        dialog = SavedStationDialog.__new__(SavedStationDialog)
        dialog.original = config(Path('/tmp'))['stations'][0]
        values = dict(name='New label', observer='', color='', image_stretch_mode='auto',
                      image_strength='8', image_black='0', image_white='255')
        dialog.initial = dict(values, name='A')
        dialog.values = {key: Mock(get=Mock(return_value=value)) for key, value in values.items()}
        dialog.on_save = Mock(); dialog.window = Mock(); dialog.ui = Mock()
        dialog.save()
        actual = dialog.on_save.call_args.args[0]
        self.assertEqual(actual['image_stretch'], dialog.original['image_stretch'])
        self.assertEqual(actual['exposure_s'], dialog.original['exposure_s'])
        self.assertEqual(actual['name'], 'New label')


if __name__ == '__main__': unittest.main()
