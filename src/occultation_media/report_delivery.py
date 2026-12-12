"""Run the existing report writer in a new delivery directory and retain QA.

This pipeline adapter performs no photometry, fitting, timing correction, or
report submission. Original evidence and the external report tool stay read-only.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from .report_input import inspect_report_input, source_record


def _write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def _analysis_records(references):
    if references is None:
        return []
    items = references.items() if isinstance(references, dict) else enumerate(references)
    return [{"role": str(role), **source_record(path)} for role, path in items]


def _tool_records(tool):
    paths = [tool]
    for name in ("generate_ttoa_excel_report.py", "ttoa_original_layout.py", "ttoa_equipment_defaults.py", "report_metadata.py"):
        candidate = tool.parent / name
        if candidate.is_file() and candidate != tool:
            paths.append(candidate)
    assets = tool.parent.parent / "assets"
    for name in ("original_template_manifest.json", "samhe-original-ttoa-v4.1.2g.xlsx", "samhe_equipment_defaults.json", "samhe_zwo585mc_defaults.json"):
        if (assets / name).is_file():
            paths.append(assets / name)
    return [source_record(path) for path in paths]


def _safe_output(output_root, inputs, tool):
    output = Path(output_root).expanduser().resolve()
    directories = {Path(record["path"]).parent for record in inputs}
    if tool.parent.name == "scripts":
        directories.add(tool.parent.parent)
    for protected in directories:
        if output == protected or protected in output.parents:
            raise ValueError(f"Report output must be outside input/tool directory: {protected}")
    return output


def validate_report_delivery_paths(config_path, tool_path, output_root, analysis_refs=None, *, python_executable=None):
    """Return resolved paths and source hashes without creating any files.

    GUI launchers must call this before writing job metadata, using their job
    root as ``output_root``. The same protection is reapplied to report runs.
    Interpreter paths are made absolute without resolving a venv's symlink.
    """
    config = Path(config_path).expanduser().resolve(strict=True)
    tool = Path(tool_path).expanduser().resolve(strict=True)
    if not tool.is_file() or tool.suffix != ".py":
        raise ValueError("tool_path must explicitly identify the portable Python report CLI")
    if getattr(sys, "frozen", False) and python_executable is None:
        raise ValueError("Packaged apps require an explicit Python interpreter for the external report CLI")
    executable = Path(python_executable or sys.executable).expanduser().absolute()
    if not executable.is_file():
        raise ValueError("Choose an existing Python interpreter executable")
    analysis = _analysis_records(analysis_refs)
    sources = [source_record(config), *analysis, *_tool_records(tool)]
    root = _safe_output(output_root, sources, tool)
    return dict(config=str(config), tool=str(tool), python=str(executable),
                output_root=str(root), analysis_refs=analysis, source_files=sources)


def _run_step(command, run, name):
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    with (run / f"{name}.stdout.log").open("x", encoding="utf-8") as stdout, \
            (run / f"{name}.stderr.log").open("x", encoding="utf-8") as stderr:
        result = subprocess.run(command, cwd=run, env=environment, stdout=stdout,
                                stderr=stderr, timeout=120, check=False)
    if result.returncode:
        log = run / f"{name}.stderr.log"
        detail = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        message = detail[-1] if detail else f"see {log}"
        raise RuntimeError(f"Report {name} failed (exit {result.returncode}): {message}")
    data = json.loads((run / f"{name}.stdout.log").read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("format_identical") is not True:
        raise ValueError(f"Report {name} did not confirm preservation of the original format")
    return data


def generate_report_delivery(config_path, tool_path, output_root, analysis_refs=None, *, python_executable=None):
    """Generate and independently verify an original-format report delivery.

    Parameters are existing report JSON, explicit portable CLI script path, and
    a separate output root. ``analysis_refs`` is a sequence of evidence file
    paths or a mapping of role to path; those files are hashed, never parsed for
    inferred values. ``python_executable`` optionally selects Python for a
    packaged GUI; source installs use their running interpreter.

    Returns a receipt dict with ``draft``, ``failed``, or ``format_verified``
    status. Missing input returns a draft without starting the tool. Unsafe
    output paths and invalid tool/evidence paths raise ValueError/OSError before
    creating a run. Each attempt uses a unique, exclusive directory containing
    exact source JSON, XLSX, writer inputs/QA, logs, and receipt. Format success
    never sets ``content_reviewed`` or ``submitted``. No timestamps are derived.
    """
    inspection = inspect_report_input(config_path)
    receipt = {"schema_version": 1, "status": "draft", "inspection": inspection,
               "content_reviewed": False, "submitted": False,
               "timing_correction_applied_by_delivery": False, "run_dir": None}
    if inspection["status"] != "eligible_for_generation":
        return receipt
    paths = validate_report_delivery_paths(config_path, tool_path, output_root, analysis_refs,
                                           python_executable=python_executable)
    sources = paths["source_files"]
    sources[0] = inspection["source"]
    root = Path(paths["output_root"])
    root.mkdir(parents=True, exist_ok=True)
    run = root / (datetime.now(timezone.utc).strftime("report_%Y%m%dT%H%M%S.%fZ_") + uuid4().hex[:8])
    run.mkdir(exist_ok=False)
    receipt.update(run_dir=str(run), source_files=sources, analysis_refs=paths["analysis_refs"],
                   created_utc=datetime.now(timezone.utc).isoformat(), commands=[])
    output = run / "report.xlsx"
    try:
        snapshot = run / "source_input.json"
        with snapshot.open("xb") as stream:
            stream.write(Path(inspection["source"]["path"]).read_bytes())
        if source_record(snapshot)["sha256"] != inspection["source"]["sha256"]:
            raise ValueError("Report input changed after preflight; inspect the current input again")
        generate = [paths["python"], "-B", "-X", "utf8", paths["tool"], "generate", "--config", str(snapshot), "--output", str(output)]
        verify = [paths["python"], "-B", "-X", "utf8", paths["tool"], "verify", str(output)]
        receipt["commands"].append(generate)
        receipt["generation"] = _run_step(generate, run, "generate")
        required = [output, output.with_suffix(".inputs.json"), run / "report.format-qa.json"]
        if not all(path.is_file() for path in required):
            raise ValueError("Report writer did not produce the workbook and required evidence sidecars")
        receipt["commands"].append(verify)
        receipt["verification"] = _run_step(verify, run, "verify")
        _write_json(run / "independent-format-qa.json", receipt["verification"])
        receipt["status"] = "format_verified"
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        receipt.update(status="failed", error=str(error))
    integrity = []
    for record in sources:
        try:
            unchanged = source_record(record["path"])["sha256"] == record["sha256"]
        except OSError:
            unchanged = False
        integrity.append({"path": record["path"], "unchanged": unchanged})
    receipt["source_integrity"] = integrity
    if not all(item["unchanged"] for item in integrity):
        receipt.update(status="failed", error="An input or tool source changed during report generation")
    receipt["artifacts"] = [source_record(path) for path in sorted(run.iterdir()) if path.is_file()]
    receipt["completed_utc"] = datetime.now(timezone.utc).isoformat()
    receipt["receipt_path"] = str(run / "receipt.json")
    _write_json(run / "receipt.json", receipt)
    return receipt
