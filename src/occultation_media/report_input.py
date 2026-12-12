"""Read report evidence without deriving contacts, outcomes, or missing values.

This data-I/O adapter checks the portable RASNZ writer's JSON handoff. It does
not inspect a light curve, correct a timestamp, or establish scientific validity.
"""
from datetime import date
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re
import sys


COMMON_FIELDS = (
    "outcome", "date", "predicted_time", "asteroid_number", "asteroid_name",
    "star_catalog", "star_number", "start_obs", "end_obs",
)
CONTACT_FIELDS = ("corrected_disappearance", "corrected_reappearance")
UTC_PATTERN = re.compile(r"^(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?$")


def source_record(path):
    """Return an absolute path, byte count and streamed SHA-256 for one file."""
    path = Path(path).expanduser().resolve(strict=True)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest.hexdigest()}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"Non-finite JSON number: {value}")


def _finite_numbers(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Report input contains a non-finite number")
    if isinstance(value, dict):
        for item in value.values():
            _finite_numbers(item)
    if isinstance(value, list):
        for item in value:
            _finite_numbers(item)


def _miss_coverage_error(config):
    """Check supplied clock ordering, allowing a recording that crosses UTC midnight.

    This compares existing values only. It does not derive a prediction or
    establish a miss from photometry, and assumes a recording shorter than a day.
    """
    def clock(value):
        hour, minute, second = value.split(":")
        return int(hour), int(minute), Decimal(second)
    start, predicted, end = (clock(config[field]) for field in ("start_obs", "predicted_time", "end_obs"))
    covered = start <= predicted <= end if start < end else predicted >= start or predicted <= end
    if start == end or not covered:
        return "Negative report recording start/stop must bracket the supplied prediction"
    return None


def _validate_fields(config):
    """Check syntax only; keep the supplied precision and uncertainty meaning."""
    errors = []
    outcome = config.get("outcome")
    if outcome is not None and outcome not in ("POSITIVE", "NEGATIVE", "UNSURE"):
        errors.append("outcome must explicitly be POSITIVE, NEGATIVE or UNSURE")
    for field in ("asteroid_name", "star_catalog", "star_number"):
        value = config.get(field)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            errors.append(f"{field} must be a nonempty string supplied for this event")
    number = config.get("asteroid_number")
    if number is not None and (type(number) not in (int, str) or not re.fullmatch(r"[0-9]+", str(number)) or int(number) < 1):
        errors.append("asteroid_number must be a positive integer or its digit string")
    if config.get("date") is not None and config["date"] != "":
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(config["date"])):
                raise ValueError()
            date.fromisoformat(config["date"])
        except (TypeError, ValueError):
            errors.append("date must be a valid YYYY-MM-DD UTC date")
    time_fields = ("predicted_time", "start_obs", "end_obs")
    if outcome == "POSITIVE":
        time_fields += CONTACT_FIELDS
    for field in time_fields:
        value = config.get(field)
        if value is None or value == "":
            continue
        match = UTC_PATTERN.fullmatch(value) if isinstance(value, str) else None
        if not match or not (int(match[1]) < 24 and int(match[2]) < 60 and int(match[3]) < 60):
            errors.append(f"{field} must be HH:MM:SS[.fraction] UTC")
    for field in ("d_accuracy_s", "r_accuracy_s", "d_error_95", "r_error_95"):
        value = config.get(field)
        if value is not None and (type(value) not in (int, float) or not 0 <= value <= sys.float_info.max):
            errors.append(f"{field} must be a finite nonnegative number of seconds")
    if not errors and outcome == "NEGATIVE" and all(config.get(field) for field in time_fields):
        coverage_error = _miss_coverage_error(config)
        if coverage_error:
            errors.append(coverage_error)
    return errors


def inspect_report_input(config_path):
    """Return a JSON-serializable preflight for one existing evidence JSON file.

    ``status`` is ``draft`` when fields are missing or syntactically invalid,
    otherwise ``eligible_for_generation``. The latter means only that the
    handoff can be attempted, not that the content is reviewed or submittable.
    Positive inputs require explicit corrected UTC D/R strings; a negative
    outcome must be supplied, never inferred. No default values are inserted.
    The exact input bytes are hashed. Read/parse failures are returned in
    ``errors`` so a desktop can display an incomplete draft without crashing.
    """
    result = {"status": "draft", "missing": [], "errors": [], "warnings": [], "source": None,
              "outcome": None, "supplied_corrected_contacts": {},
              "content_reviewed": False, "submitted": False}
    try:
        path = Path(config_path).expanduser().resolve(strict=True)
        raw = path.read_bytes()
        result["source"] = {"path": str(path), "bytes": len(raw),
                            "sha256": hashlib.sha256(raw).hexdigest()}
        config = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object,
                            parse_constant=_reject_constant)
        if not isinstance(config, dict):
            raise ValueError("Report input must be one JSON object")
        _finite_numbers(config)
        result["outcome"] = config.get("outcome")
        required = COMMON_FIELDS + (CONTACT_FIELDS if config.get("outcome") == "POSITIVE" else ())
        result["missing"] = [field for field in required if config.get(field) is None or config.get(field) == ""]
        result["errors"] = _validate_fields(config)
        for field in ("observer", "observing_location", "latitude", "longitude", "clouds"):
            if config.get(field) is None or config.get(field) == "":
                result["warnings"].append(f"Confirm {field} before delivery; do not inherit an example value")
        comments = str(config.get("comments", "")).lower()
        if not config.get("ote_used") and not config.get("ota_software") and "ota:" not in comments:
            result["warnings"].append("Confirm OTA timing software, or record why no D/R fit was used")
        if config.get("outcome") == "UNSURE" and not config.get("comments"):
            result["warnings"].append("Unsure requires an event-specific explanation before delivery")
        result["supplied_corrected_contacts"] = {key: config[key] for key in CONTACT_FIELDS if key in config}
        if not result["missing"] and not result["errors"]:
            result["status"] = "eligible_for_generation"
    except (OSError, UnicodeError, ValueError, TypeError) as error:
        result["errors"].append(str(error))
    return result
