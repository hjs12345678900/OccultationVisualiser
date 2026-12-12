"""Stage station emails and verify their contents before exposing the delivery."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from .report_input import source_record


CURRENT_REPORT_VALIDATOR = (
    Path.home() / ".codex/skills/asteroid-occultation-reporting/scripts/occultation_report.py"
)


def _run(command):
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip() or
                         f"Report tool exited with code {result.returncode}")
    return result.stdout


def prepare_verified_package(manifest, tool, output, python_executable=None, *, validator=None):
    """Build and independently verify a new package for the selected manifest.

    A portable installation can explicitly select its current verifier. Merely
    choosing a different builder never replaces the configured verifier.
    """
    source = source_record(manifest)
    builder = Path(tool).expanduser().resolve(strict=True)
    verifier = Path(validator or CURRENT_REPORT_VALIDATOR).expanduser().resolve()
    if not verifier.is_file():
        raise ValueError("Current report verifier not found. Use --validator with the current occultation_report.py")
    if getattr(sys, "frozen", False) and not python_executable:
        raise ValueError("Use --python to select a Python interpreter for the external report tool")
    python = [str(Path(python_executable or sys.executable).expanduser().absolute()), "-B", "-X", "utf8"]
    destination = Path(output).expanduser().absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Use a new delivery directory: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".report-candidate-", dir=destination.parent) as temporary:
        candidate = Path(temporary) / "packet"
        _run([*python, str(builder), "prepare-packet", "--manifest", source["path"], "--output", str(candidate)])
        try:
            verified = json.loads(_run([*python, str(verifier), "verify-packet", str(candidate)]))
        except ValueError as error:
            raise ValueError(f"Current installed packet verifier rejected builder output: {error}") from error
        if (not isinstance(verified, dict) or verified.get("status") != "verified" or
                verified.get("photometry_gate_version") != 1 or verified.get("artifact_gate_version") != 1):
            raise ValueError("Current installed verifier did not confirm both delivery gates")

        ledger = json.loads((candidate / "packet.json").read_text(encoding="utf-8"))
        recorded = ledger.get("source") if isinstance(ledger, dict) else None
        if (not isinstance(recorded, dict) or recorded.get("path") != source["path"] or
                recorded.get("sha256") != source["sha256"] or source_record(source["path"]) != source):
            raise ValueError("Verified packet does not match the selected manifest")
        entries = ledger.get("entries")
        if (verified.get("submitted") is not False or ledger.get("status") != "prepared" or
                not isinstance(entries, list) or
                any(not isinstance(row, dict) or row.get("status") != "prepared" for row in entries)):
            raise ValueError("A new delivery must contain only prepared, unsent station emails")
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"Delivery destination appeared during verification: {destination}")
        candidate.rename(destination)
    return dict(verified, status="prepared", folder=str(destination))
