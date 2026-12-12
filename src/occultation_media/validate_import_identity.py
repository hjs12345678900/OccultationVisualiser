"""Recheck imported saved-analysis evidence at each delivery execution boundary."""
from pathlib import Path
import re
from .validate_analysis_run import AnalysisImportError, file_hash


def validate_import_identity(cfg, verified_paths=()):
    """Return validated source records or [] for legacy configs without import data.

    `cfg` is the JSON-safe media config. Its native_run_import/v1 source_files
    list must contain unique absolute file paths, integer byte sizes and SHA256
    strings. Every file is opened read-only; mismatches fail before rendering.
    This checks evidence identity, not scientific correctness of the saved fit.

    Stations carrying source_manifest or calibrated_time_audit are imported
    analysis stations. Their actual scientific input paths must belong to this
    same verified manifest; otherwise a replaced path could bypass the hashes.
    Presentation fields and separately added manual stations remain editable.

    `verified_paths` may contain absolute paths whose bytes and hash the caller
    has just verified against this same manifest during this execution. It is
    an in-process optimization only, never a value loaded from config. Skipped
    files still receive path/existence/size validation. No files are written.
    """
    if 'analysis_import' not in cfg:
        return []
    imported = cfg['analysis_import']
    if not isinstance(imported, dict) or imported.get('schema') != 'native_run_import/v1':
        raise AnalysisImportError('Unsupported or invalid analysis import provenance')
    records = imported.get('source_files')
    if not isinstance(records, list) or not records:
        raise AnalysisImportError('Analysis import requires a nonempty source_files manifest')
    skipped = set()
    for value in verified_paths:
        path = Path(value)
        if not path.is_absolute():
            raise AnalysisImportError('Already-verified source paths must be absolute')
        skipped.add(path.resolve())
    seen = set()
    for record in records:
        if not isinstance(record, dict) or set(record) != {'path', 'sha256', 'bytes'}:
            raise AnalysisImportError('Invalid imported source record structure')
        if not isinstance(record['path'], str) or not Path(record['path']).is_absolute():
            raise AnalysisImportError('Imported source paths must be absolute')
        path = Path(record['path'])
        resolved = path.resolve()
        if resolved in seen:
            raise AnalysisImportError('Duplicate imported source identity')
        seen.add(resolved)
        size = record['bytes']
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise AnalysisImportError('Imported source byte count must be a nonnegative integer')
        digest = record['sha256']
        if not isinstance(digest, str) or re.fullmatch(r'[0-9a-f]{64}', digest) is None:
            raise AnalysisImportError('Imported source SHA256 must contain 64 lowercase hexadecimal digits')
        if not path.is_file() or path.stat().st_size != size:
            raise AnalysisImportError(f'Imported analysis evidence changed or disappeared: {path}')
        if resolved not in skipped and file_hash(path) != digest:
            raise AnalysisImportError(f'Imported analysis evidence SHA256 changed: {path}')
    if skipped - seen:
        raise AnalysisImportError('Already-verified paths must belong to the imported source manifest')
    scientific_paths = ('curve', 'source', 'tracking_csv', 'pyote_result', 'timing_source_file',
                        'source_manifest', 'calibrated_time_audit', 'coordinate_source_file',
                        'snr_source_file', 'camera_settings_file')
    for station in cfg.get('stations', []):
        if not station.get('source_manifest') and not station.get('calibrated_time_audit'):
            continue
        for key in scientific_paths:
            value = station.get(key)
            if not value:
                continue
            path = Path(value)
            if not path.is_absolute() or path.resolve() not in seen:
                raise AnalysisImportError(f'Imported station {key} is outside its verified source manifest: {path}')
        exposure_path = station.get('exposure_evidence', {}).get('path')
        if exposure_path and (not Path(exposure_path).is_absolute() or Path(exposure_path).resolve() not in seen):
            raise AnalysisImportError('Imported station exposure evidence is outside its verified source manifest')
    return records
