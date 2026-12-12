"""Exercise current native-run handoff, variable clocks, subset frames and tampering."""
import csv
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import numpy as np
from analysis_run_fixture import make_run, put_json
from occultation_media.import_analysis_run import import_analysis_run
from occultation_media.make_station_media import make_station_media
from occultation_media.read_station_curves import read_station_curve
from occultation_media.prepare_station_frames import StationFrames
from occultation_media.validate_analysis_run import file_hash


def calibrated_fixture(root, *, no_event=False, midnight=False):
    run, source = make_run(root)
    for path in run.glob('pyote_*'):
        shutil.rmtree(path)
    cfg = json.loads((run/'resolved_config.json').read_text())
    start = np.datetime64('2026-10-17T23:59:59.800000000' if midnight else '2026-10-18T09:00:00', 'ns')
    if midnight:
        data = bytearray(source.read_bytes())
        ticks = int(start.astype('int64'))//100+621355968000000000
        data[-48:] = np.array([ticks+i*1000000 for i in range(6)], dtype='<i8').tobytes()
        source.write_bytes(data)
    with (run/'pymovie_native.csv').open() as stream:
        table = list(csv.DictReader(stream))
    for i, row in enumerate(table):
        row['timeInfo'] = '['+str(start+np.timedelta64(i*100000000, 'ns'))[11:]+']'
    def write(path, rows):
        path.parent.mkdir(exist_ok=True)
        with path.open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)
    write(run/'pymovie_native.csv', table)
    audit, exported = [], []
    for i, row in enumerate(table):
        raw = start+np.timedelta64(i*100000000, 'ns')
        corrected = raw+np.timedelta64(3000000+i*100000, 'ns')
        audit.append(dict(frame=i, raw_start=str(raw), corrected_start=str(corrected), exposure_s=.1, verified=True))
        if i >= 1:
            exported.append(dict(row, timeInfo='['+str(corrected)[11:]+']'))
    write(run/'frame_time_audit.csv', audit)
    curve = run/'export/adopted.csv'; write(curve, exported)
    result = dict(mode='calibrated', version='5.8.0', timestamp_reference='start', calibration_applied=True,
        analysis_status='no_event_found' if no_event else 'event_fit', timesAreValid=True,
        contacts_in_intended_regions=True, Dframe=None if no_event else 2., Rframe=None if no_event else 4.,
        Dtime=None if no_event else (0.0032 if midnight else 32400.2032),
        Rtime=None if no_event else (0.2034 if midnight else 32400.4034),
        solution=None if no_event else [2., 4.], xlsxDict={'Derr95':.01, 'Rerr95':.02})
    fit = run/'reimport/native_results.json'; put_json(fit, result)
    put_json(run/'roundtrip_verification.json', dict(status='no_event_found' if no_event else 'verified',
        csv=str(curve), csv_sha256=file_hash(curve), adopted_result=str(fit), adopted_result_sha256=file_hash(fit)))
    cfg['recording'].update(first_midpoint_utc=str(start+np.timedelta64(50000000, 'ns')),
        last_midpoint_utc=str(start+np.timedelta64(550000000, 'ns')))
    put_json(run/'resolved_config.json', cfg)
    metadata = json.loads((run/'run_metadata.json').read_text())
    metadata['input_files'][0].update(sha256=file_hash(source))
    metadata['artifact_hashes'] = {str(p.relative_to(run)):file_hash(p) for p in run.rglob('*') if p.is_file()}
    put_json(run/'run_metadata.json', metadata)
    return run, source


class CalibratedRunImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_variable_calibration_subset_preview_preserves_inputs_and_contacts(self):
        run, source = calibrated_fixture(self.root)
        before = {p:file_hash(p) for p in (self.root/'event').rglob('*') if p.is_file()}
        cfg = import_analysis_run(run)
        station = cfg['stations'][0]
        self.assertEqual(station['native_mode'], 'calibrated')
        rows, _, _, _ = read_station_curve(station, cfg['date_utc'])
        self.assertEqual([r.frame for r in rows], [1, 2, 3, 4, 5])
        self.assertEqual(rows[0].counts, 100)
        self.assertEqual(str(rows[0].utc), '2026-10-18T09:00:00.153100000')
        frames = StationFrames(station, rows)
        try:
            self.assertEqual(frames.mapping, {i:i+1 for i in range(5)})
            self.assertAlmostEqual(frames.records[0]['applied_source_minus_curve_s'], -.0031)
            self.assertAlmostEqual(frames.records[4]['applied_source_minus_curve_s'], -.0035)
            self.assertTrue(all(v['residual_s'] == 0 for v in frames.records.values()))
        finally:
            frames.close()
        cfg['language'] = 'en'
        path = self.root/'project.json'; put_json(path, cfg)
        out = make_station_media(path, self.root/'preview', preview_only=True)
        data = json.loads((out/'media_metadata.json').read_text())
        self.assertEqual(data['stations'][0]['D_utc'], '2026-10-18T09:00:00.203200000')
        self.assertEqual(before, {p:file_hash(p) for p in before})

    def test_midnight_uses_raw_and_corrected_dates_independently(self):
        run, _ = calibrated_fixture(self.root, midnight=True)
        cfg = import_analysis_run(run)
        rows, _, _, _ = read_station_curve(cfg['stations'][0], cfg['date_utc'])
        self.assertEqual(str(rows[0].utc), '2026-10-17T23:59:59.953100000')
        self.assertEqual(str(rows[-1].utc), '2026-10-18T00:00:00.353500000')

    def test_no_event_has_full_window_without_inferred_miss(self):
        run, _ = calibrated_fixture(self.root, no_event=True)
        cfg = import_analysis_run(run)
        self.assertEqual(cfg['window_mode'], 'full')
        self.assertNotIn('pyote_result', cfg['stations'][0])
        self.assertNotIn('outcome', cfg['stations'][0])

    def test_changed_production_artifact_is_rejected_before_import(self):
        run, _ = calibrated_fixture(self.root)
        for name in ('frame_time_audit.csv', 'export/adopted.csv', 'pymovie_native.csv', 'reimport/native_results.json', 'field_positions.json'):
            path = run/name; original = path.read_bytes()
            path.write_bytes(original+b'\n')
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'production hash'):
                import_analysis_run(run)
            path.write_bytes(original)

    def test_reference_mode_is_not_substituted_and_relocation_is_verified(self):
        run, source = calibrated_fixture(self.root)
        with self.assertRaisesRegex(ValueError, 'unnormalized'):
            import_analysis_run(run, mode='C3')
        moved = self.root/'relocated.ser'; source.rename(moved)
        cfg = import_analysis_run(run, source_override=moved)
        self.assertEqual(cfg['stations'][0]['source'], str(moved))

    def test_copied_calibrated_run_uses_local_verified_artifacts(self):
        run, _ = calibrated_fixture(self.root)
        copied = self.root / 'copied-analysis'
        shutil.copytree(run, copied)
        (run/'reimport/native_results.json').unlink()
        project = import_analysis_run(copied)
        station = project['stations'][0]
        self.assertEqual(Path(station['curve']), copied/'export/adopted.csv')
        self.assertEqual(Path(station['pyote_result']), copied/'reimport/native_results.json')
        (copied/'export/adopted.csv').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'production hash'):
            import_analysis_run(copied)

    def test_adv_embedded_exposure_and_ns_clock_are_verified(self):
        from occultation_media.read_adv_frames import AdvSource
        import occultation_media
        run, _ = calibrated_fixture(self.root, no_event=True)
        source = self.root/'original.adv'
        fixture = Path(occultation_media.__file__).parent/'assets/verification/adv2_fixture.adv'
        shutil.copy2(fixture, source)
        decoder = AdvSource(source)
        native = decoder.read_many([0, 1, 2])
        raw, exported, audit = [], [], []
        for frame, (_, timing) in native.items():
            start = np.datetime64('2010-01-01', 'ns')+np.timedelta64(timing['midpoint_timestamp_ns']-timing['exposure_ns']//2, 'ns')
            corrected = start+np.timedelta64(3000000+frame*100000, 'ns')
            row = dict(FrameNum=frame, timeInfo='['+str(start.astype('datetime64[us]'))[11:]+']', **{
                'signal-target':100, 'xcentroid-target':2., 'ycentroid-target':2., 'hit-defect-target':0})
            raw.append(row); exported.append(dict(row, timeInfo='['+str(corrected)[11:]+']'))
            audit.append(dict(frame=frame, raw_start=str(start), corrected_start=str(corrected), exposure_s=.2, verified=True))
        for name, rows in [('pymovie_native.csv', raw), ('export/adopted.csv', exported), ('frame_time_audit.csv', audit)]:
            with (run/name).open('w', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
        cfg = json.loads((run/'resolved_config.json').read_text())
        cfg.update(video=str(source), date_utc='2010-01-01', time={'timestamp_offset_s':0}, event_time_utc=None)
        cfg['recording'].update(frames=3, shape_yx=[4, 8], exposure_source='embedded')
        put_json(run/'resolved_config.json', cfg)
        verification = json.loads((run/'roundtrip_verification.json').read_text())
        verification['csv_sha256'] = file_hash(run/'export/adopted.csv')
        put_json(run/'roundtrip_verification.json', verification)
        metadata = json.loads((run/'run_metadata.json').read_text())
        metadata['input_files'] = [dict(original=str(source), archived=str(source), sha256=file_hash(source), bytes=source.stat().st_size)]
        metadata['artifact_hashes'] = {str(p.relative_to(run)):file_hash(p) for p in run.rglob('*') if p.is_file()}
        put_json(run/'run_metadata.json', metadata)
        project = import_analysis_run(run)
        rows, _, _, _ = read_station_curve(project['stations'][0], project['date_utc'])
        self.assertEqual(str(rows[0].utc), '2010-01-01T00:00:01.103000123')
        frames = StationFrames(project['stations'][0], rows)
        self.assertTrue(all(r['residual_s'] == 0 for r in frames.records.values()))
        frames.close()


if __name__ == '__main__':
    unittest.main()
