"""Validate saved native-run identity without running or modifying analysis code."""
import hashlib
import json
import math
from pathlib import Path
import re
import struct


class AnalysisImportError(ValueError):
    """Import failure with text field names the desktop can display together."""
    def __init__(self, message, missing_inputs=()):
        super().__init__(message)
        self.missing_inputs = list(missing_inputs)


def read_object(path):
    """Read an existing UTF-8 JSON object; never create a source-side file."""
    path = Path(path)
    if not path.is_file():
        raise AnalysisImportError(f'Missing analysis evidence: {path}', [str(path)])
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
    except (ValueError, UnicodeError) as exc:
        raise AnalysisImportError(f'Invalid analysis JSON: {path}') from exc
    if not isinstance(value, dict):
        raise AnalysisImportError(f'Expected a JSON object: {path}')
    return value


def file_hash(path):
    """Return SHA256 with bounded memory; source files are opened read-only."""
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def resolve_path(value, base):
    """Resolve a recorded absolute or base-relative path, including symlinks."""
    path = Path(value).expanduser()
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def run_evidence(path):
    """Return selected/parent runs, saved objects and exact small input paths.

    A presentation folder may inherit one completed parent only when its
    unchanged native CSV and the parent's CSV match the link's SHA256.
    Both independent completion records and explicit native backend are required.
    """
    selected = Path(path).expanduser().resolve()
    if not selected.is_dir():
        raise AnalysisImportError('Choose an exact analysis run directory', ['analysis_run'])
    parent, paths = selected, []
    link_path = selected / 'parent_run.json'
    if link_path.is_file() and not (selected / 'status.json').exists():
        link = read_object(link_path)
        if not link.get('parent_run') or not re.fullmatch(r'[0-9a-fA-F]{64}', str(link.get('native_csv_sha256', ''))):
            raise AnalysisImportError('Presentation link requires parent_run and native_csv_sha256')
        parent = resolve_path(link['parent_run'], selected)
        if parent == selected:
            raise AnalysisImportError('Presentation folder cannot be its own parent')
        for folder in (selected, parent):
            csv = folder / 'pymovie_native.csv'
            if not csv.is_file() or file_hash(csv) != link['native_csv_sha256'].lower():
                raise AnalysisImportError('Presentation CSV differs from its recorded parent')
            paths.append(csv)
        paths.append(link_path)
    names = ('status.json', 'run_metadata.json', 'resolved_config.json', 'summary.json', 'field_positions.json')
    values = {name: read_object(parent / name) for name in names}
    if any(values[name].get('status') not in ('complete', 'complete_with_warnings')
           for name in ('status.json', 'run_metadata.json')):
        raise AnalysisImportError('Analysis run is not complete; failed or running output cannot be imported')
    metadata = values['run_metadata.json']
    if metadata.get('input_integrity_verified') is not True:
        raise AnalysisImportError('Analysis run lacks verified input integrity')
    if values['summary.json'].get('backend') != 'pymovie_pyote':
        raise AnalysisImportError('Choose a saved native PyMovie/PyOTE run')
    if values['resolved_config.json'].get('photometry', {}).get('backend') != 'pymovie_pyote':
        raise AnalysisImportError('Saved backend declarations disagree')
    return selected, parent, values, paths + [parent / name for name in names]


def known_exposure(cfg):
    """Return recorded/supplied exposure seconds, rejecting a cadence estimate."""
    time, recording = cfg.get('time', {}), cfg.get('recording', {})
    missing = []
    if time.get('ser_timestamp_reference') != 'start':
        missing.append('supported SER timestamp convention: start')
    if time.get('timestamp_offset_s') != 0:
        missing.append('supported native timestamp_offset_s: 0')
    exposure = time.get('exposure_seconds')
    if isinstance(exposure, bool) or not isinstance(exposure, (int, float)) or not math.isfinite(exposure) or exposure <= 0:
        missing.append('actual exposure_seconds')
    if recording.get('exposure_source') not in ('supplied', 'embedded'):
        missing.append('actual exposure evidence; median frame interval is not exposure')
    if missing:
        raise AnalysisImportError('Cannot import ambiguous timing: ' + '; '.join(missing), missing)
    return float(exposure)


def recording_source(cfg, metadata, parent, override=None, *, allow_adv=False):
    """Resolve and hash the exact recorded SER; translate the saved byte order.

    The analysis reader's default historical `pymovie` convention means endian
    flag 0 is little-endian. The media reader's `header` mode means flag 1 is
    little-endian, so the adapter must pass explicit `little` or `big`.
    """
    records = [r for r in metadata.get('input_files', []) if r.get('original') == cfg.get('video')]
    if len(records) != 1 or not re.fullmatch(r'[0-9a-fA-F]{64}', str(records[0].get('sha256', ''))):
        raise AnalysisImportError('Original recording provenance is missing or ambiguous')
    record = records[0]
    candidates = [override] if override else [cfg.get('video'), record.get('archived')]
    source = next((p for value in candidates if value and (p := resolve_path(value, parent)).is_file()), None)
    if source is None:
        raise AnalysisImportError('Original recording unavailable; choose the identical relocated SER', ['source_override'])
    if record.get('bytes') != source.stat().st_size or file_hash(source) != record['sha256'].lower():
        raise AnalysisImportError('Recording bytes/SHA256 differ from the native analysis input')
    if source.suffix.lower() == '.adv' and allow_adv:
        return source, record['sha256'].lower(), None
    if source.suffix.lower() != '.ser':
        raise AnalysisImportError('Native run import requires a supported SER/ADV recording')
    with source.open('rb') as stream:
        header = stream.read(178)
    if len(header) != 178 or header[:14] != b'LUCAM-RECORDER':
        raise AnalysisImportError('Invalid SER recording header')
    flag = struct.unpack_from('<I', header, 22)[0]
    if flag not in (0, 1):
        raise AnalysisImportError('Invalid SER endian flag')
    convention = cfg.get('time', {}).get('ser_endianness', 'pymovie')
    if convention not in ('pymovie', '<', '>'):
        raise AnalysisImportError('Unsupported saved SER byte-order convention')
    order = ('little' if flag == 0 else 'big') if convention == 'pymovie' else ('little' if convention == '<' else 'big')
    return source, record['sha256'].lower(), order


def fit_kind(result, mode):
    """Classify an intact saved fit or explicit no-event analysis, never a miss."""
    if result.get('mode') != mode or result.get('normalization_window') != (0 if mode == 'raw' else 11):
        raise AnalysisImportError('Selected native mode/normalization differs from saved result')
    keys = ('Dframe', 'Rframe', 'Dtime', 'Rtime')
    present = [result.get(key) is not None for key in keys]
    status = result.get('analysis_status')
    if status == 'no_event_found':
        if any(present) or result.get('solution') is not None:
            raise AnalysisImportError('No-event analysis contains contradictory saved transitions')
        return 'no_event_found'
    if status not in (None, 'event_fit') or not all(present):
        raise AnalysisImportError('Saved D/R is incomplete or ambiguous; partial contacts cannot be discarded')
    if result.get('timesAreValid') is not True or any(isinstance(result[k], bool) or not isinstance(result[k], (int, float))
            or not math.isfinite(result[k]) for k in keys):
        raise AnalysisImportError('Saved PyOTE transition values are invalid')
    return 'event_fit'
