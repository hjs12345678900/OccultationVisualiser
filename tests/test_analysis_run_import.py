"""Verify saved-analysis handoff without running or altering scientific workers."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from analysis_run_fixture import make_run, put_json
from occultation_media.import_analysis_run import import_analysis_run, AnalysisImportError
from occultation_media.make_station_media import make_station_media
from occultation_media.read_station_curves import read_station_curve
from occultation_media.validate_analysis_run import file_hash


class AnalysisRunImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.run, self.source = make_run(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def change(self, file, **changes):
        path=self.run/file
        value=json.loads(path.read_text());value.update(changes);put_json(path,value)

    def snapshot(self):
        return {str(p):file_hash(p) for p in (self.root/'event').rglob('*') if p.is_file()}

    def test_raw_import_and_media_verification_preserve_every_source(self):
        before=self.snapshot()
        cfg=import_analysis_run(self.run)
        station=cfg['stations'][0]
        self.assertEqual(station['ser_byte_order'],'little')
        self.assertEqual(station['native_analysis_status'],'event_fit')
        self.assertEqual(cfg['window_mode'],'dr')
        self.assertTrue(cfg['analysis_import']['source_sha256_verified'])
        path=self.root/'media.json';put_json(path,cfg)
        out=make_station_media(path,self.root/'verified',verify_only=True)
        self.assertEqual(json.loads((out/'status.json').read_text())['status'],'complete')
        self.assertEqual(before,self.snapshot())

    def test_reference_modes_keep_saved_flux_and_raw_tracking(self):
        for mode in ('C3','C4'):
            with self.subTest(mode=mode):
                cfg=import_analysis_run(self.run,mode=mode)
                station=cfg['stations'][0]
                self.assertEqual(station['tracking_csv'],str(self.run/'pymovie_native.csv'))
                rows,_,_,_=read_station_curve(station,cfg['date_utc'])
                self.assertEqual(rows[0].counts,107)
                self.assertEqual(rows[0].target_xy,(.5,.5))

    def test_verified_presentation_uses_parent_identity_but_selected_fit(self):
        selected=self.root/'presentation';selected.mkdir()
        shutil.copy(self.run/'pymovie_native.csv',selected/'pymovie_native.csv')
        shutil.copytree(self.run/'pyote_C3',selected/'pyote_C3')
        put_json(selected/'parent_run.json',dict(parent_run=str(self.run),
                 native_csv_sha256=file_hash(self.run/'pymovie_native.csv')))
        cfg=import_analysis_run(selected,mode='C3')
        self.assertEqual(cfg['analysis_import']['parent_run'],str(self.run))
        self.assertEqual(cfg['stations'][0]['pyote_result'],str(selected/'pyote_C3/native_results.json'))
        with (selected/'pymovie_native.csv').open('a') as stream:stream.write('\n')
        with self.assertRaisesRegex(AnalysisImportError,'differs'):
            import_analysis_run(selected,mode='C3')

    def test_explicit_no_event_retains_evidence_without_negative_classification(self):
        self.change('pyote_raw/native_results.json',analysis_status='no_event_found',solution=None,
                    Dframe=None,Rframe=None,Dtime=None,Rtime=None,xlsxDict={})
        cfg=import_analysis_run(self.run)
        station=cfg['stations'][0]
        self.assertNotIn('pyote_result',station)
        self.assertEqual(station['timing_source_file'],str(self.run/'pyote_raw/native_results.json'))
        self.assertEqual(cfg['window_mode'],'full')
        self.assertNotIn('outcome',station)
        path=self.root/'no_event.json';put_json(path,cfg)
        out=make_station_media(path,self.root/'no_event',verify_only=True)
        self.assertEqual(json.loads((out/'status.json').read_text())['status'],'complete')

    def test_partial_or_contradictory_fit_is_rejected(self):
        self.change('pyote_raw/native_results.json',Rtime=None)
        with self.assertRaisesRegex(AnalysisImportError,'incomplete'):
            import_analysis_run(self.run)
        self.change('pyote_raw/native_results.json',analysis_status='no_event_found')
        with self.assertRaisesRegex(AnalysisImportError,'contradictory'):
            import_analysis_run(self.run)

    def test_old_valid_fit_without_analysis_status_remains_supported(self):
        self.change('pyote_raw/native_results.json',analysis_status=None)
        self.assertEqual(import_analysis_run(self.run)['analysis_import']['analysis_status'],'event_fit')

    def test_unsupported_timing_lists_missing_inputs_together(self):
        cfg=json.loads((self.run/'resolved_config.json').read_text())
        cfg['recording']['exposure_source']='median_frame_interval'
        cfg['time']['ser_timestamp_reference']='midpoint'
        cfg['time']['timestamp_offset_s']=.1
        put_json(self.run/'resolved_config.json',cfg)
        with self.assertRaises(AnalysisImportError) as error:
            import_analysis_run(self.run)
        self.assertEqual(len(error.exception.missing_inputs),3)

    def test_failure_status_wrong_mode_and_changed_source_are_rejected(self):
        self.change('status.json',status='failed')
        with self.assertRaisesRegex(AnalysisImportError,'not complete'):
            import_analysis_run(self.run)
        self.change('status.json',status='complete')
        self.change('pyote_raw/native_results.json',mode='C3')
        with self.assertRaisesRegex(AnalysisImportError,'mode'):
            import_analysis_run(self.run)
        self.change('pyote_raw/native_results.json',mode='raw')
        with self.source.open('ab') as stream:stream.write(b'x')
        with self.assertRaisesRegex(AnalysisImportError,'SHA256'):
            import_analysis_run(self.run)

    def test_relocated_source_requires_byte_identity(self):
        moved=self.root/'moved.ser';self.source.rename(moved)
        with self.assertRaises(AnalysisImportError) as error:
            import_analysis_run(self.run)
        self.assertEqual(error.exception.missing_inputs,['source_override'])
        cfg=import_analysis_run(self.run,source_override=moved)
        self.assertEqual(cfg['stations'][0]['source'],str(moved))

    def test_rejects_csv_utc_or_frame_identity_changes(self):
        curve=self.run/'pymovie_native.csv';text=curve.read_text()
        curve.write_text(text.replace('[09:00:00.2000000]','[09:00:00.2100000]'))
        with self.assertRaisesRegex(AnalysisImportError,'SER trailer'):
            import_analysis_run(self.run)
        curve.write_text(text.replace('0,[09:', '1,[09:'))
        with self.assertRaises(AnalysisImportError):import_analysis_run(self.run)

    def test_output_cannot_target_an_immutable_run(self):
        with self.assertRaisesRegex(AnalysisImportError,'outside'):
            import_analysis_run(self.run,output_root=self.run/'media')

    def test_prediction_and_explicit_station_identity_are_preserved(self):
        prediction='2026-10-18T09:00:00.3001234Z'
        self.change('resolved_config.json',event_time_utc=prediction,station_name='UoM_2',
                    observer='Sam He',latitude_deg=-37.8,longitude_deg=144.9,altitude_m=25.)
        before=self.snapshot()
        cfg=import_analysis_run(self.run)
        station=cfg['stations'][0]
        self.assertEqual(station['predicted_utc'],prediction)
        self.assertEqual(station['name'],'UoM_2')
        self.assertEqual(station['observer'],'Sam He')
        self.assertEqual(station['latitude_deg'],-37.8)
        self.assertEqual(station['longitude_deg'],144.9)
        self.assertEqual(station['altitude_m'],25.)
        self.assertEqual(before,self.snapshot())

    def test_missing_prediction_and_station_identity_are_not_guessed(self):
        self.change('resolved_config.json',event_time_utc=None,output_root=str(self.root/'events'))
        station=import_analysis_run(self.run)['stations'][0]
        self.assertNotIn('predicted_utc',station)
        self.assertNotIn('observer',station)
        self.assertNotIn('latitude_deg',station)
        self.assertEqual(station['name'],'2052_Tamriko · station')

    def test_partial_explicit_coordinates_are_rejected(self):
        self.change('resolved_config.json',latitude_deg=-37.8)
        with self.assertRaisesRegex(AnalysisImportError,'both latitude_deg'):
            import_analysis_run(self.run)

    def test_missing_native_quality_column_is_not_assumed_valid(self):
        curve=self.run/'pymovie_native.csv'
        curve.write_text(curve.read_text().replace('hit-defect-target','unrelated-column'))
        with self.assertRaisesRegex(AnalysisImportError,'quality columns'):
            import_analysis_run(self.run)


if __name__=='__main__':unittest.main()
