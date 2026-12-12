"""Import v0.15 native round-trip results using production hashes and frame audits."""
from pathlib import Path, PureWindowsPath
import numpy as np
from .validate_analysis_run import AnalysisImportError, read_object, file_hash, recording_source
from .read_calibrated_curve import read_calibrated_curve
from .read_saved_transitions import saved_transitions
from .prepare_station_frames import StationFrames


def import_calibrated_run(selected, parent, evidence, paths, mode, source_override, output_root):
    """Return a media project for the adopted unnormalized SER/ADV fit.

    CSV counts, calibrated exposure starts and original frame IDs are consumed
    verbatim. Per-frame raw starts/exposures bind images to the saved clock
    audit. This reader neither evaluates a calibration nor refits an event.
    Generated artifacts must match hashes recorded at run completion; the
    resolved configuration and root metadata remain declaration records.
    """
    from .import_analysis_run import _identity, _station_identity
    if selected != parent:
        raise AnalysisImportError('Import the completed calibrated run, not a legacy presentation folder')
    if mode != 'raw':
        raise AnalysisImportError('Calibrated native runs contain the unnormalized raw curve only')
    cfg, metadata = evidence['resolved_config.json'], evidence['run_metadata.json']
    event, target, date = _identity(cfg)
    # The producer uses OS-native separators in its relative manifest keys.
    artifacts = {PureWindowsPath(key).as_posix(): digest
                 for key, digest in metadata.get('artifact_hashes', {}).items()}

    def artifact(path):
        path = Path(path).resolve()
        if not path.is_relative_to(parent):
            raise AnalysisImportError('Adopted calibrated artifact must belong to the selected run')
        if not path.is_file() or artifacts.get(path.relative_to(parent).as_posix()) != file_hash(path):
            raise AnalysisImportError('Calibrated artifact changed or lacks production hash: ' + str(path))
        paths.append(path)
        return path

    def adopted_artifact(recorded_path, digest):
        # A copied run still contains the producer's absolute paths. Match the
        # recorded relative suffix and hash, then read only the selected copy.
        recorded = PureWindowsPath(recorded_path).as_posix()
        matches = [name for name, value in artifacts.items()
                   if value == digest and (recorded == name or recorded.endswith('/' + name))]
        if len(matches) != 1:
            raise AnalysisImportError('Adopted artifact lacks a unique production path and hash: ' + recorded)
        return artifact(parent / matches[0])

    for name in ('summary.json', 'field_positions.json'):
        artifact(parent/name)
    verification = read_object(artifact(parent/'roundtrip_verification.json'))
    curve = adopted_artifact(verification['csv'], verification.get('csv_sha256'))
    result_path = adopted_artifact(verification['adopted_result'], verification.get('adopted_result_sha256'))
    raw = artifact(parent/'pymovie_native.csv')
    audit = artifact(parent/'frame_time_audit.csv')
    result = read_object(result_path)
    status = result.get('analysis_status')
    if result.get('mode') != 'calibrated' or result.get('timestamp_reference') != 'start' or result.get('calibration_applied') is not True:
        raise AnalysisImportError('Adopted result must declare calibrated exposure-start timing')
    contacts = [result.get(k) for k in ('Dframe', 'Rframe', 'Dtime', 'Rtime')]
    if status == 'no_event_found':
        if verification.get('status') != 'no_event_found' or any(v is not None for v in contacts) or result.get('solution') is not None:
            raise AnalysisImportError('Contradictory no-event round-trip result')
    elif status == 'event_fit':
        if (verification.get('status') != 'verified' or result.get('timesAreValid') is not True
                or result.get('contacts_in_intended_regions') is not True or result.get('choleskyFailed')
                or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v) for v in contacts)):
            raise AnalysisImportError('Invalid adopted calibrated contacts')
    else:
        raise AnalysisImportError('Unsupported calibrated analysis status')
    source, digest, order = recording_source(cfg, metadata, parent, source_override, allow_adv=True)
    station = _station_identity(cfg, event, parent, paths)
    station.update(curve_format='pymovie_csv', curve=str(curve), target_column='signal-target',
        tracking_csv=str(raw), calibrated_time_audit=str(audit),
        calibrated_time_audit_sha256=file_hash(audit), source=str(source), source_sha256=digest,
        source_first_frame=0, source_minus_curve_s=0., mapping_tolerance_s=1e-9,
        timestamp_reference='start', source_timestamp_reference='start',
        native_mode='calibrated', native_analysis_status=status, timing_source_file=str(result_path),
        source_manifest=str(parent/'run_metadata.json'),
        timing_policy='Saved calibrated starts; original images verified against per-frame raw clock audit')
    if order:
        station['ser_byte_order'] = order
    rows, _, _, _ = read_calibrated_curve(station)
    station['exposure_s'] = rows[0].exposure_s
    if source.suffix.lower() == '.ser':
        if cfg.get('time', {}).get('ser_timestamp_reference') != 'start' or cfg['time'].get('timestamp_offset_s', 0) != 0:
            raise AnalysisImportError('Calibrated SER requires unchanged embedded exposure starts')
        exposure = cfg['time'].get('exposure_seconds')
        if (cfg['recording'].get('exposure_source') not in ('supplied', 'embedded')
                or exposure is None or any(not np.isclose(r.exposure_s, exposure, rtol=0, atol=1e-9) for r in rows)):
            raise AnalysisImportError('Audited SER exposure differs from actual supplied exposure')
    frames = StationFrames(station, rows)
    try:
        shape = [frames.reader.metadata['height'], frames.reader.metadata['width']]
        if frames.reader.count != cfg['recording']['frames'] or shape != cfg['recording']['shape_yx']:
            raise AnalysisImportError('Original recording count/shape differs from calibrated run')
        if len(frames.mapping) != len(rows):
            raise AnalysisImportError('Calibrated curve lacks one-to-one original frame identity')
    finally:
        frames.close()
    if status == 'event_fit':
        station['pyote_result'] = str(result_path)
    d, r, _ = saved_transitions(station, rows)
    destination = Path(output_root or (parent.parent.parent/'media/occultation_media')).expanduser().resolve()
    if destination == parent or parent in destination.parents:
        raise AnalysisImportError('Media output must be outside the immutable analysis run')
    warnings = list(evidence['summary.json'].get('warnings', []))
    if status == 'no_event_found':
        warnings.append('Saved analysis found no event; this is not a miss classification.')
    inputs = [dict(path=str(p), sha256=file_hash(p), bytes=p.stat().st_size)
              for p in dict.fromkeys(paths)]
    inputs.append(dict(path=str(source), sha256=digest, bytes=source.stat().st_size))
    span = float(((r-d) if d is not None else rows[-1].utc-rows[0].utc)/np.timedelta64(1, 's'))
    cadence = float(np.median(np.diff([v.utc for v in rows])/np.timedelta64(1, 's')))
    return dict(event=event, target=target, date_utc=date, alignment='absolute_utc',
        start_utc=str(rows[0].utc), end_utc=str(rows[-1].utc), step_s=max(.01, cadence, (span+10)/1800),
        language='both', window_mode='dr' if d is not None else 'full', event_padding_s=5.,
        playback_mode='real_time', gap_mode='keep', skip_gaps=False, station_order='input',
        output_root=str(destination), stations=[station], prediction=cfg.get('prediction'),
        predicted_time_utc=cfg.get('event_time_utc'), analysis_import=dict(schema='native_run_import/v1',
            selected_run=str(selected), parent_run=str(parent), native_mode='calibrated', analysis_status=status,
            source_files=inputs, source_sha256_verified=True, source_utc_verified=True,
            scientific_recomputation=False, analysis_files_modified=False, timing_corrections_applied=False,
            inherited_calibrated_times=True, warnings=warnings))
