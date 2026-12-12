"""Reject stale saved-analysis evidence before a delivery reads a changed curve."""
import copy
from pathlib import Path
import tempfile
import unittest
from analysis_run_fixture import make_run
from occultation_media.import_analysis_run import import_analysis_run
from occultation_media.validate_analysis_run import AnalysisImportError
from occultation_media.validate_import_identity import validate_import_identity


class ImportIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name).resolve()
        self.run,self.source=make_run(self.root)
        self.cfg=import_analysis_run(self.run)

    def tearDown(self):self.temp.cleanup()

    def test_unchanged_sources_and_legacy_config(self):
        records=validate_import_identity(self.cfg)
        self.assertEqual(records,self.cfg['analysis_import']['source_files'])
        self.assertEqual(validate_import_identity({'event':'legacy'}),[])
        self.assertEqual(validate_import_identity(self.cfg,verified_paths=[self.source]),records)

    def test_changed_csv_with_same_size_is_rejected(self):
        curve=self.run/'pymovie_native.csv'
        curve.write_bytes(curve.read_bytes().replace(b',100,',b',101,'))
        with self.assertRaisesRegex(AnalysisImportError,'SHA256 changed'):
            validate_import_identity(self.cfg)

    def test_invalid_manifest_structure_or_relative_path_is_rejected(self):
        for change in ({'path':'relative.csv'}, {'sha256':'bad'}, {'bytes':True}, {'extra':'ignored'}):
            with self.subTest(change=change):
                cfg=copy.deepcopy(self.cfg)
                cfg['analysis_import']['source_files'][0].update(change)
                with self.assertRaises(AnalysisImportError):validate_import_identity(cfg)
        cfg=copy.deepcopy(self.cfg)
        cfg['analysis_import']['source_files'].append(cfg['analysis_import']['source_files'][0])
        with self.assertRaisesRegex(AnalysisImportError,'Duplicate'):validate_import_identity(cfg)

    def test_skip_requires_manifest_identity_and_absolute_path(self):
        for value in ('relative.ser',self.root/'unlisted.ser'):
            with self.subTest(value=value),self.assertRaises(AnalysisImportError):
                validate_import_identity(self.cfg,verified_paths=[value])

    def test_replaced_scientific_paths_cannot_bypass_the_import_manifest(self):
        replacement = self.root/'other-source.csv'
        replacement.write_bytes((self.run/'pymovie_native.csv').read_bytes())
        for key in ('curve','source','tracking_csv','pyote_result','timing_source_file',
                    'source_manifest','calibrated_time_audit','coordinate_source_file',
                    'snr_source_file','camera_settings_file'):
            with self.subTest(key=key):
                cfg = copy.deepcopy(self.cfg)
                cfg['stations'][0][key] = str(replacement)
                with self.assertRaisesRegex(AnalysisImportError,'outside its verified source manifest'):
                    validate_import_identity(cfg)

    def test_display_changes_and_an_added_manual_station_remain_allowed(self):
        cfg = copy.deepcopy(self.cfg)
        cfg.update(event='Edited display title',start_utc='2026-10-18T09:00:00')
        cfg['stations'][0].update(name='Display name',color='#abcdef')
        manual = self.root/'manual.csv'; manual.write_text('independent manual evidence')
        cfg['stations'].append(dict(name='Manual station',curve=str(manual),source=str(manual),native_mode='raw'))
        self.assertEqual(validate_import_identity(cfg),cfg['analysis_import']['source_files'])


if __name__=='__main__':unittest.main()
