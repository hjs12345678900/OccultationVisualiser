"""Dispatch GUI, CLI and isolated jobs without depending on console streams."""
from pathlib import Path
import argparse
import contextlib
import io
import json
import sys
import traceback


def generate_job(args):
    """Dispatch a saved configuration or the established Tangra CLI."""
    if args and args[0] == '--report-delivery':
        from .report_delivery_cli import main as report
        result = report(args[1:])
        if isinstance(result, dict) and result.get("status") == "prepared":
            return Path(result["folder"])
        return result
    if args and args[0] == '--import-analysis':
        from .project_cli import main as import_project
        return import_project(args[1:])
    if args and args[0] == '--media-config':
        from .station_cli import main as generate
        return generate(args[1:])
    from .make_tangra_occultation_media import main as generate
    return generate(args)


def main():
    args=sys.argv[1:]
    if args and args[0]=='--adv-worker':
        request,result=map(Path,args[1:3])
        try:
            from .decode_adv_worker import main as decode
            old_stdin=sys.stdin
            try:
                sys.stdin=io.StringIO(request.read_text(encoding='utf-8-sig'))
                with result.open('w', encoding='utf-8') as output,contextlib.redirect_stdout(output):decode()
            finally:sys.stdin=old_stdin
        except Exception:
            result.write_text(traceback.format_exc(), encoding='utf-8');raise SystemExit(1)
    elif args and args[0]=='--run-job':
        job=Path(args[1]);config=json.loads(job.read_text(encoding='utf-8'))
        result=job.with_name('result.json')
        with job.with_name('run.log').open('w',encoding='utf-8',buffering=1) as log:
            with contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
                try:
                    print('Reading observation and generating synchronized media…',flush=True)
                    output=generate_job(config['argv'])
                    result.write_text(json.dumps({'ok':True,'output':str(output) if output else None}),encoding='utf-8')
                except BaseException as error:
                    traceback.print_exc()
                    result.write_text(json.dumps({'ok':False,'error':str(error)}),encoding='utf-8')
                    raise SystemExit(1)
    elif args and args[0]=='--self-test':
        from .self_test import run
        report=run()
        if len(args)>1:Path(args[1]).write_text(json.dumps(report,indent=2), encoding='utf-8')
        elif sys.stdout:print(json.dumps(report,indent=2))
    elif args and args[0]=='--cli':
        generate_job(args[1:])
    elif args and args[0]=='--media-config':
        generate_job(args)
    elif args and args[0] in ('--import-analysis','--report-delivery'):
        generate_job(args)
    elif args and args[0]=='--open-project':
        if len(args)!=2:raise SystemExit('Usage: --open-project project.json')
        from .desktop_app import run
        run(project=args[1])
    elif not args or args == ['--gui-smoke']:
        from .desktop_app import run
        run(smoke=bool(args))
    else:
        parser = argparse.ArgumentParser(prog='occultationvisualiser',
            description='Open the desktop visualiser, or select a workflow below.')
        parser.add_argument('--open-project', metavar='JSON', help='Open a saved project in the desktop')
        parser.add_argument('--import-analysis', metavar='RUN', help='Import a completed analysis into a project')
        parser.add_argument('--media-config', metavar='JSON', help='Verify, preview or export station media')
        parser.add_argument('--report-delivery', metavar='COMMAND', help='Inspect evidence, generate a report or prepare a package')
        parser.add_argument('--cli', action='store_true', help='Run the Tangra command line')
        parser.add_argument('--self-test', action='store_true', help='Run the built-in package checks')
        from .record_media_run import version
        parser.add_argument('--version', action='version', version='%(prog)s '+version())
        parser.epilog = 'For workflow options, use e.g. occultationvisualiser --media-config --help.'
        parser.parse_args(args)


if __name__ == '__main__':
    main()
