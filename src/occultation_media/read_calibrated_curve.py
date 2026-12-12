"""Read adopted native counts and their saved per-frame clock audit, without fitting."""
import csv
from pathlib import Path
import numpy as np
from .station_sample import MediaSample
from .utc_conventions import utc_ns, clock_sequence, midpoint
from .validate_analysis_run import file_hash


def read_time_audit(cfg):
    """Return original-frame IDs mapped to saved raw/corrected starts and exposures.

    The CSV's production hash is mandatory. Times retain datetime64[ns]
    precision, exposures are positive seconds, and unverified clock samples
    remain unavailable. Reading this table never applies a calibration model.
    """
    path = Path(cfg['calibrated_time_audit'])
    if file_hash(path) != cfg.get('calibrated_time_audit_sha256'):
        raise ValueError('Calibrated time audit changed')
    with path.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    result = {}
    for row in rows:
        frame = int(row['frame'])
        if frame < 0 or frame in result:
            raise ValueError('Invalid or duplicate audit frame')
        exposure = float(row['exposure_s'])
        if not np.isfinite(exposure) or exposure <= 0:
            raise ValueError('Invalid audited exposure')
        result[frame] = dict(raw_start=utc_ns(row['raw_start']), exposure_s=exposure,
            corrected_start=utc_ns(row['corrected_start']) if row.get('verified') == 'True' else None)
    if not result:
        raise ValueError('Empty calibrated time audit')
    return result


def _table(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(line for line in stream if not line.startswith('#')))


def _frame(row):
    number = float(row['FrameNum'])
    if not np.isfinite(number) or number < 0 or number != int(number):
        raise ValueError('Calibrated media requires integral original frame IDs')
    return int(number)


def read_calibrated_curve(cfg):
    """Return adopted net-ADU samples and saved corrected start UTC, in frame order.

    The export may contain a contiguous subset of measured source frames.
    Counts come from the adopted PyOTE export; positions/quality come from
    the raw PyMovie CSV. Both clocks must match the same audited frame. The
    display midpoint is corrected_start + exposure/2, exactly once.
    """
    audit = read_time_audit(cfg)
    raw = _table(cfg['tracking_csv'])
    exported = _table(cfg['curve'])
    if not raw or len(exported) < 3:
        raise ValueError('Calibrated media requires at least three saved samples')
    raw_ids, ids = [_frame(r) for r in raw], [_frame(r) for r in exported]
    if raw_ids != list(range(raw_ids[0], raw_ids[-1]+1)) or ids != list(range(ids[0], ids[-1]+1)):
        raise ValueError('Calibrated CSV must preserve contiguous original frame IDs')
    measured_ids = set(raw_ids)
    if any(f not in audit for f in raw_ids) or any(f not in measured_ids for f in ids):
        raise ValueError('Calibrated CSV frame absent from measured clock audit')
    raw_times = clock_sequence(str(audit[raw_ids[0]]['raw_start'])[:10], [r['timeInfo'] for r in raw])
    # Native ADV CSV clocks are rounded to microseconds by PyMovie; the
    # upstream ingestion contract allows 1.5 us. Only this textual check uses
    # that tolerance: original ADV frame -> audited raw UTC remains exact ns.
    tolerance_ns = 1500 if Path(cfg['source']).suffix.lower() == '.adv' else 0
    if any(abs(int((t-audit[f]['raw_start'])/np.timedelta64(1, 'ns'))) > tolerance_ns
           for f, t in zip(raw_ids, raw_times)):
        raise ValueError('Raw photometry UTC differs from time audit')
    if any(audit[f]['corrected_start'] is None for f in ids):
        raise ValueError('Export includes an unverified calibrated frame')
    times = clock_sequence(str(audit[ids[0]]['corrected_start'])[:10], [r['timeInfo'] for r in exported])
    measured = dict(zip(raw_ids, raw))
    samples = []
    for frame, row, stamp in zip(ids, exported, times):
        record, original = audit[frame], measured[frame]
        if stamp != record['corrected_start']:
            raise ValueError('Exported UTC differs from calibrated time audit')
        xy = tuple(float(original[k] or 'nan') for k in ('xcentroid-target', 'ycentroid-target'))
        defect = int(original['hit-defect-target'])
        samples.append(MediaSample(frame, midpoint(stamp, record['exposure_s'], 'start'),
            record['exposure_s'], float(row['signal-target']), (), (0., 0.),
            2 if defect or not np.isfinite(xy).all() else 0, 0, xy))
    if not any(r.valid for r in samples) or any(b.utc <= a.utc for a, b in zip(samples, samples[1:])):
        raise ValueError('Invalid calibrated curve counts or midpoint sequence')
    return samples, times, dict(flux_convention='Saved native net counts',
        timestamp_reference='calibrated exposure start', tracking_source=cfg['tracking_csv'],
        measured_subset=True, calibration_applied_by_importer=False), [
            Path(cfg[k]) for k in ('curve', 'tracking_csv', 'calibrated_time_audit')]
