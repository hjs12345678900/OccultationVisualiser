"""Reject changed imported-analysis evidence before preview/export jobs start."""
from pathlib import Path
import contextlib
import io
import json
import tempfile
import unittest
from unittest.mock import patch
from analysis_run_fixture import make_run, put_json
from occultation_media.import_analysis_run import import_analysis_run
from occultation_media.make_station_media import make_station_media
from occultation_media.validate_import_identity import validate_import_identity


class MediaImportIdentityTests(unittest.TestCase):
    def test_changed_saved_csv_is_rejected_before_preview_and_audit_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            run, _ = make_run(root)
            config = root/'media.json'
            put_json(config, import_analysis_run(run, output_root=root/'renders'))
            curve = run/'pymovie_native.csv'
            original = curve.read_bytes()
            modified = original.replace(b',100,', b',101,')
            self.assertEqual(len(original), len(modified))
            self.assertNotEqual(original, modified)
            curve.write_bytes(modified)
            for options in ({'preview_only':True}, {'verify_only':True}):
                out = root/('preview' if 'preview_only' in options else 'audit')
                with self.assertRaisesRegex(ValueError, 'SHA256 changed'):
                    make_station_media(config, out, **options)
                self.assertFalse(out.exists())
                self.assertEqual(curve.read_bytes(), modified)

    def test_unchanged_import_is_checked_once_and_recorded_in_preview_manifest(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            run, _ = make_run(root)
            cfg = import_analysis_run(run, output_root=root/'renders')
            cfg['language'] = 'en'
            config = root/'media.json'
            put_json(config, cfg)
            with patch('occultation_media.validate_import_identity.validate_import_identity', wraps=validate_import_identity) as validate:
                out = make_station_media(config, root/'preview', preview_only=True)
            self.assertEqual(validate.call_count, 1)
            metadata = json.loads((out/'run_metadata.json').read_text())
            recorded = {entry['path'] for entry in metadata['input_files']}
            self.assertTrue({entry['path'] for entry in cfg['analysis_import']['source_files']} <= recorded)
            self.assertTrue(metadata['input_integrity_verified'])

    def test_original_import_hash_stays_pinned_during_startup(self):
        from occultation_media.record_media_run import snapshot_code
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            run, _ = make_run(root)
            cfg = import_analysis_run(run)
            config = root/'media.json'
            put_json(config, cfg)
            evidence = run/'field_positions.json'

            def change_after_preflight(out):
                snapshot_code(out)
                evidence.write_text(evidence.read_text().replace('.5', '.6'))

            out = root/'audit'
            with patch('occultation_media.make_station_media.snapshot_code', side_effect=change_after_preflight):
                with self.assertRaisesRegex(ValueError, 'changed during media generation'):
                    make_station_media(config, out, verify_only=True)
            metadata = json.loads((out/'run_metadata.json').read_text())
            self.assertFalse(metadata['input_integrity_verified'])
            recorded = {v['path']: v['sha256'] for v in metadata['input_files']}
            original = {v['path']: v['sha256'] for v in cfg['analysis_import']['source_files']}
            self.assertEqual(recorded[str(evidence.resolve())], original[str(evidence.resolve())])

    def test_descriptive_event_title_stays_in_preview_directory(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            run, _ = make_run(root)
            cfg = import_analysis_run(run)
            cfg.update(event="Tamriko / UoM: 站点", language="en")
            config = root/'media.json'
            put_json(config, cfg)
            out = make_station_media(config, root/'preview', preview_only=True)
            metadata = json.loads((out/'media_metadata.json').read_text())
            preview = Path(metadata['outputs']['en']['preview'])
            self.assertEqual(preview.parent, out)
            self.assertTrue(preview.is_file())
            self.assertNotIn(':', preview.name)
            self.assertEqual(json.loads((out/'resolved_config.json').read_text())['event'], cfg['event'])

    def test_replaced_calibrated_curve_is_rejected_before_creating_output(self):
        from test_calibrated_run_import import calibrated_fixture
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            run, _ = calibrated_fixture(root)
            cfg = import_analysis_run(run)
            original = Path(cfg['stations'][0]['curve'])
            replacement = root/'other-analysis.csv'
            replacement.write_bytes(original.read_bytes().replace(b',100,',b',700,'))
            self.assertNotEqual(original.read_bytes(),replacement.read_bytes())
            cfg['stations'][0]['curve'] = str(replacement)
            config = root/'media.json'; put_json(config,cfg)
            for options in ({'preview_only':True},{'verify_only':True}):
                out = root/('preview' if 'preview_only' in options else 'audit')
                with self.assertRaisesRegex(ValueError,'outside its verified source manifest'):
                    make_station_media(config,out,**options)
                self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
