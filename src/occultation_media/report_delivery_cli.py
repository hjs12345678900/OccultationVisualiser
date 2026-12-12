"""Command-line entry point for read-only report inspection and new deliveries."""
import argparse
import json
from pathlib import Path

from .report_delivery import generate_report_delivery
from .report_input import inspect_report_input
from .report_package import prepare_verified_package


def main(argv=None):
    """Print a receipt and return a run Path (generate) or inspection dictionary.

    Draft and failed operations exit unsuccessfully and expose the error to the worker.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect")
    inspect.add_argument("config")
    generate = commands.add_parser("generate")
    generate.add_argument("config")
    generate.add_argument("--tool", required=True, help="Existing occultation_report.py path")
    generate.add_argument("--output-root", required=True)
    generate.add_argument("--analysis-ref", action="append", default=[])
    generate.add_argument("--python", dest="python_executable")
    package = commands.add_parser("package", help="Prepare separate local station emails; never send")
    package.add_argument("manifest")
    package.add_argument("--tool", required=True)
    package.add_argument("--output", required=True, help="New exclusive delivery directory")
    package.add_argument("--python", dest="python_executable")
    package.add_argument("--validator", help="Current independent occultation_report.py for a portable installation")
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            result = inspect_report_input(args.config)
        elif args.command == "package":
            result = prepare_verified_package(args.manifest, args.tool, args.output, args.python_executable,
                                              validator=args.validator)
        else:
            result = generate_report_delivery(args.config, args.tool, args.output_root,
                                              args.analysis_ref, python_executable=args.python_executable)
    except (OSError, ValueError) as error:
        result = {"status": "failed", "error": str(error), "content_reviewed": False, "submitted": False}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    if result["status"] not in ("eligible_for_generation", "format_verified", "prepared"):
        reason = result.get("error") or "Report input needs review"
        if result.get("receipt_path"):
            reason += "\n" + result["receipt_path"]
        raise SystemExit(reason)
    return Path(result["run_dir"]) if args.command == "generate" else result


if __name__ == "__main__":
    main()
