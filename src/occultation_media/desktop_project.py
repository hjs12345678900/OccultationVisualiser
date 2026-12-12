"""Adapt canonical media configurations to presentation-only desktop controls.

Imported scientific fields are retained verbatim after path resolution. This
module never parses counts, fits contacts, or changes exposure/time conventions.
Legacy GUI drafts remain readable; runnable projects use the CLI configuration.
"""
from copy import deepcopy
from pathlib import Path
import json
import math

from .gui_observer import DEFAULTS as STATION_DEFAULTS
from .encode_station_media import normalize_formats
from .protect_observation_inputs import protect_destination
from .gui_timeline import DEFAULTS as TIMELINE_DEFAULTS
from .make_station_media import load_config
from .migrate_desktop_project import read_manual_form


def form_values(cfg):
    """Return display strings without deriving any observation metadata."""
    fields = dict(TIMELINE_DEFAULTS, event='', target='', date_utc='', step_s='0.2',
                  language='en', output_root='', formats='mp4,gif',
                  shadow_enabled='0', shadow_prediction_file='', shadow_xml='',
                  shadow_view_mode='full_path')
    fields['window_mode'] = cfg.get('window_mode', 'manual')
    for key in fields:
        if key in cfg and key not in ('skip_gaps', 'formats'):
            fields[key] = str(cfg[key])
    fields['skip_gaps'] = cfg.get('gap_mode', 'skip' if cfg.get('skip_gaps') else 'keep')
    fields['formats'] = ','.join(normalize_formats(cfg.get('formats')))
    shadow = cfg.get('shadow_simulation', {})
    from .read_occult_prediction import enabled
    fields.update(shadow_enabled='1' if enabled(shadow.get('enabled', False)) else '0',
                  shadow_prediction_file=shadow.get('prediction_file', ''),
                  shadow_xml=shadow.get('xml', ''),
                  shadow_view_mode=shadow.get('view_mode', 'full_path'))
    return fields


def station_summaries(cfg):
    """Return table rows; these are not reinterpreted as scientific settings."""
    rows = []
    for station in cfg['stations']:
        row = dict(STATION_DEFAULTS)
        for key in row:
            if key in station:
                row[key] = str(station[key])
        row['mode'] = ('Tangra' if station.get('curve_format', '').startswith('tangra')
                       else 'PyMovie / PyOTE')
        rows.append(row)
    return rows


def read_project(path):
    """Read canonical CLI JSON or a legacy draft, leaving every source untouched.

    Return (canonical or None, form strings, station rows, UI language). Paths
    in canonical files resolve against their own directory via the existing
    loader. Legacy relative input paths also resolve against the project file.
    """
    path = Path(path).expanduser().resolve()
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('gui_version') == 1:
        event, observers = read_manual_form(data, path.parent)
        return None, event, observers, data.get('ui_language', 'English')
    if data.get('project_schema_version', 1) != 1:
        raise ValueError('Unsupported project schema version / 不支持的项目版本')
    cfg = load_config(path)
    return cfg, form_values(cfg), station_summaries(cfg), data.get('desktop_ui', {}).get('language', 'English')


def presentation_config(original, fields):
    """Overlay changed presentation fields, preserving all scientific values.

    Numeric display durations use seconds. Imported date and target identity
    cannot be altered through this presentation form; reimport the corrected
    source configuration instead. Unknown configuration keys survive unchanged.
    """
    cfg = deepcopy(original)
    before = form_values(original)
    changed = {key for key in before if str(fields.get(key, before[key])) != str(before[key])}
    if changed & {'date_utc', 'target'}:
        raise ValueError('Imported target/date are read-only; reopen the correct result / 导入的目标与日期只读，请重新导入正确结果')
    numeric = {'step_s', 'event_padding_s', 'gap_speed', 'video_duration_s'}
    simple = {'event', 'language', 'output_root', 'window_mode', 'start_utc',
              'end_utc', 'playback_mode', 'station_order'}
    for key in changed & (simple | numeric):
        value = fields[key]
        if key in numeric:
            value = float(value)
            if not math.isfinite(value):
                raise ValueError(f'{key}: requires a finite number')
        cfg[key] = value
    if changed & {'start_utc', 'end_utc'} and cfg.get('window_mode', 'manual') == 'manual':
        from .gui_config import full_utc
        for key in ('start_utc', 'end_utc'):
            if key in changed:
                cfg[key] = full_utc(cfg['date_utc'], fields[key])
    if 'output_root' in changed:
        folder = fields['output_root'].strip()
        cfg['output_root'] = str(Path(folder).expanduser().resolve()) if folder else ''
    if 'skip_gaps' in changed:
        cfg['gap_mode'] = fields['skip_gaps']
        cfg['skip_gaps'] = fields['skip_gaps'] == 'skip'
    if 'formats' in changed:
        cfg['formats'] = fields['formats'].split(',')
    shadow_keys = {'shadow_enabled', 'shadow_prediction_file', 'shadow_xml', 'shadow_view_mode'}
    if changed & shadow_keys:
        shadow = cfg.setdefault('shadow_simulation', {})
        shadow.update(enabled=fields['shadow_enabled'] == '1', view_mode=fields['shadow_view_mode'])
        for form, key in [('shadow_prediction_file', 'prediction_file'), ('shadow_xml', 'xml')]:
            if fields[form].strip():
                shadow[key] = fields[form].strip()
            else:
                shadow.pop(key, None)
    validate_presentation(cfg)
    return cfg


def validate_presentation(cfg):
    """Reject malformed export choices before creating a job directory."""
    if not isinstance(cfg.get('event'), str) or not cfg['event'].strip():
        raise ValueError('Enter an event title / 请填写事件名称')
    if not cfg.get('output_root'):
        raise ValueError('Choose an output folder / 请选择输出目录')
    if cfg.get('language') not in ('en', 'zh', 'both'):
        raise ValueError('Choose an export language')
    normalize_formats(cfg.get('formats'))
    if not 1 <= len(cfg.get('stations', [])) <= 8:
        raise ValueError('Add 1–8 observing stations / 请添加 1–8 个观测站')
    step = float(cfg['step_s'])
    if not math.isfinite(step) or step < .01:
        raise ValueError('Display step must be at least 0.01 s / 显示步长至少为 0.01 秒')


def write_project(path, cfg, language):
    """Save a runnable canonical configuration plus optional UI-only metadata."""
    data = deepcopy(cfg)
    data['project_schema_version'] = 1
    data.setdefault('desktop_ui', {})['language'] = language
    protect_destination(cfg, path)
    save_json(path, data)


def write_manual_project(path, fields, observers, language):
    """Save editable form values even while files or event details are missing."""
    data = dict(gui_version=1, event=fields, observers=observers, ui_language=language)
    event, stations = read_manual_form(data, Path.cwd())
    protect_destination({'stations': stations, 'shadow_simulation': {
        'prediction_file': event.get('shadow_prediction_file')}}, path)
    save_json(path, dict(data, event=event, observers=stations))


def save_json(path, data):
    """Replace the project only once its complete JSON is on disk."""
    from tempfile import NamedTemporaryFile
    destination = Path(path).expanduser().resolve()
    payload = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    stream = NamedTemporaryFile(mode='w', encoding='utf-8', dir=destination.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(payload)
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)
