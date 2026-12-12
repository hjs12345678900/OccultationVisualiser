"""Reject output destinations that could overwrite observation evidence."""
from pathlib import Path

STATION_PATHS = ('curve', 'source', 'pyote_result', 'tracking_csv', 'timing_source_file',
                 'coordinate_source_file', 'source_manifest', 'snr_source_file',
                 'camera_settings_file', 'adv_python', 'calibrated_time_audit')


def protect_destination(cfg, destination):
    """Reject any input file, source directory child, or immutable analysis run.

    Paths are resolved through symlinks. A new run beside an input is allowed;
    a run inside a FITS source directory or adopted analysis is not. This check
    does not modify, repair, delete or replace any filesystem object.
    """
    destination = Path(destination).expanduser().resolve()
    paths = []
    for station in cfg.get('stations', []):
        paths.extend(station[key] for key in STATION_PATHS if station.get(key))
        if station.get('exposure_evidence', {}).get('path'):
            paths.append(station['exposure_evidence']['path'])
    if cfg.get('shadow_simulation', {}).get('prediction_file'):
        paths.append(cfg['shadow_simulation']['prediction_file'])
    imported = cfg.get('analysis_import', {})
    paths.extend(record['path'] for record in imported.get('source_files', []) if record.get('path'))
    paths.extend(imported[key] for key in ('selected_run', 'parent_run') if imported.get(key))
    for value in paths:
        source = Path(value).expanduser().resolve()
        if destination == source or (source.is_dir() and source in destination.parents):
            raise ValueError(f'Observation evidence is read-only; choose another output path / 观测依据只读，请选择其它输出位置: {source}')
    return destination
