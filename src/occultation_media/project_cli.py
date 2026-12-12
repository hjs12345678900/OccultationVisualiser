"""Import an exact analysis run into a new media project without analysis writes."""
import argparse
from pathlib import Path

from .import_analysis_run import import_analysis_run
from .protect_observation_inputs import protect_destination


def main(argv=None):
    """Write one exclusive project; rendering and reporting remain separate jobs."""
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--output-config', type=Path, required=True)
    parser.add_argument('--mode', choices=('raw', 'C3', 'C4'), default='raw')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--output-root', type=Path)
    args = parser.parse_args(argv)
    cfg = import_analysis_run(args.run, args.mode, args.source, args.output_root)
    protect_destination(cfg, args.output_config)
    cfg['project_schema_version'] = 1
    with args.output_config.open('x', encoding='utf-8') as stream:
        json.dump(cfg, stream, ensure_ascii=False, indent=2)
    print(args.output_config.resolve())
    return args.output_config.resolve()
