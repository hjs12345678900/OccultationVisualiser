"""Adapt immutable PyMovie/PyOTE run exports into the standalone media contract.

Only saved JSON/CSV/SER evidence is read. No upstream application, scientific
worker, fit, photometry method, source export, or analysis setting is executed
or changed. Existing media readers verify saved counts and frame identity.
"""
import csv
from pathlib import Path
import numpy as np
from .read_frame_sources import SerSource
from .read_station_curves import read_station_curve
from .read_saved_transitions import saved_transitions
from .utc_conventions import utc_ns
from .validate_analysis_run import (AnalysisImportError, file_hash, fit_kind,
    known_exposure, read_object, recording_source, resolve_path, run_evidence)


def _verify_curve(station, cfg):
    """Check complete zero-based frames and exact source UTC without pixel reads."""
    raw_path = Path(station.get('tracking_csv', station['curve']))
    with raw_path.open(encoding='utf-8-sig', newline='') as stream:
        table = csv.DictReader(line for line in stream if not line.startswith('#'))
        required = {'FrameNum', 'timeInfo', 'signal-target', 'xcentroid-target',
                    'ycentroid-target', 'hit-defect-target'}
        missing = sorted(required - set(table.fieldnames or []))
    if missing:
        raise AnalysisImportError('Native CSV lacks saved identity/tracking/quality columns: ' + ', '.join(missing), missing)
    rows, native, _, _ = read_station_curve(station, cfg['date_utc'])
    raw_cfg = dict(station, curve=station['tracking_csv']) if station.get('tracking_csv') else station
    if raw_cfg is not station:
        raw_cfg.pop('tracking_csv')
        raw, raw_native, _, _ = read_station_curve(raw_cfg, cfg['date_utc'])
        if [r.frame for r in raw] != [r.frame for r in rows] or raw_native != native:
            raise AnalysisImportError('Reference-normalized curve differs from raw frame/UTC identity')
    source = SerSource(station['source'], station['ser_byte_order'])
    recording = cfg['recording']
    if source.count != recording.get('frames') or [source.height, source.width] != recording.get('shape_yx'):
        raise AnalysisImportError('Source frame count/shape differs from saved analysis')
    if [r.frame for r in rows] != list(range(source.count)):
        raise AnalysisImportError('Native run must retain every original zero-based frame')
    times = source.timing_records(list(range(source.count)))
    if any(np.datetime64(times[i]['utc_ns'], 'ns') != stamp for i, stamp in enumerate(native)):
        raise AnalysisImportError('Native CSV timestamps differ from the recorded SER trailer')
    if any(rows[index].utc != utc_ns(recording[key]) for index, key in
           ((0, 'first_midpoint_utc'), (-1, 'last_midpoint_utc'))):
        raise AnalysisImportError('Curve endpoints differ from saved exposure midpoints')
    return rows


def _identity(cfg):
    """Read event/target/date labels without inferring target identity from names."""
    target = cfg.get('target', {})
    label = 'UCAC4 ' + str(target['ucac4']) if target.get('ucac4') else target.get('name')
    missing = [name for name, value in (('event', cfg.get('event')), ('target', label),
                                      ('date_utc', cfg.get('date_utc'))) if not value]
    if missing:
        raise AnalysisImportError('Missing saved event identity: ' + ', '.join(missing), missing)
    date = cfg['date_utc']
    if len(date) != 10 or str(utc_ns(date).astype('datetime64[D]')) != date:
        raise AnalysisImportError('Saved date_utc must be YYYY-MM-DD')
    return str(cfg['event']), str(label), date


def _station_identity(cfg, event, parent, paths):
    """Copy explicit observer/geographic fields; folder names supply no identity.

    Coordinates are signed latitude/longitude in degrees and altitude in metres.
    Top-level fields take precedence over the explicit `station` object. An
    event-based placeholder stays editable when no station name was recorded.
    """
    nested = cfg.get('station', {})
    if not isinstance(nested, dict):
        raise AnalysisImportError('Saved station metadata must be a JSON object')
    profile = dict(nested)
    for key in ('station_name', 'observer', 'latitude_deg', 'longitude_deg', 'altitude_m',
                'coordinate_source', 'coordinate_source_file'):
        if key in cfg:
            profile[key] = cfg[key]
    name = profile.get('station_name') or profile.get('name')
    station = dict(name=str(name).strip() if name else event + ' · station')
    for key in ('observer', 'coordinate_source'):
        if profile.get(key) is not None:
            if not isinstance(profile[key], str):
                raise AnalysisImportError(f'Saved {key} must be text')
            if profile[key].strip():
                station[key] = profile[key].strip()
    pair = [profile.get(key) is not None for key in ('latitude_deg', 'longitude_deg')]
    if any(pair) and not all(pair):
        raise AnalysisImportError('Saved station coordinates need both latitude_deg and longitude_deg')
    for key, limit in (('latitude_deg', 90), ('longitude_deg', 180), ('altitude_m', None)):
        value = profile.get(key)
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value) or (limit and abs(value) > limit):
                raise AnalysisImportError(f'Invalid saved station {key}')
            station[key] = value
    if profile.get('coordinate_source_file'):
        source = resolve_path(profile['coordinate_source_file'], parent)
        if not source.is_file():
            raise AnalysisImportError('Saved coordinate evidence file is unavailable', [str(source)])
        station['coordinate_source_file'] = str(source)
        paths.append(source)
    if cfg.get('event_time_utc'):
        utc_ns(cfg['event_time_utc'])
        station['predicted_utc'] = cfg['event_time_utc']
    return station


def import_analysis_run(path, mode='raw', source_override=None, output_root=None):
    """Return a JSON-safe media config from one exact completed native run.

    Parameters are filesystem paths plus `mode` raw/C3/C4. `path` may name a
    verified presentation folder with parent_run.json; `source_override` must
    be the byte-identical SER. `output_root` selects future media output only.
    The function writes nothing and never searches for an alternative analysis.

    Raw uses saved signal-target net ADU. C3/C4 uses saved native_analysis.csv
    plus raw CSV tracking coordinates. Exposure must be recorded/supplied in
    seconds; a cadence-derived estimate is rejected. Start UTC receives half
    exposure only in the existing display reader; saved D/R is unchanged.

    Successful return includes one station and `analysis_import` with input
    hashes, parent identity, fit status and warnings. An explicit no-event fit
    has no D/R overlay and is never classified as a negative observation.
    AnalysisImportError reports invalid evidence and `.missing_inputs` lists
    missing/unsupported fields for one desktop message. I/O errors propagate.
    """
    if mode not in ('raw', 'C3', 'C4'):
        raise AnalysisImportError('Native curve mode must be raw, C3 or C4')
    selected, parent, evidence, paths = run_evidence(path)
    if (parent/'roundtrip_verification.json').is_file():
        from .import_calibrated_run import import_calibrated_run
        return import_calibrated_run(selected, parent, evidence, paths, mode, source_override, output_root)
    cfg, metadata = evidence['resolved_config.json'], evidence['run_metadata.json']
    event, target, date = _identity(cfg)
    exposure = known_exposure(cfg)
    source, source_hash, byte_order = recording_source(cfg, metadata, parent, source_override)
    raw = selected / 'pymovie_native.csv'
    curve = raw if mode == 'raw' else selected / f'pyote_{mode}/native_analysis.csv'
    result_path = selected / f'pyote_{mode}/native_results.json'
    result = read_object(result_path)
    analysis_status = fit_kind(result, mode)
    for required in (raw, curve):
        if not required.is_file():
            raise AnalysisImportError(f'Missing saved curve: {required}', [str(required)])
    paths += [raw, curve, result_path]
    station = _station_identity(cfg, event, parent, paths)
    station.update(curve_format='pymovie_csv', curve=str(curve), target_column='signal-target',
        source=str(source), source_sha256=source_hash, source_first_frame=0,
        exposure_s=exposure, timestamp_reference='start', source_timestamp_reference='start',
        ser_byte_order=byte_order, mapping_tolerance_s=1e-9, source_minus_curve_s=0.,
        native_mode=mode, native_analysis_status=analysis_status,
        timing_source_file=str(result_path), source_manifest=str(parent / 'run_metadata.json'),
        exposure_evidence=dict(path=str(parent / 'resolved_config.json'), exposure_s=exposure,
            source=cfg['recording']['exposure_source'], status='recorded_or_supplied'),
        timing_policy='Inherited native start UTC; display midpoint only; saved D/R unchanged; no camera correction')
    # Event date can be the day after recording began; clock-only CSVs need
    # the independently recorded first exposure date instead.
    first_start = utc_ns(cfg['recording']['first_midpoint_utc'])-np.timedelta64(round(exposure*.5e9), 'ns')
    station['curve_date_utc'] = str(first_start)[:10]
    if mode != 'raw':
        station.update(tracking_csv=str(raw), tracking_target_column='signal-target')
    if analysis_status == 'event_fit':
        station['pyote_result'] = str(result_path)
    try:
        rows = _verify_curve(station, cfg)
        d, r, _ = saved_transitions(station, rows)
    except (ValueError, KeyError, TypeError) as exc:
        if isinstance(exc, AnalysisImportError):
            raise
        raise AnalysisImportError('Saved analysis cannot be imported: ' + str(exc)) from exc
    destination = Path(output_root).expanduser().resolve() if output_root else (
        Path(cfg.get('output_root', parent.parent.parent)).expanduser().resolve() / 'media' / 'occultation_media')
    if any(destination == folder or folder in destination.parents for folder in (selected, parent)):
        raise AnalysisImportError('Media output must be outside the immutable analysis run')
    cadence = float(np.median(np.diff([row.utc for row in rows]) / np.timedelta64(1, 's')))
    start, end = rows[0].utc, rows[-1].utc
    window = 'dr' if d is not None else 'full'
    span = float(((r - d) if d is not None else (end - start)) / np.timedelta64(1, 's'))
    step = max(.01, cadence, (span + 10.) / 1800.)
    warnings = list(evidence['summary.json'].get('warnings', []))
    warnings += evidence['summary.json'].get('gps_calibration', {}).get('warnings', [])
    if analysis_status == 'no_event_found':
        warnings.append('Saved analysis found no event; no D/R overlay is shown. This is not a miss classification.')
    inputs = [dict(path=str(p), sha256=file_hash(p), bytes=p.stat().st_size)
              for p in dict.fromkeys(paths)]
    inputs.append(dict(path=str(source), sha256=source_hash, bytes=source.stat().st_size))
    provenance = dict(schema='native_run_import/v1', selected_run=str(selected), parent_run=str(parent),
        native_mode=mode, analysis_status=analysis_status, source_files=inputs,
        source_sha256_verified=True, source_utc_verified=True, scientific_recomputation=False,
        analysis_files_modified=False, timing_corrections_applied=False, warnings=warnings)
    return dict(event=event, target=target, date_utc=date, alignment='absolute_utc',
        start_utc=str(start), end_utc=str(end), step_s=step, language='both',
        window_mode=window, event_padding_s=5., playback_mode='real_time', gap_mode='keep',
        skip_gaps=False, station_order='input', output_root=str(destination), stations=[station],
        analysis_import=provenance,
        prediction=cfg.get('prediction'), predicted_time_utc=cfg.get('event_time_utc'))
