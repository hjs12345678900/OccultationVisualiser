"""CLI for reusable native and multi-station absolute UTC configuration files."""
import argparse
from pathlib import Path
from .make_station_media import make_station_media


def main(argv=None):
    """Generate verified media, or audit all source timestamps without encoding."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('--output-dir', type=Path)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--verify-only', action='store_true')
    modes.add_argument('--quality-only', action='store_true',help='Saved-curve noise diagnostics without image decoding')
    modes.add_argument('--preview-only', action='store_true',help='Verify timestamps and render PNG previews without video encoding')
    parser.add_argument('--formats', nargs='+', choices=('mp4','gif'), help='Override configured export formats; default is MP4 and GIF')
    args = parser.parse_args(argv)
    if args.quality_only:
        from .run_quality_diagnostics import run_quality_diagnostics
        return run_quality_diagnostics(args.config,args.output_dir)
    return make_station_media(args.config, args.output_dir, args.verify_only,
                              preview_only=args.preview_only, formats=args.formats)


def console_main():
    """Console entry points use exit status 0 when the output path is returned."""
    main()
