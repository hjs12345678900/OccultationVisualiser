"""Compose saved native/Tangra curves and verified images on absolute UTC."""
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import numpy as np
from .read_station_curves import read_station_curve
from .prepare_station_frames import StationFrames, nearest_sample
from .prepare_lc_frames import LCFrames
from .read_saved_transitions import saved_transitions
from .read_saved_snr import station_snr
from .record_media_run import write_json, input_manifest, finish_record, sha256, snapshot_code
from .plan_station_timeline import plan_timeline
from .render_station_panels import StationPanels
from .encode_station_media import encode_station_language, normalize_formats
from .render_station_previews import preview_indices, prepare_preview_frames, render_station_previews
from .report_station_alignment import alignment_evidence, alignment_text, NO_MATCH


def load_config(path, *, quality_only=False):
    """Resolve user-supplied JSON file paths relative to its location.

    One to eight stations, explicit absolute UTC window and timestamp rules.
    Relative files make shareable examples possible without embedding local data.
    """
    path = Path(path).expanduser().resolve()
    cfg = json.loads(path.read_text(encoding='utf-8-sig'))
    if cfg.get('gui_version') == 1:
        from .migrate_desktop_project import read_manual_form
        from .gui_config import build_config
        event, stations = read_manual_form(cfg, path.parent)
        cfg = build_config(event, stations, quality_only=quality_only)
        cfg['formats'] = event['formats'].split(',')
    if cfg.get('alignment') != 'absolute_utc' or not 1 <= len(cfg.get('stations',[])) <= 8:
        raise ValueError('Require one to eight stations and alignment=absolute_utc')
    for values in [cfg, *cfg['stations']]:
        for key in ('curve','source','output_root','pyote_result','tracking_csv','timing_source_file','coordinate_source_file','source_manifest','snr_source_file','adv_python','camera_settings_file','calibrated_time_audit'):
            if values.get(key):
                file = Path(values[key]).expanduser()
                values[key] = str((path.parent/file).resolve() if not file.is_absolute() else file.resolve())
    for station in cfg['stations']:
        from .resolve_station_colors import normalize_color
        color=normalize_color(station.get('color'))
        if color:station['color']=color
        else:station.pop('color',None)
        observer=station.get('observer','')
        if not isinstance(observer,str):raise ValueError('Station observer must be text / 观测者须为文字')
        if observer.strip():station['observer']=observer.strip()
        else:station.pop('observer',None)
    settings=cfg.get('shadow_simulation',{})
    if isinstance(settings,dict) and settings.get('prediction_file'):
        file=Path(settings['prediction_file']).expanduser()
        settings['prediction_file']=str((path.parent/file).resolve() if not file.is_absolute() else file.resolve())
    if cfg['language'] not in ('en','zh','both'): raise ValueError('Unsupported output language')
    return cfg


def make_station_media(config_path, output_dir=None, verify_only=False, *, preview_only=False, formats=None):
    """Return a new immutable audit, PNG-preview or encoded-media run.

    Missing real images remain blank. Native net ADU and saved PyOTE D/R remain
    unchanged. Explicit source offset validates already-corrected curve UTC.
    Hash original inputs and record all actual source/curve UTC residuals.
    ``preview_only`` retains those checks but decodes only required preview
    pixels and never invokes an encoder. ``formats`` overrides the config's
    list of mp4/gif outputs without rewriting the input JSON; omitted formats
    preserve the historical dual-format export. Audit and preview are exclusive.
    """
    if verify_only and preview_only:
        raise ValueError('Choose verification or preview, not both')
    cfg = load_config(config_path)
    from .validate_import_identity import validate_import_identity
    imported_inputs = validate_import_identity(cfg)
    imported_hashes = {Path(record['path']).resolve(): record['sha256'] for record in imported_inputs}
    formats = normalize_formats(cfg.get('formats') if formats is None else formats)
    cfg['formats'] = list(formats)
    step = float(cfg['step_s'])
    identifier = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    out = Path(output_dir).expanduser().resolve() if output_dir else Path(cfg['output_root'])/identifier
    from .protect_observation_inputs import protect_destination
    protect_destination(cfg, out)
    out.mkdir(parents=True, exist_ok=False)
    snapshot_code(out)
    print(f'UTC-verified media: {out}', flush=True)
    stations, inputs, paths = [], list(imported_inputs), [config_path]
    status, error = 'failed', None
    try:
        write_json(out/'resolved_config.json', cfg)
        write_json(out/'status.json', dict(status='running'))
        coverage = []
        for c in cfg['stations']:
            rows, native, info, curve_paths = read_station_curve(c, cfg['date_utc'])
            if c.get('source_sha256'):
                digest = imported_hashes.get(Path(c['source']).resolve()) or sha256(c['source'])
                if digest != c['source_sha256']:
                    raise ValueError('Source hash differs from saved photometry recording')
            frames = (LCFrames if Path(c['source']).suffix.lower()=='.lc' else StationFrames)(c, rows, native)
            station = dict(config=c, rows=rows, frames=frames, D=None, R=None, curve_info=info)
            stations.append(station)
            station['D'], station['R'], station['timing'] = saved_transitions(c, rows)
            station['snr'] = station_snr(c, rows, station['D'], station['R'])
            paths += curve_paths+frames.paths
            paths += [c[k] for k in ('pyote_result','tracking_csv','timing_source_file','coordinate_source_file','source_manifest','snr_source_file') if c.get(k)]
            if c.get('exposure_evidence',{}).get('path'):paths.append(c['exposure_evidence']['path'])
            residuals = [record['residual_s'] for record in frames.records.values() if record['residual_s'] is not None]
            coverage.append(dict(name=c['name'], samples=len(rows), matched_images=len(frames.mapping),
                curve_start_utc=str(rows[0].utc), curve_end_utc=str(rows[-1].utc),
                image_start_utc=frames.records[min(frames.mapping)]['source_midpoint_utc'] if frames.mapping else None,
                image_end_utc=frames.records[max(frames.mapping)]['source_midpoint_utc'] if frames.mapping else None,
                residual_min_s=min(residuals) if residuals else None,
                residual_max_s=max(residuals) if residuals else None))
            print(f'{c["name"]}: {len(rows)} samples; {len(frames.mapping)} mapped real images', flush=True)
            print(alignment_text(alignment_evidence(station)), flush=True)
        evidence = [alignment_evidence(s) for s in stations]
        write_json(out/'alignment_report.json', dict(date_utc=cfg['date_utc'], stations=evidence))
        if not any(s['frames'].mapping for s in stations):
            inputs = input_manifest(paths, verified=imported_inputs)
            raise ValueError(NO_MATCH+'\n'+'\n'.join(alignment_text(e) for e in evidence))
        for station,cov in zip(stations,coverage): station['coverage']=cov
        from .resolve_station_order import resolve_station_order
        stations,ordering_paths = resolve_station_order(cfg, stations, out)
        paths += ordering_paths
        coverage = [s['coverage'] for s in stations]
        cfg['stations'] = [s['config'] for s in stations]
        from .run_quality_diagnostics import save_quality_report
        paths += save_quality_report(out,stations,float(cfg.get('diagnostic_margin_s',1)))
        timeline, holds, intervals, plan = plan_timeline(cfg, stations)
        start, stop = intervals[0][0], intervals[-1][1]
        write_json(out/'resolved_config.json', cfg)
        from .plan_shadow_simulation import prepare_simulation
        simulation, prediction_paths=prepare_simulation(cfg,stations,timeline,out)
        paths += prediction_paths
        inputs = input_manifest(paths, verified=imported_inputs)
        selections = [[nearest_sample(s['rows'], t) for s in stations] for t in timeline]
        displayed = [sum(i[k] is not None and i[k] in s['frames'].mapping for i in selections) for k,s in enumerate(stations)]
        if not verify_only and not any(displayed):
            raise ValueError('No images selected: check event UTC date, display range, curve and AVI frame-0 mapping / 未选中影像，请检查事件 UTC 日期、显示范围、曲线和 AVI 第 0 帧对应')
        partial = [c for c in coverage if c['matched_images']<c['samples']]
        warnings = [f'{c["name"]}: {c["matched_images"]}/{c["samples"]} source images; missing times stay blank' for c in partial]
        warnings += [f'{s["config"]["name"]}: AVI frame identity declared by user; UTC comes from curve, no independent source UTC verification'
                     for s in stations if Path(s['config']['source']).suffix.lower()=='.avi']
        context = dict(event=cfg['event'].replace('_',' '), target=cfg['target'], date_utc=cfg['date_utc'], step_s=step,
            intervals=intervals, timeline_plan=plan, shadow_simulation=simulation,
            coverage_note=dict(en=' · '.join(warnings) if warnings else 'All source timestamps verified',
                              zh=' · '.join(f'{c["name"]}：{c["matched_images"]}/{c["samples"]} 帧；缺失时无画面' for c in partial) if partial else '所有原始帧时间戳均已核对'))
        outputs = {}
        if not verify_only:
            contacts = [start, start+(stop-start)//2, stop]
            first_event = next((s for s in stations if s['D'] is not None), None)
            if first_event:
                contacts[1] = first_event['D']+(first_event['R']-first_event['D'])//2
            for s in stations:
                if s['D'] is not None:
                    contacts += [s['D']-np.timedelta64(2,'s'), s['D']+(s['R']-s['D'])//2, s['R']+np.timedelta64(2,'s')]
            if preview_only:
                prepare_preview_frames(stations, selections, preview_indices(timeline, contacts))
            else:
                for k, s in enumerate(stations): s['frames'].prepare([indices[k] for indices in selections])
            # Preserve the event title on screen while producing a single
            # portable filename component for titles such as "Pallas / UoM".
            event_stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', cfg['event']).strip(' .') or 'event'
            for lang in ('en','zh') if cfg['language']=='both' else (cfg['language'],):
                panels = StationPanels(stations, start, stop, lang, context)
                output = out/f'{event_stem}_stations_{lang}.mp4'
                if preview_only:
                    outputs[lang] = render_station_previews(panels,timeline,selections,output,contacts,preview_only=True)
                else:
                    outputs[lang] = encode_station_language(panels,timeline,selections,output,contacts,holds,formats=formats)
        from .resolve_station_colors import station_colors, color_hex
        colors=station_colors([s['config'] for s in stations])
        metadata = []
        for s, cov, color in zip(stations, coverage, colors):
            f = s['frames']
            metadata.append(dict(**cov, display_color=color_hex(color),
                color_mode='custom' if s['config'].get('color') else 'automatic', curve_info=s['curve_info'], timing=s['timing'],
                source_info=getattr(getattr(f,'reader',None),'metadata',{'format':'Tangra LC cutout'}),
                baseline_snr=s['snr'], separately_reported_snr=s['config'].get('reported_snr'),
                coordinates={k:s['config'][k] for k in ('latitude_deg','longitude_deg','altitude_m','coordinate_source','coordinate_source_file') if k in s['config']},
                **({'observer':s['config']['observer']} if s['config'].get('observer') else {}),
                path_offset=s.get('path_offset'),
                D_utc=str(s['D']) if s['D'] is not None else None, R_utc=str(s['R']) if s['R'] is not None else None,
                stretch=f.limits, stretch_info=f.stretch_info,
                displayed_images=displayed[len(metadata)], frame_alignment=[f.records[i] for i in sorted(f.records)]))
        write_json(out/'media_metadata.json', dict(alignment='absolute_utc', no_event_time_shift=True,
            timeline_plan=plan, station_order=cfg.get('station_order','input'),
            shadow_simulation=simulation.evidence if simulation else {'enabled':False},
            preview_only=preview_only, requested_formats=list(formats),
            verified_only=verify_only, utc_timeline=[str(t) for t in timeline], step_s=step, warnings=warnings,
            stations=metadata, outputs=outputs, display_selection=[dict(utc=str(t), frames=[s['rows'][i].frame if i is not None and i in s['frames'].mapping else None for s,i in zip(stations,indices)]) for t,indices in zip(timeline,selections)]))
        status = 'complete_with_warnings' if warnings else 'complete'
    except BaseException as exc:
        error = f'{type(exc).__name__}: {exc}'
        raise
    finally:
        for s in stations: s['frames'].close()
        finish_record(out, inputs, status, error)
    return out
