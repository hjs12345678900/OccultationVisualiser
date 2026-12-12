"""Create tiny saved-run evidence with exact SER ticks for importer tests."""
import csv
import json
from pathlib import Path
import struct
import numpy as np
from occultation_media.validate_analysis_run import file_hash


def put_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def make_run(root):
    """Create six 2x2 frames and existing native raw/C3/C4 exports, in root only."""
    root = Path(root)
    run = root / 'event/reduction/lightcurve_pipeline/run'
    run.mkdir(parents=True)
    source = root / 'event/source/source.ser'
    source.parent.mkdir()
    start = np.datetime64('2026-10-18T09:00:00', 'ns')
    ticks = int(start.astype('int64')) // 100 + 621355968000000000
    header = bytearray(178)
    header[:14] = b'LUCAM-RECORDER'
    struct.pack_into('<7I', header, 14, 0, 0, 0, 2, 2, 16, 6)
    source.write_bytes(header + np.arange(24, dtype='<u2').tobytes()
                      + np.array([ticks+i*1000000 for i in range(6)], dtype='<i8').tobytes())
    columns = ['FrameNum', 'timeInfo', 'signal-target', 'xcentroid-target', 'ycentroid-target', 'hit-defect-target']
    rows = [[i, f'[09:00:00.{i}000000]', 20 if i in (2,3) else 100, .5, .5, 0] for i in range(6)]
    with (run/'pymovie_native.csv').open('w') as stream:
        writer = csv.writer(stream); writer.writerow(columns); writer.writerows(rows)
    for mode in ('raw', 'C3', 'C4'):
        folder = run / f'pyote_{mode}'
        folder.mkdir()
        result = dict(mode=mode, version='5.8.0', analysis_status='event_fit',
                      normalization_window=0 if mode=='raw' else 11, timesAreValid=True,
                      Dframe=2., Rframe=4., Dtime=32400.2, Rtime=32400.4,
                      solution=[2.,4.], xlsxDict={'Derr95':.01, 'Rerr95':.02})
        put_json(folder/'native_results.json', result)
        with (folder/'native_analysis.csv').open('w') as stream:
            writer=csv.writer(stream); writer.writerow(columns[:3])
            writer.writerows([*row[:2], row[2]+7] for row in rows)
    cfg = dict(schema_version=1, event='2052_Tamriko', date_utc='2026-10-18',
               video=str(source), output_root=str(root/'event'), target={'ucac4':'382-122406'},
               event_time_utc='2026-10-18T09:00:00.3',
               time={'ser_timestamp_reference':'start', 'timestamp_offset_s':0, 'exposure_seconds':.1},
               photometry={'backend':'pymovie_pyote'}, recording=dict(frames=6, shape_yx=[2,2],
               first_midpoint_utc='2026-10-18T09:00:00.050000000',
               last_midpoint_utc='2026-10-18T09:00:00.550000000', exposure_source='supplied'))
    put_json(run/'resolved_config.json',cfg)
    put_json(run/'status.json',dict(status='complete'))
    put_json(run/'summary.json',dict(backend='pymovie_pyote'))
    put_json(run/'field_positions.json',dict(target_xy=[.5,.5]))
    put_json(run/'run_metadata.json',dict(status='complete',input_integrity_verified=True,
             input_files=[dict(original=str(source),archived=str(source),sha256=file_hash(source),bytes=source.stat().st_size)]))
    return run, source
