"""Exercise PNG-only previews and selected formats with independent timed FITS."""
from pathlib import Path
import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from astropy.io import fits
from PIL import Image
from occultation_media.make_station_media import make_station_media
from occultation_media.prepare_station_frames import StationFrames
from occultation_media.record_media_run import sha256
from occultation_media.station_cli import main


def write_fixture(root, formats=None):
    """Write two offset stations; the second starts between preview contacts."""
    base = np.datetime64('2026-09-12T10:00:00', 'ns')
    stations = []
    for station_index, delay in enumerate((0, 2)):
        source = root/f'fits{station_index}'
        source.mkdir()
        curve = root/f'curve{station_index}.csv'
        lines = ['FrameNum,timeInfo,signal-target,xcentroid-target,ycentroid-target']
        for index in range(15-delay):
            stamp = base+np.timedelta64((index+delay)*200, 'ms')
            lines.append(f'{index},[{str(stamp).split("T")[1]}],100,8,8')
            # Distinct early/later brightness detects a wrong preview stretch anchor.
            pixels = np.arange(256, dtype=np.uint16).reshape(16,16)+(0 if index==0 else 1000)
            fits.writeto(source/f'{index}.fits', pixels,
                         fits.Header({'DATE-OBS':str(stamp), 'EXPTIME':.2}))
        curve.write_text('\n'.join(lines), encoding='utf-8')
        stations.append(dict(name=f'S{station_index}', curve_format='pymovie_csv',
            curve=str(curve), source=str(source), target_column='signal-target',
            exposure_s=.2, timestamp_reference='start', source_timestamp_reference='start',
            mapping_tolerance_s=1e-9))
    config = dict(event='Preview', target='Star', date_utc='2026-09-12',
        alignment='absolute_utc', language='en', step_s=.2, stations=stations,
        start_utc='2026-09-12T10:00:00.1', end_utc='2026-09-12T10:00:02.9')
    if formats is not None:
        config['formats'] = formats
    path = root/'config.json'
    path.write_text(json.dumps(config), encoding='utf-8')
    return path


def metadata(path):
    return json.loads((path/'media_metadata.json').read_text(encoding='utf-8'))


class MediaExportOptionsTests(unittest.TestCase):
    def test_preview_matches_export_without_encoder_or_full_pixel_decode(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            config = write_fixture(root, ['mp4'])
            inputs = [config, *root.glob('*.csv'), *root.glob('fits*/*.fits')]
            original = {path:sha256(path) for path in inputs}
            prepared = []
            prepare = StationFrames.prepare
            def record_prepare(frames, indices):
                prepared.append((frames.cfg['name'], list(indices)))
                return prepare(frames, indices)
            with (patch('occultation_media.make_station_media.encode_station_language', side_effect=AssertionError('No encoding in preview')),
                  patch('occultation_media.encode_station_media.ffmpeg_executable', side_effect=AssertionError('No codec in preview')),
                  patch.object(StationFrames, 'prepare', record_prepare)):
                preview = main([str(config), '--output-dir', str(root/'preview'), '--preview-only'])
            preview_meta = metadata(preview)
            self.assertTrue(preview_meta['preview_only'])
            self.assertEqual([s['matched_images'] for s in preview_meta['stations']], [15,13])
            self.assertFalse(list(preview.rglob('*.mp4'))+list(preview.rglob('*.gif')))
            self.assertTrue(all(0 in indices and len(indices)<10 for _,indices in prepared))
            output = preview_meta['outputs']['en']
            self.assertTrue(output['preview_only'])
            self.assertNotIn('mp4', output)
            self.assertNotIn('duration_s', output)
            self.assertEqual(output['rendered_preview_frames'], 3)
            exported = make_station_media(config, root/'export')
            exported_meta = metadata(exported)
            self.assertEqual([s['stretch'] for s in preview_meta['stations']],
                             [s['stretch'] for s in exported_meta['stations']])
            for key in ('preview', 'contact_sheet'):
                with Image.open(output[key]) as left, Image.open(exported_meta['outputs']['en'][key]) as right:
                    np.testing.assert_array_equal(np.array(left), np.array(right))
            self.assertEqual(original, {path:sha256(path) for path in inputs})

    def test_cli_format_override_preserves_input_and_emits_only_requested_video(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            config = write_fixture(root, ['gif'])
            original = config.read_bytes()
            out = main([str(config), '--output-dir', str(root/'mp4'), '--formats', 'mp4'])
            data = metadata(out)
            self.assertEqual(data['requested_formats'], ['mp4'])
            result = data['outputs']['en']
            self.assertFalse(data['preview_only'])
            self.assertNotIn('gif', result)
            self.assertFalse(list(out.glob('*.gif'))+list(out.glob('*_palette.png')))
            from occultation_media.platform_runtime import ffmpeg_executable
            decoded = subprocess.run([ffmpeg_executable(), '-v', 'error', '-i', result['mp4'],
                                      '-frames:v', '1', '-f', 'null', '-'], capture_output=True)
            self.assertEqual(decoded.returncode, 0, decoded.stderr)
            self.assertEqual(config.read_bytes(), original)
            resolved = json.loads((out/'resolved_config.json').read_text())
            self.assertEqual(resolved['formats'], ['mp4'])

    def test_gif_only_removes_temporary_mp4_and_reports_gif(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            config = write_fixture(root, ['gif'])
            out = make_station_media(config, root/'gif')
            result = metadata(out)['outputs']['en']
            self.assertNotIn('mp4', result)
            self.assertNotIn('mp4_duration_s', result)
            self.assertFalse(list(out.rglob('*.mp4'))+list(out.glob('.gif-source-*')))
            with Image.open(result['gif']) as image:
                self.assertGreater(image.n_frames, 1)

    def test_failed_gif_conversion_cleans_intermediate_and_records_failure(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            config = write_fixture(root, ['gif'])
            run = subprocess.run
            def fail_gif(command, *args, **kwargs):
                if '-lavfi' in command:
                    raise subprocess.CalledProcessError(1, command)
                return run(command, *args, **kwargs)
            out = root/'failed'
            with patch('occultation_media.encode_station_media.subprocess.run', side_effect=fail_gif):
                with self.assertRaises(subprocess.CalledProcessError):
                    make_station_media(config, out)
            self.assertFalse(list(out.rglob('*.mp4'))+list(out.glob('.gif-source-*')))
            self.assertEqual(json.loads((out/'status.json').read_text())['status'], 'failed')

    def test_preview_keeps_utc_validation_and_rejects_invalid_modes_before_run(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()):
            root = Path(temporary)
            config = write_fixture(root)
            for formats in ([], 'mp4', ['avi']):
                with self.assertRaisesRegex(ValueError, 'Formats'):
                    make_station_media(config, root/'invalid', formats=formats)
                self.assertFalse((root/'invalid').exists())
            with self.assertRaises(ValueError):
                make_station_media(config, root/'invalid', verify_only=True, preview_only=True)
            wrong = json.loads(config.read_text())
            wrong['date_utc'] = '2026-09-13'
            config.write_text(json.dumps(wrong))
            with self.assertRaisesRegex(ValueError, 'No source images match'):
                make_station_media(config, root/'wrong', preview_only=True)
            self.assertEqual(json.loads((root/'wrong/status.json').read_text())['status'], 'failed')
            self.assertFalse(list((root/'wrong').glob('*.png')))

    def test_cli_modes_are_mutually_exclusive(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for mode in ('--verify-only', '--quality-only'):
                with self.assertRaises(SystemExit) as raised:
                    main(['unused.json', '--preview-only', mode])
                self.assertEqual(raised.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
