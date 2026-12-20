#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reproducible scientific figures with source-level evidence and a real audit.

Only the Python standard library, NumPy, Matplotlib and Pillow are used.  The
module deliberately has no network, dataframe, or optional statistics dependency.
"""

from __future__ import annotations

import argparse
import copy
import csv
import datetime as _datetime
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import platform
import re
import shutil
import sqlite3
import sys
import tempfile
import warnings
from dataclasses import dataclass
from typing import Any, Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
from matplotlib import markers as mmarkers
from matplotlib import text as mtext
from matplotlib import transforms as mtransforms
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image


SPEC_VERSION = "scientific-figure-spec/v1"
ACCEPTANCE_VERSION = "scientific-viz-acceptance/v1"
REPORT_VERSION = "scientific-viz-validation/v1"
RENDERER_COPY_PATH = "code/scientific_viz.py"
REPRODUCE_COPY_PATH = "code/reproduce.py"
SPEC_COPY_PATH = "code/figure_spec.json"
REPRODUCTION_PATH = "evidence/reproduction.json"
AUDIT_REPORT_PATH = "validation.json"
PALETTE = (
    "#0072B2",  # blue
    "#D55E00",  # vermillion
    "#009E73",  # bluish green
    "#CC79A7",  # reddish purple
    "#E69F00",  # orange
    "#56B4E9",  # sky blue
    "#F0E442",  # yellow
    "#000000",  # black
)
MARKERS = ("o", "s", "^", "D", "v", "P", "X", "<")
SCATTER_ALPHA = 0.60
HEATMAP_CMAP_NAME = "cividis"
LINESTYLES = ("-", "--", "-.", ":", (0, (5, 2)), (0, (3, 1, 1, 1)), (0, (1, 1)), (0, (7, 2, 1, 2)))
FORMATS = {"png", "svg", "pdf"}
KINDS = {"scatter", "line", "bar", "histogram", "boxplot", "heatmap"}
FILTER_OPS = {"eq", "ne", "in", "lt", "lte", "gt", "gte"}
ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
DRIVE_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/]")
POSIX_ROOT_RE = re.compile(
    r"(?<![:A-Za-z0-9_])/(?:app|home|Users|input|tmp|var|etc|mnt|opt|root|private|Volumes|data|work|workspace|output|usr|bin|sbin|lib|lib64|run|srv|boot|proc|sys|dev)(?:/|\b)"
)

# These are the renderer's fixed public identities, not host-dependent paths.
# A required/acceptance path must use this exact spelling on every platform.
BUILTIN_OUTPUT_PATHS = (
    "result.json",
    AUDIT_REPORT_PATH,
    RENDERER_COPY_PATH,
    REPRODUCE_COPY_PATH,
    SPEC_COPY_PATH,
    REPRODUCTION_PATH,
    "tables/plot-data.json",
    "tables/statistics.json",
    "evidence/provenance.json",
    "evidence/environment.json",
    "evidence/visual-ledger.json",
    "evidence/run.log",
    "evidence/accessibility.json",
    "evidence/output-contract.json",
    "evidence/manifest.json",
)
_BUILTIN_OUTPUT_BY_CASEFOLD = {path.casefold(): path for path in BUILTIN_OUTPUT_PATHS}
_WINDOWS_DEVICE_NAMES = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"com{index}" for index in range(1, 10)}
    | {f"lpt{index}" for index in range(1, 10)}
    | {f"com{suffix}" for suffix in ("¹", "²", "³")}
    | {f"lpt{suffix}" for suffix in ("¹", "²", "³")}
)

# Redact an entire path token, including the private tail.  Quoted paths end at
# their matching quote.  Bare paths continue to a safe right boundary because
# spaces and apostrophes are legal filename characters; this may also remove
# trailing prose, but never leaves a secret tail.  A POSIX slash must be followed
# immediately by a nonspace character, so scientific "mg / kg" stays intact;
# kg/m^3, and/or and 1/2 are excluded by the left-boundary check.
POSIX_ABSOLUTE_RE = re.compile(r"(?<![:A-Za-z0-9_\\/.#])/(?=\S)")
# A file URI is absolute when its scheme is followed by slash/backslash forms
# (file:/..., file://..., file:///...) or by a Windows drive.  In particular,
# do not require two slashes: RFC 8089 permits the single-slash form.  Matching
# the scheme also avoids treating scientific slash text as a file URI.
_FILE_URI_PREFIX = r"file:(?:[\\/]+|[A-Za-z]:[\\/])"
FILE_URI_RE = re.compile(_FILE_URI_PREFIX, re.IGNORECASE)
_MESSAGE_PATH_PREFIX = (
    r"(?:" + _FILE_URI_PREFIX + r"|[A-Za-z]:[\\/]|\\\\\?\\(?:UNC\\)?|\\\\\.\\|\\\\|//|/(?=\S))"
)
_SAFE_MESSAGE_PATH_RE = re.compile(
    r"(?<![:A-Za-z0-9_\\/.\-])(?:"
    r"(?P<single>'(?:" + _MESSAGE_PATH_PREFIX + r")[^']*')"
    r"|(?P<double>\"(?:" + _MESSAGE_PATH_PREFIX + r")[^\"]*\")"
    r"|(?P<bare>(?:" + _MESSAGE_PATH_PREFIX + r")[^\r\n\]\[<>|]*)"
    r")",
    re.IGNORECASE,
)


class VizError(Exception):
    """A blocking, user-facing error with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Row:
    row_id: str
    file_line: int | None
    values: dict[str, Any]


@dataclass
class Table:
    source_id: str
    adapter: dict[str, Any]
    relative_path: str
    sha256: str
    columns: list[str]
    rows: list[Row]
    profile: dict[str, Any]


@dataclass(frozen=True)
class OutputContract:
    raw: dict[str, Any] | None
    schema: dict[str, Any] | None
    required_files: list[str]
    source_path: str | None
    source_sha256: str
    normalized: bytes

    @property
    def mode(self) -> str:
        if self.raw is None:
            return "none"
        return "external" if self.source_path is not None else "inline"


# ---------------------------------------------------------------------------
# Generic safety, JSON and path helpers


def _duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key: " + key)
        result[key] = value
    return result


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-standard non-finite JSON constant: {value}")


def load_json(path: Path, label: str) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise VizError("INPUT_READ", f"Cannot read {label} as UTF-8: {_safe_message(str(exc))}") from exc
    try:
        return json.loads(text, object_pairs_hook=_duplicates, parse_constant=_reject_json_constant)
    except (ValueError, TypeError) as exc:
        raise VizError("INPUT_JSON", f"Invalid {label}: {_safe_message(str(exc))}") from exc


def json_bytes(value: Any) -> bytes:
    try:
        text = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
            allow_nan=False,
            separators=(",", ": "),
        )
    except (ValueError, TypeError) as exc:
        raise VizError("JSON_WRITE", f"Value is not finite, serializable JSON: {_safe_message(str(exc))}") from exc
    return (text + "\n").encode("utf-8")


def write_json(path: Path, value: Any) -> None:
    _assert_no_machine_paths(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def atomic_write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".scientific-viz-write-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise VizError("INPUT_READ", f"Cannot hash input: {_safe_message(str(exc))}") from exc
    return digest.hexdigest()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _same_bytes(left: Path, right: Path) -> bool:
    """Compare two files byte-for-byte without loading either whole file."""
    try:
        if left.stat().st_size != right.stat().st_size:
            return False
        with left.open("rb") as left_handle, right.open("rb") as right_handle:
            while True:
                left_block = left_handle.read(1024 * 1024)
                right_block = right_handle.read(1024 * 1024)
                if left_block != right_block:
                    return False
                if not left_block:
                    return True
    except OSError as exc:
        raise VizError("INPUT_READ", f"Cannot compare file bytes: {_safe_message(str(exc))}") from exc


def _safe_message(message: str) -> str:
    """Remove complete machine-path tokens without exposing their private tails."""
    def redact(match: re.Match[str]) -> str:
        token = match.group(0)
        quote = token[0] if token.startswith(("'", '"')) else ""
        core = token[1:] if quote else token
        placeholder = "<file-url>" if core.lower().startswith("file:") else "<absolute-path>"
        return quote + placeholder + quote if quote else placeholder

    return _SAFE_MESSAGE_PATH_RE.sub(redact, message)[:1600]


def _assert_no_machine_paths(value: Any) -> None:
    """Recursively block machine paths in public structured strings.

    Raw scientific source snapshots are deliberately not passed here: their
    bytes are scientific inputs, not strings rewritten for publication.
    """
    if isinstance(value, dict):
        for key, item in value.items():
            _assert_no_machine_paths(str(key))
            _assert_no_machine_paths(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _assert_no_machine_paths(item)
    elif isinstance(value, str):
        if (
            DRIVE_RE.search(value)
            or "\\\\" in value
            or FILE_URI_RE.search(value)
            or POSIX_ROOT_RE.search(value)
        ):
            # Never include the offending value: it can itself be the secret.
            raise VizError("ABSOLUTE_PATH_OUTPUT", "An output string contains a machine absolute path; use case/output-relative paths")


def _assert_copy_machine_paths(value: Any, location: tuple[Any, ...] = ()) -> None:
    """Recursive raw-copy check with one syntax-aware JSON Pointer exception."""
    if isinstance(value, dict):
        for key, item in value.items():
            key_text = str(key)
            _assert_no_machine_paths(key_text)
            if POSIX_ABSOLUTE_RE.search(key_text):
                raise VizError("ABSOLUTE_PATH_OUTPUT", "An output string contains a machine absolute path; use case/output-relative paths")
            _assert_copy_machine_paths(item, location + (key,))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _assert_copy_machine_paths(item, location + (index,))
    elif isinstance(value, str):
        is_acceptance_pointer = (
            len(location) == 4
            and location[0] == "acceptance"
            and location[1] == "requirements"
            and isinstance(location[2], int)
            and location[3] == "pointer"
        )
        if is_acceptance_pointer:
            return  # RFC 6901 syntax, not a filesystem path; compiler validates it.
        _assert_no_machine_paths(value)
        if POSIX_ABSOLUTE_RE.search(value):
            raise VizError("ABSOLUTE_PATH_OUTPUT", "An output string contains a machine absolute path; use case/output-relative paths")


def _assert_reproduction_publication_inputs(spec: dict[str, Any], contract: OutputContract) -> None:
    """Validate structured inputs before their byte-exact public copies exist.

    Source snapshots are the explicit exception and remain byte-exact scientific
    data.  Spec/contract copies cannot be sanitized after the fact without
    breaking their input hash binding, so unsafe values block before staging.
    """
    _assert_copy_machine_paths(spec)
    if contract.raw is not None:
        _assert_copy_machine_paths(contract.raw)


def _case_relative_file(case_path: Path, supplied: Any, label: str) -> tuple[Path, str]:
    if not isinstance(supplied, str) or not supplied.strip():
        raise VizError("SOURCE_PATH", f"{label} must be a nonempty relative path")
    candidate_text = supplied.strip()
    candidate = Path(candidate_text)
    if candidate.is_absolute() or PureWindowsPath(candidate_text).is_absolute() or re.match(r"^[A-Za-z]:", candidate_text):
        raise VizError("SOURCE_PATH", f"{label} must be relative to the case file")
    root = case_path.resolve().parent
    resolved = (root / candidate).resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise VizError("PATH_ESCAPE", f"{label} escapes the case directory") from exc
    if not resolved.is_file():
        raise VizError("SOURCE_NOT_FOUND", f"{label} does not name an existing file: {relative.as_posix()}")
    return resolved, relative.as_posix()


def _safe_output_relative(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise VizError("OUTPUT_PATH", f"{label} must be a nonempty POSIX relative path")
    if value.startswith("/") or PureWindowsPath(value).is_absolute() or re.match(r"^[A-Za-z]:", value):
        raise VizError("OUTPUT_PATH", f"{label} must be relative to output")
    # Compile one platform-independent public identity before Path or the host
    # filesystem can normalize it.  In particular, a colon in *any* component
    # is forbidden: on NTFS it can select an alternate data stream of another
    # public artifact rather than the spelled base file.  Do not include the
    # supplied value in diagnostics; it may itself contain private information.
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise VizError("PATH_ESCAPE", f"{label} contains an unsafe path component")
    for part in parts:
        if ":" in part:
            raise VizError(
                "OUTPUT_PATH",
                f"{label} contains ':' in a path component; ADS/drive-like identities are not portable output paths",
            )
        if part.endswith((".", " ")):
            raise VizError("OUTPUT_PATH", f"{label} contains a component with a trailing dot or space")
        if any(ord(character) < 32 or character in '<>"|?*' for character in part):
            raise VizError(
                "OUTPUT_PATH",
                f"{label} contains a control character or Windows-forbidden path character",
            )
        # Windows reserves these device names even with an extension.  Trimming
        # spaces before the first dot also rejects spellings such as `NUL .txt`;
        # trailing dots/spaces on the complete component were rejected above.
        windows_stem = part.split(".", 1)[0].rstrip(" ").casefold()
        if windows_stem in _WINDOWS_DEVICE_NAMES:
            raise VizError("OUTPUT_PATH", f"{label} contains a reserved Windows device-name component")
    normalized = Path(value).as_posix()
    reserved = _BUILTIN_OUTPUT_BY_CASEFOLD.get(normalized.casefold())
    if reserved is not None and normalized != reserved:
        raise VizError(
            "REQUIREMENTS_INVALID",
            f"{label} must use the exact reserved built-in artifact spelling {reserved!r}",
        )
    return normalized


def _assert_no_casefold_path_conflicts(paths: Iterable[str], code: str, label: str) -> None:
    """Reject distinct spellings of one portable, case-insensitive identity."""
    seen: dict[str, str] = {}
    for path in paths:
        identity = path.casefold()
        previous = seen.get(identity)
        if previous is not None and previous != path:
            raise VizError(
                code,
                f"{label} contains case-insensitive path identities with conflicting spelling; use exact reserved/generated names",
            )
        seen[identity] = path


def _output_file(output: Path, relative: Any, label: str, must_exist: bool = True) -> tuple[Path, str]:
    normalized = _safe_output_relative(relative, label)
    root = output.resolve()
    resolved = (root / normalized).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise VizError("PATH_ESCAPE", f"{label} escapes the output directory") from exc
    if must_exist and not resolved.is_file():
        raise VizError("REQUIRED_FILE", f"Required output file is missing: {normalized}")
    return resolved, normalized


def _ensure_output_available(output: Path) -> None:
    if output.exists() and not output.is_dir():
        raise VizError("OUTPUT_NOT_EMPTY", "Output exists and is not a directory")
    if output.is_dir() and any(output.iterdir()):
        raise VizError("OUTPUT_NOT_EMPTY", "Refusing to overwrite a nonempty output directory")


def _json_scalar(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if math.isfinite(number) else repr(number).lower()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, bytes):
        return {"sha256": hashlib.sha256(value).hexdigest(), "byte_length": len(value)}
    if isinstance(value, (_datetime.date, _datetime.datetime)):
        return value.isoformat()
    return str(value)


def _require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise VizError("SPEC_FIELD", f"{label} must be an object")
    return value


def _required(mapping: dict[str, Any], key: str, label: str) -> Any:
    if key not in mapping:
        raise VizError("MISSING_FIELD", f"Missing required field: {label}.{key}")
    return mapping[key]


def _nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise VizError("SPEC_FIELD", f"{label} must be a nonempty string")
    return value.strip()


def _finite_number(value: Any, label: str, minimum: float | None = None, strict_minimum: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VizError("SPEC_FIELD", f"{label} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise VizError("SPEC_FIELD", f"{label} must be finite")
    if minimum is not None:
        if strict_minimum and not result > minimum:
            raise VizError("SPEC_FIELD", f"{label} must be greater than {minimum}")
        if not strict_minimum and result < minimum:
            raise VizError("SPEC_FIELD", f"{label} must be at least {minimum}")
    return result


# ---------------------------------------------------------------------------
# Source adapters and profiling


def _validate_sql(query: Any) -> str:
    if not isinstance(query, str) or not query.strip():
        raise VizError("SQL_INVALID", "SQLite query must be a nonempty string")
    text = query.strip()
    if "\x00" in text:
        raise VizError("SQL_INVALID", "SQLite query contains a NUL character")
    # Remove a single optional statement terminator.  sqlite3.execute rejects
    # any additional statement, while query_only and mode=ro provide enforcement
    # even for a statement hidden behind a WITH prefix.
    if text.endswith(";"):
        text = text[:-1].rstrip()
    # Semicolons inside SQL string literals are data, not extra statements.
    # sqlite3.execute performs the definitive single-statement check.
    first = re.match(r"^(?:\s|--[^\n]*(?:\n|$)|/\*.*?\*/)*([A-Za-z]+)", text, re.DOTALL)
    if not first or first.group(1).upper() not in {"SELECT", "WITH"}:
        raise VizError("SQL_INVALID", "Only a single SELECT or WITH ... SELECT statement is accepted")
    if not re.search(r"\bSELECT\b", text, re.IGNORECASE):
        raise VizError("SQL_INVALID", "A WITH query must contain SELECT")
    return text


def _exact_integer(value: Any) -> int | None:
    """Return an integer without a binary-float round trip when one is explicit."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]+", value.strip()):
        try:
            return int(value.strip())
        except ValueError:
            # Python's configurable decimal digit limit rejects otherwise valid
            # integer strings.  Leave the process-wide limit untouched and let
            # profiling apply the historical float/nonfinite fallback instead.
            return None
    return None


def _profile_extreme(value: int | float) -> int | float:
    """Keep legacy floats for exactly representable integers, not rounded big ints."""
    if not isinstance(value, int):
        return value
    try:
        legacy = float(value)
    except OverflowError:
        return value
    return legacy if math.isfinite(legacy) and legacy == value else value


def _column_profile(rows: list[Row], columns: list[str]) -> list[dict[str, Any]]:
    profile: list[dict[str, Any]] = []
    for column in columns:
        missing = 0
        finite_numeric = 0
        nonfinite_numeric = 0
        distinct: set[str] = set()
        numeric_values: list[int | float] = []
        for row in rows:
            value = row.values.get(column)
            if value is None:
                missing += 1
                continue
            try:
                distinct.add(json.dumps(_json_scalar(value), ensure_ascii=False, sort_keys=True, allow_nan=False))
            except (TypeError, ValueError):
                distinct.add(repr(value))
            exact_integer = _exact_integer(value)
            if exact_integer is not None:
                finite_numeric += 1
                numeric_values.append(exact_integer)
                continue
            try:
                if isinstance(value, bool) or isinstance(value, bytes):
                    continue
                number = float(str(value).strip()) if isinstance(value, str) else float(value)
            except (TypeError, ValueError, OverflowError):
                continue
            if math.isfinite(number):
                finite_numeric += 1
                numeric_values.append(number)
            else:
                nonfinite_numeric += 1
        item: dict[str, Any] = {
            "name": column,
            "missing_count": missing,
            "nonmissing_count": len(rows) - missing,
            "finite_numeric_count": finite_numeric,
            "nonfinite_numeric_count": nonfinite_numeric,
            "distinct_count_including_missing": len(distinct) + (1 if missing else 0),
        }
        if numeric_values:
            item["numeric_min"] = _profile_extreme(min(numeric_values))
            item["numeric_max"] = _profile_extreme(max(numeric_values))
        profile.append(item)
    return profile


def _read_csv_source(case_path: Path, source_id: str, adapter: dict[str, Any]) -> Table:
    path, relative = _case_relative_file(case_path, _required(adapter, "path", f"sources.{source_id}"), f"sources.{source_id}.path")
    actual_hash = sha256_file(path)
    encoding = adapter.get("encoding", "utf-8")
    delimiter = adapter.get("delimiter", ",")
    if not isinstance(encoding, str) or not encoding:
        raise VizError("SOURCE_FIELD", f"sources.{source_id}.encoding must be a nonempty string")
    if not isinstance(delimiter, str) or len(delimiter) != 1:
        raise VizError("SOURCE_FIELD", f"sources.{source_id}.delimiter must be exactly one character")
    has_header = adapter.get("has_header", True)
    if not isinstance(has_header, bool):
        raise VizError("SOURCE_FIELD", f"sources.{source_id}.has_header must be boolean")
    missing_values = adapter.get("missing_values", [""])
    if not isinstance(missing_values, list) or not all(isinstance(item, str) for item in missing_values):
        raise VizError("SOURCE_FIELD", f"sources.{source_id}.missing_values must be an array of strings")
    missing = set(missing_values)
    declared_columns = adapter.get("columns")
    if declared_columns is not None and (
        not isinstance(declared_columns, list)
        or not declared_columns
        or not all(isinstance(item, str) and item for item in declared_columns)
        or len(set(declared_columns)) != len(declared_columns)
    ):
        raise VizError("SOURCE_FIELD", f"sources.{source_id}.columns must contain unique nonempty names")
    rows: list[Row] = []
    try:
        with path.open("r", encoding=encoding, newline="") as handle:
            reader = csv.reader(handle, delimiter=delimiter)
            try:
                first = next(reader)
            except StopIteration as exc:
                raise VizError("SOURCE_EMPTY", f"Source {source_id} is empty") from exc
            if has_header:
                columns = first
                if not columns or any(not item for item in columns) or len(set(columns)) != len(columns):
                    raise VizError("SOURCE_COLUMNS", f"Source {source_id} has empty or duplicate header fields")
                if declared_columns is not None and list(declared_columns) != columns:
                    raise VizError("SOURCE_COLUMNS", f"Declared columns do not exactly match the header for source {source_id}")
            else:
                width = len(first)
                columns = list(declared_columns) if declared_columns is not None else [f"column_{i + 1}" for i in range(width)]
                if len(columns) != width:
                    raise VizError("SOURCE_COLUMNS", f"Column-name count does not match the first row for source {source_id}")
            pending = None if has_header else first
            previous_end_line = reader.line_num
            index = 0
            while True:
                # csv.reader.line_num is the physical line just consumed.  The
                # next record therefore starts at the prior end + 1, even when
                # a quoted field spans multiple physical lines.
                file_line = 1 if pending is not None else previous_end_line + 1
                if pending is not None:
                    raw_row = pending
                    pending = None
                else:
                    try:
                        raw_row = next(reader)
                    except StopIteration:
                        break
                previous_end_line = reader.line_num
                index += 1
                if len(raw_row) != len(columns):
                    raise VizError("SOURCE_ROW_WIDTH", f"Source {source_id} data row {index} has {len(raw_row)} fields; expected {len(columns)}")
                values = {
                    column: (None if raw in missing else raw)
                    for column, raw in zip(columns, raw_row)
                }
                rows.append(Row(f"row-{index:06d}", file_line, values))
    except VizError:
        raise
    except (OSError, UnicodeError, csv.Error) as exc:
        raise VizError("SOURCE_READ", f"Cannot parse CSV source {source_id}: {_safe_message(str(exc))}") from exc
    if sha256_file(path) != actual_hash:
        raise VizError("SOURCE_CHANGED", f"Source {source_id} changed while it was read")
    profile = {
        "row_count": len(rows),
        "column_count": len(columns),
        "columns": _column_profile(rows, columns),
        "has_header": has_header,
        "missing_values": list(missing_values),
        "delimiter": delimiter,
        "encoding": encoding,
    }
    return Table(source_id, dict(adapter), relative, actual_hash, columns, rows, profile)


def _read_sqlite_source(case_path: Path, source_id: str, adapter: dict[str, Any]) -> Table:
    path, relative = _case_relative_file(case_path, _required(adapter, "path", f"sources.{source_id}"), f"sources.{source_id}.path")
    actual_hash = sha256_file(path)
    query = _validate_sql(_required(adapter, "query", f"sources.{source_id}"))
    rows: list[Row] = []
    try:
        uri = path.as_uri() + "?mode=ro"
        connection = sqlite3.connect(uri, uri=True)
        try:
            connection.execute("PRAGMA query_only = ON")
            cursor = connection.execute(query)
            if cursor.description is None:
                raise VizError("SQL_INVALID", f"SQLite query for {source_id} returned no columns")
            columns = [item[0] for item in cursor.description]
            if not columns or any(not item for item in columns) or len(set(columns)) != len(columns):
                raise VizError("SOURCE_COLUMNS", f"SQLite query for {source_id} has empty or duplicate output column names")
            for index, values_tuple in enumerate(cursor.fetchall(), start=1):
                if len(values_tuple) != len(columns):
                    raise VizError("SOURCE_ROW_WIDTH", f"SQLite query returned an inconsistent row for source {source_id}")
                rows.append(Row(f"row-{index:06d}", None, dict(zip(columns, values_tuple))))
        finally:
            connection.close()
    except VizError:
        raise
    except sqlite3.Error as exc:
        raise VizError("SQL_INVALID", f"Read-only SQLite query failed for {source_id}: {_safe_message(str(exc))}") from exc
    if sha256_file(path) != actual_hash:
        raise VizError("SOURCE_CHANGED", f"SQLite source {source_id} changed while it was queried")
    profile = {
        "row_count": len(rows),
        "column_count": len(columns),
        "columns": _column_profile(rows, columns),
        "read_only": True,
        "query_only": True,
    }
    saved_adapter = dict(adapter)
    saved_adapter["query"] = query
    return Table(source_id, saved_adapter, relative, actual_hash, columns, rows, profile)


def load_sources(case_path: Path, spec: dict[str, Any]) -> dict[str, Table]:
    sources = _require_mapping(_required(spec, "sources", "spec"), "spec.sources")
    if not sources:
        raise VizError("MISSING_FIELD", "spec.sources must not be empty")
    tables: dict[str, Table] = {}
    for source_id, raw_adapter in sources.items():
        if not isinstance(source_id, str) or not source_id:
            raise VizError("SOURCE_FIELD", "Source IDs must be nonempty strings")
        adapter = _require_mapping(raw_adapter, f"sources.{source_id}")
        kind = adapter.get("type")
        if kind == "csv":
            table = _read_csv_source(case_path, source_id, adapter)
        elif kind == "sqlite":
            table = _read_sqlite_source(case_path, source_id, adapter)
        else:
            raise VizError("SOURCE_TYPE", f"Unsupported source type for {source_id}: {kind!r}")
        tables[source_id] = table
    return tables


# ---------------------------------------------------------------------------
# Figure-spec validation, filtering and calculations


def _export_spec(figure: dict[str, Any], figure_id: str) -> dict[str, Any]:
    export = _require_mapping(_required(figure, "export", f"figures.{figure_id}"), f"figures.{figure_id}.export")
    formats = _required(export, "formats", f"figures.{figure_id}.export")
    if not isinstance(formats, list) or not formats or any(item not in FORMATS for item in formats) or len(set(formats)) != len(formats):
        raise VizError("EXPORT_SPEC", f"figures.{figure_id}.export.formats must be a nonempty unique subset of png/svg/pdf")
    width = _finite_number(_required(export, "width_in", f"figures.{figure_id}.export"), f"{figure_id}.width_in", 0, True)
    height = _finite_number(_required(export, "height_in", f"figures.{figure_id}.export"), f"{figure_id}.height_in", 0, True)
    dpi = _finite_number(_required(export, "dpi", f"figures.{figure_id}.export"), f"{figure_id}.dpi", 0, True)
    if "png" in formats and dpi < 300:
        raise VizError("DPI_TOO_LOW", f"Figure {figure_id} requests PNG below 300 dpi")
    min_font = _finite_number(export.get("min_font_pt", 7), f"{figure_id}.min_font_pt", 7)
    placement_width = _finite_number(
        export.get("placement_width_in", width),
        f"{figure_id}.placement_width_in",
        0,
        True,
    )
    placement_scale = placement_width / width
    effective_min_font = min_font * placement_scale
    if "placement_width_in" in export and effective_min_font < 7:
        raise VizError(
            "PLACEMENT_FONT_TOO_SMALL",
            f"Figure {figure_id} declares placement_width_in={placement_width:g} in; "
            f"min_font_pt={min_font:g} at width_in={width:g} gives "
            f"effective_min_font_pt={effective_min_font:.6g}, below the 7 pt placement minimum",
        )
    font_families = export.get("font_families", ["DejaVu Sans"])
    if (
        not isinstance(font_families, list)
        or not font_families
        or any(not isinstance(item, str) or not item.strip() for item in font_families)
    ):
        raise VizError("FONT_SPEC", f"figures.{figure_id}.export.font_families must be a nonempty array of font family names")
    return {
        "formats": list(formats),
        "width_in": width,
        "height_in": height,
        "dpi": dpi,
        "min_font_pt": min_font,
        "placement_width_in": placement_width,
        "placement_scale": placement_scale,
        "effective_min_font_pt": effective_min_font,
        "font_families": [item.strip() for item in font_families],
    }


def _column(mapping: Any, label: str) -> str:
    return _nonempty_string(_required(_require_mapping(mapping, label), "column", label), f"{label}.column")


def _axis(mapping: Any, label: str, require_stat: bool = False) -> dict[str, Any]:
    axis = _require_mapping(mapping, label)
    result = {
        "column": _column(axis, label),
        "label": _nonempty_string(axis.get("label", axis["column"]), f"{label}.label"),
        "unit": str(axis.get("unit", "")),
        "scale": axis.get("scale", "linear"),
    }
    if result["scale"] not in {"linear", "log"}:
        raise VizError("SCALE_INVALID", f"{label}.scale must be linear or log")
    if require_stat:
        result["stat"] = _required(axis, "stat", label)
    return result


def _group(mapping: Any, label: str) -> dict[str, Any] | None:
    if mapping is None:
        return None
    group = _require_mapping(mapping, label)
    column = _column(group, label)
    result: dict[str, Any] = {
        "column": column,
        "label": _nonempty_string(group.get("label", column), f"{label}.label"),
    }
    if "order" in group:
        order = group["order"]
        if not isinstance(order, list) or not order:
            raise VizError("CATEGORY_ORDER", f"{label}.order must be a nonempty array of unique, nonempty strings")
        if any(not isinstance(item, str) or not item.strip() for item in order):
            raise VizError("CATEGORY_ORDER", f"{label}.order must contain only nonempty strings; blank items and other JSON types are invalid")
        if len(set(order)) != len(order):
            raise VizError("CATEGORY_ORDER", f"{label}.order contains duplicate categories: {order!r}")
        result["order"] = copy.deepcopy(order)
    return result


def _ordered_categories(
    observed: list[str], mapping: dict[str, Any] | None, figure_id: str, label: str
) -> list[str]:
    """Apply a declared order only to the exact post-filter observed set.

    The no-order branch deliberately returns the historical sorted list without
    adding mapping or output fields, preserving every legacy output byte.
    """
    if mapping is None or "order" not in mapping:
        return observed
    declared = mapping["order"]
    observed_set = set(observed)
    declared_set = set(declared)
    missing = [name for name in observed if name not in declared_set]
    extra = [name for name in declared if name not in observed_set]
    if missing or extra or len(observed) != len(declared):
        raise VizError(
            "CATEGORY_ORDER",
            f"Figure {figure_id} {label}.order must exactly match observed categories after explicit filters "
            f"and authorized invalid-value exclusions; missing={missing!r}, extra={extra!r}, observed={observed!r}",
        )
    return list(declared)


def _axis_label(axis: dict[str, Any]) -> str:
    unit = str(axis.get("unit", "")).strip()
    return f"{axis['label']} ({unit})" if unit else str(axis["label"])


def _raw(value: Any) -> Any:
    return _json_scalar(value)


def _numeric(value: Any) -> float:
    if value is None:
        raise ValueError("missing")
    if isinstance(value, bool) or isinstance(value, bytes):
        raise ValueError("not numeric")
    try:
        result = float(str(value).strip()) if isinstance(value, str) else float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("not numeric") from exc
    if math.isnan(result):
        raise ValueError("non-finite NaN")
    if math.isinf(result):
        raise ValueError("non-finite infinity")
    if not math.isfinite(result):
        raise ValueError("non-finite")
    return result


def _filter_value(raw: Any, target: Any, op: str) -> bool:
    if op == "in":
        if not isinstance(target, list):
            raise VizError("FILTER_INVALID", "Filter op 'in' requires an array value")
        return any(_filter_value(raw, item, "eq") for item in target)
    if raw is None or target is None:
        if op == "eq":
            return raw is None and target is None
        if op == "ne":
            return not (raw is None and target is None)
        return False
    exact_left = _exact_integer(raw)
    exact_right = _exact_integer(target)
    numeric_target = isinstance(target, (int, float)) and not isinstance(target, bool)
    if exact_left is not None and exact_right is not None:
        # JSON integers and integer-form source text stay arbitrary precision;
        # in particular, adjacent integers above 2**53 must not coalesce.
        left, right = exact_left, exact_right
    elif numeric_target:
        try:
            # Python's int/float comparison is exact; coercing both operands to
            # float would reintroduce the same >2**53 merge for mixed targets.
            left = exact_left if exact_left is not None else _numeric(raw)
            right = exact_right if exact_right is not None else _numeric(target)
        except ValueError:
            return False
    else:
        left_text = str(raw)
        right_text = str(target)
        try:
            left_number = _numeric(raw)
            right_number = _numeric(target)
            left, right = left_number, right_number  # type: ignore[assignment]
        except ValueError:
            left, right = left_text, right_text  # type: ignore[assignment]
    if op == "eq":
        return bool(left == right)
    if op == "ne":
        return bool(left != right)
    if op == "lt":
        return bool(left < right)
    if op == "lte":
        return bool(left <= right)
    if op == "gt":
        return bool(left > right)
    if op == "gte":
        return bool(left >= right)
    raise VizError("FILTER_INVALID", f"Unsupported filter operator: {op}")


def _filters(figure: dict[str, Any], figure_id: str) -> list[dict[str, Any]]:
    filters = figure.get("filters", [])
    if not isinstance(filters, list):
        raise VizError("FILTER_INVALID", f"Figure {figure_id} filters must be an array")
    result: list[dict[str, Any]] = []
    for index, item in enumerate(filters):
        filt = _require_mapping(item, f"figures.{figure_id}.filters[{index}]")
        column = _nonempty_string(_required(filt, "column", "filter"), "filter.column")
        op = _required(filt, "op", "filter")
        if op not in FILTER_OPS:
            raise VizError("FILTER_INVALID", f"Unsupported filter operator: {op!r}")
        if "value" not in filt:
            raise VizError("MISSING_FIELD", "Every filter requires value")
        if op == "in" and not isinstance(filt["value"], list):
            raise VizError("FILTER_INVALID", "Filter op 'in' requires an array value")
        # JSON filter values, especially arrays used by IN and explicit nulls,
        # must survive preparation unchanged for filtering, captions and audit.
        result.append({"column": column, "op": op, "value": copy.deepcopy(filt["value"])})
    return result


def _apply_filters(rows: list[Row], filters: list[dict[str, Any]]) -> tuple[list[Row], list[dict[str, Any]]]:
    selected: list[Row] = []
    excluded: list[dict[str, Any]] = []
    for row in rows:
        failed = [f"{item['column']} {item['op']} {item['value']!r}" for item in filters if not _filter_value(row.values.get(item["column"]), item["value"], item["op"])]
        if failed:
            excluded.append({"source_row_id": row.row_id, "reason": "explicit filter", "failed_filters": failed})
        else:
            selected.append(row)
    return selected, excluded


def _validate_category_budget(
    figure_id: str, export: dict[str, Any], labels: Iterable[Any], role: str
) -> None:
    """Fail rather than silently sampling categories beyond a physical budget.

    Each category reserves 24 pt of final figure width.  Total labels may use at
    most the full final width at a conservative 0.60 em per character.  These
    deliberately simple bounds are documented with FigureSpec and are applied
    separately to every categorical encoding (x ticks, bars and legend groups).
    """
    names = [str(item) for item in labels]
    width_pt = float(export["width_in"]) * 72.0
    max_count = max(1, int(math.floor(width_pt / 24.0)))
    max_characters = max(1, int(math.floor(width_pt / (float(export["min_font_pt"]) * 0.60))))
    if len(names) > max_count:
        raise VizError(
            "CATEGORY_BUDGET",
            f"Figure {figure_id} {role} has {len(names)} categories; final width {export['width_in']} in permits at most {max_count} (24 pt per category)",
        )
    total_characters = sum(len(item) for item in names)
    if total_characters > max_characters:
        raise VizError(
            "CATEGORY_BUDGET",
            f"Figure {figure_id} {role} labels total {total_characters} characters; final width/font budget permits at most {max_characters}",
        )


def _style_mapping(groups: Iterable[str], preserve_order: bool = False) -> dict[str, dict[str, Any]]:
    # Historical callers retain alphabetical assignment.  An explicit declared
    # order instead controls color/marker/linestyle assignment as one sequence.
    names = [str(item) for item in groups] if preserve_order else sorted(str(item) for item in groups)
    if len(names) > len(PALETTE) * len(MARKERS):
        raise VizError("TOO_MANY_GROUPS", f"At most {len(PALETTE) * len(MARKERS)} groups can receive unique redundant encodings")
    result: dict[str, dict[str, Any]] = {}
    for index, name in enumerate(names):
        result[name] = {
            "color": PALETTE[index % len(PALETTE)],
            "marker": MARKERS[(index + index // len(MARKERS)) % len(MARKERS)],
            "linestyle": LINESTYLES[index % len(LINESTYLES)],
        }
    return result


def _linestyle_json(value: Any) -> Any:
    if isinstance(value, str):
        return value
    if isinstance(value, tuple):
        return [value[0], list(value[1])]
    return str(value)


def _encoding_json(styles: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        name: {"color": style["color"], "marker": style["marker"], "linestyle": _linestyle_json(style["linestyle"])}
        for name, style in styles.items()
    }


def _invalid_error(figure_id: str, exclusion: dict[str, Any]) -> VizError:
    reasons = "; ".join(item["reason"] for item in exclusion["invalid_values"])
    return VizError(
        "INVALID_DATA",
        f"Figure {figure_id} requires finite values; {exclusion['source_row_id']} is invalid ({reasons}). "
        "Set allow_exclude_invalid=true only when the case authorizes exclusion",
    )


def _quantitative_rows(
    rows: list[Row],
    columns: list[str],
    figure_id: str,
    allow_exclude: bool,
    positive: set[str] | None = None,
) -> tuple[list[Row], dict[str, dict[str, float]], list[dict[str, Any]]]:
    positive = positive or set()
    valid_rows: list[Row] = []
    values: dict[str, dict[str, float]] = {}
    exclusions: list[dict[str, Any]] = []
    for row in rows:
        parsed: dict[str, float] = {}
        problems: list[dict[str, Any]] = []
        for column in columns:
            raw_value = row.values.get(column)
            try:
                number = _numeric(raw_value)
                if column in positive and number <= 0:
                    raise ValueError("non-positive value on log scale")
                parsed[column] = number
            except ValueError as exc:
                problems.append({"column": column, "raw_value": _raw(raw_value), "reason": str(exc)})
        if problems:
            exclusion = {"source_row_id": row.row_id, "file_line": row.file_line, "reason": "invalid required value", "invalid_values": problems}
            if not allow_exclude:
                raise _invalid_error(figure_id, exclusion)
            exclusions.append(exclusion)
        else:
            valid_rows.append(row)
            values[row.row_id] = parsed
    return valid_rows, values, exclusions


def _categorical_problems(rows: list[Row], columns: list[str]) -> dict[str, list[dict[str, Any]]]:
    problems: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        items = []
        for column in columns:
            if row.values.get(column) is None:
                items.append({"column": column, "raw_value": None, "reason": "missing"})
        if items:
            problems[row.row_id] = items
    return problems


def _exclude_categorical(
    rows: list[Row], columns: list[str], figure_id: str, allow_exclude: bool
) -> tuple[list[Row], list[dict[str, Any]]]:
    valid: list[Row] = []
    excluded: list[dict[str, Any]] = []
    for row in rows:
        problems = [
            {"column": column, "raw_value": _raw(row.values.get(column)), "reason": "missing"}
            for column in columns
            if row.values.get(column) is None
        ]
        if problems:
            exclusion = {"source_row_id": row.row_id, "file_line": row.file_line, "reason": "invalid required category", "invalid_values": problems}
            if not allow_exclude:
                raise _invalid_error(figure_id, exclusion)
            excluded.append(exclusion)
        else:
            valid.append(row)
    return valid, excluded


def _category_key(value: Any) -> tuple[str, str]:
    """Type-faithful identity for values returned by the supported adapters."""
    if value is None:
        return "NULL", ""
    if isinstance(value, bool):
        return "BOOLEAN", str(value)
    if isinstance(value, (int, np.integer)):
        return "INTEGER", str(int(value))
    if isinstance(value, (float, np.floating)):
        return "REAL", repr(float(value))
    if isinstance(value, str):
        return "TEXT", value
    if isinstance(value, bytes):
        return "BLOB", value.hex()
    if isinstance(value, (_datetime.date, _datetime.datetime)):
        return type(value).__name__.upper(), value.isoformat()
    return f"{type(value).__module__}.{type(value).__qualname__}", repr(value)


def _category_labels(rows: list[Row], column: str) -> dict[tuple[str, str], str]:
    """Preserve legacy labels unless distinct typed values would share one.

    The public name is only a label; all grouping decisions use the typed key.
    A deterministic type suffix is added solely to members of an actual legacy
    spelling collision.  Reserved legacy labels and a stable digest fallback
    prevent a user category from impersonating one of those suffixes.
    """
    values: dict[tuple[str, str], Any] = {}
    for row in rows:
        value = row.values[column]
        values.setdefault(_category_key(value), value)
    by_legacy: dict[str, list[tuple[str, str]]] = {}
    for key, value in values.items():
        by_legacy.setdefault(str(value), []).append(key)

    labels: dict[tuple[str, str], str] = {}
    reserved = {legacy for legacy, keys in by_legacy.items() if len(keys) == 1}
    for legacy, keys in by_legacy.items():
        if len(keys) == 1:
            labels[keys[0]] = legacy
    used = set(reserved)
    for legacy in sorted(legacy for legacy, keys in by_legacy.items() if len(keys) > 1):
        for key in sorted(by_legacy[legacy]):
            type_label = key[0]
            candidate = f"{legacy} [{type_label}]"
            if candidate in used:
                identity = (key[0] + "\0" + key[1]).encode("utf-8", "surrogatepass")
                digest = hashlib.sha256(identity).hexdigest()[:12]
                candidate = f"{legacy} [{type_label}; id={digest}]"
            root = candidate
            suffix = 2
            while candidate in used:
                candidate = f"{root} [{suffix}]"
                suffix += 1
            labels[key] = candidate
            used.add(candidate)
    return labels


def _group_names(
    rows: list[Row],
    group: dict[str, str] | None,
    labels: dict[tuple[str, str], str] | None = None,
) -> list[str]:
    if group is None:
        return ["__all__"]
    label_map = _category_labels(rows, group["column"]) if labels is None else labels
    observed = {_category_key(row.values[group["column"]]) for row in rows}
    return sorted(label_map[key] for key in observed)


def _group_name(
    row: Row,
    group: dict[str, str] | None,
    labels: dict[tuple[str, str], str] | None = None,
) -> str:
    if group is None:
        return "__all__"
    label_map = _category_labels([row], group["column"]) if labels is None else labels
    return label_map[_category_key(row.values[group["column"]])]


def _parse_iso(value: Any) -> _datetime.datetime:
    text = str(value).strip()
    try:
        parsed = _datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("not ISO datetime") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_datetime.timezone.utc)
    return parsed


def _percentile(values: np.ndarray, q: float, method: str) -> float:
    try:
        return float(np.percentile(values, q, method=method))
    except TypeError:
        # NumPy < 2.0 names the same argument 'interpolation'.
        try:
            return float(np.percentile(values, q, interpolation=method))
        except (ValueError, TypeError) as exc:
            raise VizError("PERCENTILE_METHOD", f"Unsupported percentile method: {method}") from exc
    except ValueError as exc:
        raise VizError("PERCENTILE_METHOD", f"Unsupported percentile method: {method}") from exc


def _base_prepared(figure: dict[str, Any], index: int, table: Table) -> dict[str, Any]:
    figure_id = _nonempty_string(_required(figure, "figure_id", f"figures[{index}]"), f"figures[{index}].figure_id")
    if not ID_RE.fullmatch(figure_id):
        raise VizError("FIGURE_ID", "Figure IDs must use lowercase ASCII letters, digits and single separating hyphens")
    kind = _required(figure, "kind", f"figures.{figure_id}")
    if kind not in KINDS:
        raise VizError("FIGURE_KIND", f"Unsupported figure kind: {kind!r}")
    if figure.get("source") != table.source_id:
        raise VizError("SOURCE_REFERENCE", f"Figure {figure_id} must reference declared source {figure.get('source')!r}")
    title = _nonempty_string(_required(figure, "title", f"figures.{figure_id}"), f"figures.{figure_id}.title")
    caption = _nonempty_string(_required(figure, "caption", f"figures.{figure_id}"), f"figures.{figure_id}.caption")
    allow_exclude = figure.get("allow_exclude_invalid", False)
    if not isinstance(allow_exclude, bool):
        raise VizError("SPEC_FIELD", f"figures.{figure_id}.allow_exclude_invalid must be boolean")
    return {
        "figure_id": figure_id,
        "kind": kind,
        "source": table.source_id,
        "title": title,
        "caption": caption,
        "export": _export_spec(figure, figure_id),
        "allow_exclude_invalid": allow_exclude,
        "filters": _filters(figure, figure_id),
        "_figure": figure,
        "_table": table,
    }


def _bar_visual_layout(
    bars: list[dict[str, Any]], error: dict[str, Any], show_n: bool
) -> dict[str, Any]:
    """Compute auditable bar subtitles, n-label anchors and clipping-safe limits."""
    error_kind = error["kind"]
    ddof = error["ddof"]
    if error_kind == "sd":
        error_title = f"Error bars: SD (ddof={ddof})"
    elif error_kind == "se":
        error_title = f"Error bars: SE (ddof={ddof})"
    else:
        error_title = "Error bars: None"
    if show_n:
        n_position = "outside_error_range" if error_kind != "none" else "outside_bar_end"
        n_title = "n outside error range" if error_kind != "none" else "n outside bar ends"
    else:
        n_position = "not_shown"
        n_title = "n not shown on bars"

    lows = [bar["error_low"] if bar["error_low"] is not None else bar["aggregate"] for bar in bars]
    highs = [bar["error_high"] if bar["error_high"] is not None else bar["aggregate"] for bar in bars]
    lower = min(lows + [bar["aggregate"] for bar in bars] + [0.0])
    upper = max(highs + [bar["aggregate"] for bar in bars] + [0.0])
    span = upper - lower
    if not math.isfinite(span):
        raise VizError("NUMERIC_INVALID", "Bar values/error ranges produced a non-finite axis span")
    scale = max(abs(lower), abs(upper), 1.0)
    pad = span * 0.08 if span > 0 else scale * 0.08
    n_offset = span * 0.025 if span > 0 else pad * 0.35
    # In data coordinates this reserves more than a minimum-font line for the
    # label beyond its anchor.  A further normal axis pad is added below.
    label_clearance = max(span * 0.055, pad * 0.70)
    annotations: list[dict[str, Any]] = []
    axis_lower = lower
    axis_upper = upper
    if show_n:
        for bar in bars:
            negative = bar["aggregate"] < 0
            anchor = (
                min(bar["error_low"] if bar["error_low"] is not None else bar["aggregate"], bar["aggregate"], 0.0)
                if negative
                else max(bar["error_high"] if bar["error_high"] is not None else bar["aggregate"], bar["aggregate"], 0.0)
            )
            y = anchor - n_offset if negative else anchor + n_offset
            if negative:
                axis_lower = min(axis_lower, y - label_clearance)
                vertical_alignment = "top"
            else:
                axis_upper = max(axis_upper, y + label_clearance)
                vertical_alignment = "bottom"
            annotations.append(
                {
                    "element_id": f"{bar['element_id']}-n-label",
                    "element_type": "bar_n_label",
                    "bar_element_id": bar["element_id"],
                    "category": bar["category"],
                    "text": f"n={bar['n']}",
                    "x": bar["x"],
                    "y": y,
                    "horizontal_alignment": "center",
                    "vertical_alignment": vertical_alignment,
                    "position": n_position,
                }
            )
    bottom = axis_lower - pad if axis_lower < 0 else 0.0
    top = axis_upper + pad if axis_upper > 0 else 0.0
    if bottom == top:
        top = pad
    if not all(math.isfinite(value) for value in (bottom, top)) or not bottom < top:
        raise VizError("NUMERIC_INVALID", "Bar values/error ranges did not produce finite, ordered axis limits")
    return {
        "subtitle": f"{error_title}; {n_title}",
        "show_n": show_n,
        "n_label_position": n_position,
        "n_annotations": annotations,
        "y_limits": [bottom, top],
    }


def _scatter_coincidence(points: list[dict[str, Any]]) -> dict[str, Any]:
    """Count exact plotted-coordinate repeats without changing any observation."""
    sites: dict[tuple[float, float], list[dict[str, Any]]] = {}
    group_sites: dict[tuple[str, float, float], int] = {}
    for point in points:
        x = float(point["plotted_x"])
        y = float(point["plotted_y"])
        group = point["group"] or "__all__"
        sites.setdefault((x, y), []).append(point)
        key = (group, x, y)
        group_sites[key] = group_sites.get(key, 0) + 1

    repeated = [members for members in sites.values() if len(members) > 1]
    repeated_group_counts = [count for count in group_sites.values() if count > 1]
    cross_group_sites = []
    cross_group_pair_sites = 0
    cross_group_point_pairs = 0
    cross_group_extra_rows = 0
    for members in sites.values():
        group_counts: dict[str, int] = {}
        for point in members:
            group = point["group"] or "__all__"
            group_counts[group] = group_counts.get(group, 0) + 1
        if len(group_counts) < 2:
            continue
        cross_group_sites.append(members)
        cross_group_extra_rows += len(group_counts) - 1
        cross_group_pair_sites += math.comb(len(group_counts), 2)
        counts = list(group_counts.values())
        cross_group_point_pairs += (len(members) ** 2 - sum(count * count for count in counts)) // 2

    return {
        "unique_xy_count": len(sites),
        "coincident_xy_count": len(repeated),
        "coincident_extra_rows": len(points) - len(sites),
        "coincident_rows_involved": sum(len(members) for members in repeated),
        "max_coincident_n": max((len(members) for members in sites.values()), default=0),
        "within_group_unique_xy_count": len(group_sites),
        "within_group_coincident_extra_rows": len(points) - len(group_sites),
        "within_group_coincident_rows_involved": sum(repeated_group_counts),
        "within_group_max_coincident_n": max(group_sites.values(), default=0),
        "cross_group_coincident_xy_count": len(cross_group_sites),
        "cross_group_coincident_rows_involved": sum(len(members) for members in cross_group_sites),
        "cross_group_coincident_extra_rows": cross_group_extra_rows,
        "cross_group_coincident_group_pair_sites": cross_group_pair_sites,
        "cross_group_coincident_point_pairs": cross_group_point_pairs,
    }


def _scatter_subtitle(statistics: dict[str, Any]) -> str:
    """Put the plotted row count in every standalone scatter figure.

    Exact-coordinate detail remains useful when repeats exist, but a lack of
    repeats is not a reason to omit n from the PNG/SVG/PDF itself.
    """
    subtitle = f"n={statistics['point_count']}"
    if statistics["coincident_extra_rows"]:
        subtitle += (
            f"; {statistics['unique_xy_count']} unique x–y; "
            f"max {statistics['max_coincident_n']} rows/site"
        )
    return subtitle


def _srgb_relative_luminance(rgb: Iterable[float]) -> float:
    channels = [float(item) for item in rgb]
    if len(channels) != 3 or any(not math.isfinite(item) or not 0 <= item <= 1 for item in channels):
        raise VizError("NUMERIC_INVALID", "Heatmap background must contain three finite sRGB channels in [0, 1]")
    linear = [item / 12.92 if item <= 0.04045 else ((item + 0.055) / 1.055) ** 2.4 for item in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _heatmap_annotation_style(r: float) -> dict[str, Any]:
    """Use the actual rendered cividis sRGB cell color to select black/white text."""
    value = float(r)
    if not math.isfinite(value) or not -1 <= value <= 1:
        raise VizError("NUMERIC_INVALID", "Heatmap annotation color requires a finite Pearson r in [-1, 1]")
    color_scale_position = (value + 1.0) / 2.0
    # Match ScalarMappable's actual 8-bit export path instead of computing
    # contrast from unquantized colormap floats.
    rgba8 = matplotlib.colormaps[HEATMAP_CMAP_NAME](color_scale_position, bytes=True)
    background_srgb = [float(item) / 255.0 for item in rgba8[:3]]
    luminance = _srgb_relative_luminance(background_srgb)
    black_contrast = (luminance + 0.05) / 0.05
    white_contrast = 1.05 / (luminance + 0.05)
    use_black = black_contrast >= white_contrast
    return {
        "color_scale_position": color_scale_position,
        "background_srgb": background_srgb,
        "background_hex": "#" + "".join(f"{round(item * 255):02X}" for item in background_srgb),
        "background_relative_luminance": luminance,
        "black_contrast_ratio": black_contrast,
        "white_contrast_ratio": white_contrast,
        "text_color": "#000000" if use_black else "#FFFFFF",
        "contrast_ratio": black_contrast if use_black else white_contrast,
    }


def _require_source_columns(
    table: Table, columns: Iterable[tuple[str, str]], figure_id: str
) -> None:
    """Distinguish misspelled references from genuinely missing row values."""
    for role, column in columns:
        if column not in table.columns:
            raise VizError(
                "MISSING_FIELD",
                f"Figure {figure_id} role {role} references missing source column {column!r}",
            )


def _source_column_references(
    figure: dict[str, Any], prepared: dict[str, Any]
) -> list[tuple[str, str]]:
    """Collect every data-column role before filtering or parsing any rows."""
    figure_id = prepared["figure_id"]
    kind = prepared["kind"]
    references = [
        (f"filters[{index}]", filt["column"])
        for index, filt in enumerate(prepared["filters"])
    ]

    def mapping_column(key: str) -> str:
        label = f"figures.{figure_id}.{key}"
        return _column(_required(figure, key, f"figures.{figure_id}"), label)

    if kind in {"scatter", "line"}:
        references.extend((("x", mapping_column("x")), ("y", mapping_column("y"))))
        if figure.get("group") is not None:
            references.append(("group", mapping_column("group")))
    elif kind == "bar":
        references.extend((("category", mapping_column("category")), ("value", mapping_column("value"))))
    elif kind in {"histogram", "boxplot"}:
        references.append(("value", mapping_column("value")))
        if kind == "boxplot" and figure.get("group") is not None:
            references.append(("group", mapping_column("group")))
    else:
        variables_spec = _required(figure, "variables", f"figures.{figure_id}")
        if not isinstance(variables_spec, list) or len(variables_spec) < 2:
            raise VizError("VARIABLES_INVALID", f"Heatmap {figure_id} requires at least two variables")
        for index, item in enumerate(variables_spec):
            if isinstance(item, str):
                column = item
            else:
                column = _column(item, f"figures.{figure_id}.variables[{index}]")
            references.append((f"variables[{index}]", column))
    return references


def prepare_figure(figure: dict[str, Any], index: int, table: Table) -> dict[str, Any]:
    prepared = _base_prepared(figure, index, table)
    figure_id = prepared["figure_id"]
    kind = prepared["kind"]
    allow_exclude = prepared["allow_exclude_invalid"]
    _require_source_columns(table, _source_column_references(figure, prepared), figure_id)
    filtered, filter_exclusions = _apply_filters(table.rows, prepared["filters"])
    if not filtered:
        raise VizError("NO_DATA", f"Figure {figure_id} has no rows after explicit filters")
    prepared["filter_exclusions"] = filter_exclusions

    if kind in {"scatter", "line"}:
        x_mapping = _require_mapping(_required(figure, "x", f"figures.{figure_id}"), f"figures.{figure_id}.x")
        x = _axis(x_mapping, f"figures.{figure_id}.x")
        y = _axis(_required(figure, "y", f"figures.{figure_id}"), f"figures.{figure_id}.y")
        if kind == "line":
            declared_x_type = _required(x_mapping, "type", f"figures.{figure_id}.x")
            if declared_x_type not in {"numeric", "temporal", "category"}:
                raise VizError("X_TYPE_INVALID", f"Line figure {figure_id} x.type must be numeric, temporal or category")
            if declared_x_type != "numeric" and x["scale"] == "log":
                raise VizError("SCALE_INVALID", f"Line figure {figure_id} cannot use categorical/temporal x with a log scale")
            x["type"] = declared_x_type
        group = _group(figure.get("group"), f"figures.{figure_id}.group")
        categorical = [group["column"]] if group else []
        filtered, category_exclusions = _exclude_categorical(filtered, categorical, figure_id, allow_exclude)
        if kind == "scatter":
            positive = {axis["column"] for axis in (x, y) if axis["scale"] == "log"}
            valid, numeric, invalid_exclusions = _quantitative_rows(
                filtered, [x["column"], y["column"]], figure_id, allow_exclude, positive
            )
            x_type = "numeric"
            x_raw_to_plotted = {row.row_id: numeric[row.row_id][x["column"]] for row in valid}
        else:
            # Y is quantitative.  X never uses inference: every row is parsed
            # according to the declared type, and failures are either blocking
            # or individually recorded under explicit exclusion authorization.
            valid, numeric_y, invalid_exclusions = _quantitative_rows(
                filtered, [y["column"]], figure_id, allow_exclude, {y["column"]} if y["scale"] == "log" else set()
            )
            x_type = x["type"]
            x_valid: list[Row] = []
            x_raw_to_plotted: dict[str, float] = {}
            for row in valid:
                raw_x = row.values.get(x["column"])
                try:
                    if x_type == "numeric":
                        plotted_x = _numeric(raw_x)
                        if x["scale"] == "log" and plotted_x <= 0:
                            raise ValueError("non-positive value on log scale")
                    elif x_type == "temporal":
                        plotted_x = float(mdates.date2num(_parse_iso(raw_x)))
                    else:
                        if raw_x is None:
                            raise ValueError("missing category")
                        plotted_x = 0.0  # replaced by stable category positions below
                except ValueError as exc:
                    exclusion = {
                        "source_row_id": row.row_id,
                        "file_line": row.file_line,
                        "reason": "invalid required x value",
                        "invalid_values": [{"column": x["column"], "raw_value": _raw(raw_x), "reason": str(exc)}],
                    }
                    if not allow_exclude:
                        raise _invalid_error(figure_id, exclusion)
                    invalid_exclusions.append(exclusion)
                    continue
                x_valid.append(row)
                x_raw_to_plotted[row.row_id] = plotted_x
            valid = x_valid
            numeric = {row.row_id: numeric_y[row.row_id] for row in valid}
            if not valid:
                raise VizError("NO_DATA", f"Figure {figure_id} has no valid rows after declared x parsing")
            if x_type == "category":
                x_category_labels = _category_labels(valid, x["column"])
                categories = list(dict.fromkeys(
                    x_category_labels[_category_key(row.values.get(x["column"]))]
                    for row in valid
                ))
                category_position = {name: float(position) for position, name in enumerate(categories)}
                x_raw_to_plotted = {
                    row.row_id: category_position[x_category_labels[_category_key(row.values.get(x["column"]))]]
                    for row in valid
                }
        if not valid:
            raise VizError("NO_DATA", f"Figure {figure_id} has no valid rows")
        sort_x = figure.get("sort_x", False) if kind == "line" else False
        if not isinstance(sort_x, bool):
            raise VizError("SPEC_FIELD", f"figures.{figure_id}.sort_x must be boolean")
        if sort_x:
            valid = sorted(valid, key=lambda row: (x_raw_to_plotted[row.row_id], row.row_id))
        group_labels = _category_labels(valid, group["column"]) if group else None
        names = _ordered_categories(_group_names(valid, group, group_labels), group, figure_id, "group")
        if group:
            _validate_category_budget(prepared["figure_id"], prepared["export"], names, "group encoding")
        # Grouping state comes from the mapping, never from a user-representable
        # category string.  The legacy "__all__" key is confined to ungrouped data.
        grouped = group is not None
        styles = _style_mapping(
            names if grouped else [],
            preserve_order=bool(group and "order" in group),
        )
        if not grouped:
            styles = {"__all__": {"color": PALETTE[0], "marker": MARKERS[0], "linestyle": LINESTYLES[0]}}
        categories = list(dict.fromkeys(
            x_category_labels[_category_key(row.values.get(x["column"]))]
            for row in valid
        )) if kind == "line" and x_type == "category" else []
        if kind == "line" and x_type == "category":
            _validate_category_budget(figure_id, prepared["export"], categories, "categorical x encoding")
        points: list[dict[str, Any]] = []
        for point_index, row in enumerate(valid, start=1):
            name = _group_name(row, group, group_labels)
            plotted_y = numeric[row.row_id][y["column"]]
            point = {
                "element_id": f"point-{point_index:06d}",
                "element_type": "scatter_point" if kind == "scatter" else "line_vertex",
                "source_row_id": row.row_id,
                "file_line": row.file_line,
                "group": name if grouped else None,
                "raw_x": _raw(row.values.get(x["column"])),
                "raw_y": _raw(row.values.get(y["column"])),
                "plotted_x": float(x_raw_to_plotted[row.row_id]),
                "plotted_y": float(plotted_y),
                "x_type": x_type,
                "style": _encoding_json({name: styles[name]})[name],
            }
            points.append(point)
        point_statistics: dict[str, Any] = {
            "point_count": len(points),
            "groups": [
                {
                    "category": name if grouped else "All",
                    "n": sum(1 for point in points if (point["group"] if grouped else "__all__") == name),
                }
                for name in names
            ],
        }
        scatter_plot: dict[str, Any] = {}
        if kind == "scatter":
            coincidence = _scatter_coincidence(points)
            point_statistics.update(coincidence)
            point_statistics["alpha"] = SCATTER_ALPHA
            point_statistics["subtitle"] = _scatter_subtitle(point_statistics)
            scatter_plot = {
                "alpha": SCATTER_ALPHA,
                "coincidence": coincidence,
                "subtitle": point_statistics["subtitle"],
            }
        prepared.update(
            {
                "x": x,
                "y": y,
                "group": group,
                "sort_x": sort_x,
                "x_type": x_type,
                "categories": categories,
                "styles": styles,
                "excluded_invalid": category_exclusions + invalid_exclusions,
                "plot_data": {"points": points, "x_type": x_type, "categories": categories, "sort_x": sort_x, **scatter_plot},
                "statistics": point_statistics,
                "ledger_elements": points,
            }
        )
        return prepared

    if kind == "bar":
        category = _group(_required(figure, "category", f"figures.{figure_id}"), f"figures.{figure_id}.category")
        assert category is not None
        value = _axis(_required(figure, "value", f"figures.{figure_id}"), f"figures.{figure_id}.value", require_stat=True)
        if value["scale"] != "linear":
            raise VizError("SCALE_INVALID", f"Bar value scale is fixed to linear for {figure_id}; a zero baseline is required")
        stat = value["stat"]
        if stat not in {"mean", "count"}:
            raise VizError("STAT_INVALID", f"Bar figure {figure_id} supports only mean and count")
        error = _require_mapping(_required(figure, "error", f"figures.{figure_id}"), f"figures.{figure_id}.error")
        error_kind = error.get("kind")
        if error_kind not in {"sd", "se", "none"}:
            raise VizError("ERROR_KIND", f"Bar figure {figure_id} error.kind must be sd, se or none")
        if stat == "count" and error_kind != "none":
            raise VizError("ERROR_KIND", f"Count bar figure {figure_id} requires error.kind='none'")
        ddof = error.get("ddof", 1)
        if isinstance(ddof, bool) or not isinstance(ddof, int) or ddof < 0:
            raise VizError("ERROR_KIND", f"Bar figure {figure_id} error.ddof must be a nonnegative integer")
        show_n = figure.get("show_n", True)
        if not isinstance(show_n, bool):
            raise VizError("SPEC_FIELD", f"figures.{figure_id}.show_n must be boolean")
        filtered, category_exclusions = _exclude_categorical(filtered, [category["column"]], figure_id, allow_exclude)
        if stat == "mean":
            valid, numeric, invalid_exclusions = _quantitative_rows(filtered, [value["column"]], figure_id, allow_exclude)
        else:
            # COUNT counts nonmissing values; unlike MEAN it also applies to a
            # categorical value column and never coerces that column to numeric.
            valid, invalid_exclusions = _exclude_categorical(filtered, [value["column"]], figure_id, allow_exclude)
            numeric = {}
        category_labels = _category_labels(valid, category["column"])
        categories = _ordered_categories(
            _group_names(valid, category, category_labels),
            category,
            figure_id,
            "category",
        )
        if not categories:
            raise VizError("NO_DATA", f"Bar figure {figure_id} has no valid groups")
        _validate_category_budget(figure_id, prepared["export"], categories, "bar categories")
        bars: list[dict[str, Any]] = []
        for index, name in enumerate(categories):
            members = [row for row in valid if _group_name(row, category, category_labels) == name]
            member_values = [numeric[row.row_id][value["column"]] for row in members] if stat == "mean" else []
            n = len(members)
            aggregate = float(math.fsum(member_values) / n) if stat == "mean" else n
            sd: float | None = None
            se: float | None = None
            if stat == "mean" and n > ddof:
                # Shift by the first finite observation before summing squared
                # deviations.  Unlike np.std, this does not subtract an already
                # rounded mean from large-offset, small-variance samples.
                finite_values = [float(value) for value in member_values if math.isfinite(value)]
                center = finite_values[0]
                deviation_sum = math.fsum(value - center for value in finite_values)
                deviation_sumsq = math.fsum((value - center) ** 2 for value in finite_values)
                # variance = (sumsq - sum*sum/n) / (n-ddof).  Evaluate the
                # algebraically identical common-denominator form so the
                # quotient rounding in sum*sum/n cannot move SD/SE by an ulp.
                variance_numerator = deviation_sumsq * n - deviation_sum * deviation_sum
                variance_denominator = n * (n - ddof)
                if variance_numerator < 0.0:
                    # Cauchy makes the exact numerator nonnegative.  Clamp only
                    # a few ulps of subtraction roundoff, never a material
                    # negative value that would indicate a numerical failure.
                    roundoff_bound = 8.0 * math.ulp(max(deviation_sumsq * n, deviation_sum * deviation_sum))
                    if variance_numerator < -roundoff_bound:
                        raise VizError("STAT_NUMERIC", f"Bar group {name!r} in {figure_id} has an invalid negative variance numerator")
                    variance_numerator = 0.0
                sd = math.sqrt(variance_numerator / variance_denominator)
                se = float(sd / math.sqrt(n))
            if stat == "mean" and error_kind in {"sd", "se"} and sd is None:
                raise VizError("SAMPLE_TOO_SMALL", f"Bar group {name!r} in {figure_id} has n={n}; ddof={ddof} error is undefined")
            selected_error = sd if error_kind == "sd" else se if error_kind == "se" else None
            bars.append(
                {
                    "element_id": f"bar-{index + 1:06d}",
                    "element_type": "mean_bar" if stat == "mean" else "count_bar",
                    "category": name,
                    "x": float(index),
                    "n": n,
                    "aggregate": aggregate,
                    "stat": stat,
                    "sd": sd,
                    "se": se,
                    "error_kind": error_kind,
                    "error_ddof": ddof if stat == "mean" else None,
                    "error": selected_error,
                    "error_low": aggregate - selected_error if selected_error is not None else None,
                    "error_high": aggregate + selected_error if selected_error is not None else None,
                    "baseline": 0.0,
                    "show_n": show_n,
                    "n_label": f"n={n}" if show_n else None,
                    "n_label_position": (
                        "not_shown" if not show_n
                        else ("below_error_low" if aggregate < 0 else "above_error_high") if error_kind != "none"
                        else ("below_bar_end" if aggregate < 0 else "above_bar_end")
                    ),
                    "source_row_ids": [row.row_id for row in members],
                }
            )
        bar_error = {"kind": error_kind, "ddof": ddof}
        layout = _bar_visual_layout(bars, bar_error, show_n)
        prepared.update(
            {
                "category": category,
                "value": value,
                "error": bar_error,
                "show_n": show_n,
                "styles": {},
                "excluded_invalid": category_exclusions + invalid_exclusions,
                "plot_data": {"bars": bars, "baseline": 0.0, **layout},
                "statistics": {
                    "stat": stat,
                    "error_kind": error_kind,
                    "error_ddof": ddof,
                    "show_n": show_n,
                    "n_label_position": layout["n_label_position"],
                    "groups": bars,
                },
                "ledger_elements": bars,
            }
        )
        return prepared

    if kind == "histogram":
        if figure.get("group") is not None:
            raise VizError("GROUP_UNSUPPORTED", f"Histogram {figure_id} does not support overlapping groups; create separate figures")
        value = _axis(_required(figure, "value", f"figures.{figure_id}"), f"figures.{figure_id}.value")
        if value["scale"] != "linear":
            raise VizError("SCALE_INVALID", f"Histogram {figure_id} does not declare a log value scale; use explicit edges and linear counts/density")
        bins_spec = _required(figure, "bins", f"figures.{figure_id}")
        valid, numeric, invalid_exclusions = _quantitative_rows(filtered, [value["column"]], figure_id, allow_exclude)
        if not valid:
            raise VizError("NO_DATA", f"Histogram {figure_id} has no valid values")
        vals = np.asarray([numeric[row.row_id][value["column"]] for row in valid], dtype=float)
        if isinstance(bins_spec, bool):
            raise VizError("BINS_INVALID", f"Histogram {figure_id} bins must be a positive integer or explicit edges")
        if isinstance(bins_spec, int):
            if bins_spec <= 0:
                raise VizError("BINS_INVALID", f"Histogram {figure_id} bins must be positive")
            counts, edges_array = np.histogram(vals, bins=bins_spec, density=False)
            edges = [float(item) for item in edges_array]
        elif isinstance(bins_spec, list) and len(bins_spec) >= 2:
            try:
                edges = [_numeric(item) for item in bins_spec]
            except ValueError as exc:
                raise VizError("BINS_INVALID", f"Histogram {figure_id} edges must be finite numbers") from exc
            if any(not edges[i] < edges[i + 1] for i in range(len(edges) - 1)):
                raise VizError("BINS_INVALID", f"Histogram {figure_id} edges must be strictly increasing")
            outside = [row for row in valid if numeric[row.row_id][value["column"]] < edges[0] or numeric[row.row_id][value["column"]] > edges[-1]]
            if outside:
                examples = [{"column": value["column"], "raw_value": _raw(outside[0].values.get(value["column"])), "reason": "outside explicit histogram edges"}]
                exclusion = {"source_row_id": outside[0].row_id, "invalid_values": examples}
                if not allow_exclude:
                    raise _invalid_error(figure_id, exclusion)
                outside_ids = {row.row_id for row in outside}
                for row in outside:
                    invalid_exclusions.append({"source_row_id": row.row_id, "file_line": row.file_line, "reason": "outside explicit histogram edges", "invalid_values": [{"column": value["column"], "raw_value": _raw(row.values.get(value["column"])), "reason": "outside explicit histogram edges"}]})
                valid = [row for row in valid if row.row_id not in outside_ids]
                vals = np.asarray([numeric[row.row_id][value["column"]] for row in valid], dtype=float)
                if not valid:
                    raise VizError("NO_DATA", f"Histogram {figure_id} has no values inside its explicit edges")
            counts, _ = np.histogram(vals, bins=np.asarray(edges), density=False)
        else:
            raise VizError("BINS_INVALID", f"Histogram {figure_id} bins must be a positive integer or at least two explicit edges")
        density = figure.get("density", False)
        if not isinstance(density, bool):
            raise VizError("SPEC_FIELD", f"figures.{figure_id}.density must be boolean")
        widths = np.diff(np.asarray(edges, dtype=float))
        n_total = int(vals.size)
        heights = counts.astype(float) / (n_total * widths) if density else counts.astype(float)
        bins: list[dict[str, Any]] = []
        for index, (count, height) in enumerate(zip(counts, heights)):
            left, right = edges[index], edges[index + 1]
            members = [
                row
                for row in valid
                if numeric[row.row_id][value["column"]] >= left
                and (numeric[row.row_id][value["column"]] < right or (index == len(counts) - 1 and numeric[row.row_id][value["column"]] == right))
            ]
            bins.append(
                {
                    "element_id": f"bin-{index + 1:06d}",
                    "element_type": "histogram_bin",
                    "left": left,
                    "right": right,
                    "width": right - left,
                    "count": int(count),
                    "height": float(height),
                    "density": density,
                    "source_row_ids": [row.row_id for row in members],
                    "members": [{"source_row_id": row.row_id, "raw_value": _raw(row.values.get(value["column"])), "plotted_value": numeric[row.row_id][value["column"]]} for row in members],
                }
            )
        if sum(item["count"] for item in bins) != n_total:
            raise VizError("INTERNAL_STAT", f"Histogram {figure_id} bin membership does not sum to n")
        equal_width_bins = all(
            math.isclose(float(item), float(widths[0]), rel_tol=1e-12, abs_tol=0.0)
            for item in widths
        )
        histogram_statistics: dict[str, Any] = {
            "n": n_total,
            "density": density,
            "bin_count": len(bins),
            "equal_width_bins": equal_width_bins,
            "bins": bins,
        }
        histogram_statistics["subtitle"] = (
            f"n={histogram_statistics['n']}; {histogram_statistics['bin_count']} "
            f"{'equal-width ' if histogram_statistics['equal_width_bins'] else ''}bins; "
            f"{'density' if histogram_statistics['density'] else 'counts'}"
        )
        prepared.update(
            {
                "value": value,
                "density": density,
                "styles": {},
                "excluded_invalid": invalid_exclusions,
                "plot_data": {
                    "bins": bins,
                    "density": density,
                    "equal_width_bins": equal_width_bins,
                    "subtitle": histogram_statistics["subtitle"],
                },
                "statistics": histogram_statistics,
                "ledger_elements": bins,
            }
        )
        return prepared

    if kind == "boxplot":
        value = _axis(_required(figure, "value", f"figures.{figure_id}"), f"figures.{figure_id}.value")
        if value["scale"] != "linear":
            raise VizError("SCALE_INVALID", f"Boxplot {figure_id} does not support an undeclared log value mapping")
        group = _group(figure.get("group"), f"figures.{figure_id}.group")
        filtered, category_exclusions = _exclude_categorical(filtered, [group["column"]] if group else [], figure_id, allow_exclude)
        valid, numeric, invalid_exclusions = _quantitative_rows(filtered, [value["column"]], figure_id, allow_exclude)
        if not valid:
            raise VizError("NO_DATA", f"Boxplot {figure_id} has no valid observations; refusing an empty visualization")
        method = figure.get("percentile_method", "linear")
        if not isinstance(method, str) or not method:
            raise VizError("PERCENTILE_METHOD", f"Boxplot {figure_id} percentile_method must be a nonempty string")
        whisker = _finite_number(figure.get("whisker_iqr_multiplier", 1.5), f"figures.{figure_id}.whisker_iqr_multiplier", 0)
        group_labels = _category_labels(valid, group["column"]) if group else None
        names = _ordered_categories(_group_names(valid, group, group_labels), group, figure_id, "group")
        if group:
            _validate_category_budget(prepared["figure_id"], prepared["export"], names, "group encoding")
        # Grouping state comes from the mapping, never from a user-representable
        # category string.  The legacy "__all__" key is confined to ungrouped data.
        grouped = group is not None
        styles = _style_mapping(
            names if grouped else [],
            preserve_order=bool(group and "order" in group),
        )
        if not grouped:
            styles = {"__all__": {"color": PALETTE[0], "marker": MARKERS[0], "linestyle": LINESTYLES[0]}}
        boxes: list[dict[str, Any]] = []
        elements: list[dict[str, Any]] = []
        for index, name in enumerate(names):
            members = [row for row in valid if _group_name(row, group, group_labels) == name]
            array = np.asarray([numeric[row.row_id][value["column"]] for row in members], dtype=float)
            if not array.size:
                raise VizError("NO_DATA", f"Boxplot group {name!r} in {figure_id} is empty")
            q1 = _percentile(array, 25, method)
            median = _percentile(array, 50, method)
            q3 = _percentile(array, 75, method)
            iqr = q3 - q1
            lower_fence = q1 - whisker * iqr
            upper_fence = q3 + whisker * iqr
            non_outliers = [row for row in members if lower_fence <= numeric[row.row_id][value["column"]] <= upper_fence]
            if not non_outliers:
                raise VizError("INTERNAL_STAT", f"Boxplot {figure_id} has no non-outlier whisker observations")
            whislo = min(numeric[row.row_id][value["column"]] for row in non_outliers)
            whishi = max(numeric[row.row_id][value["column"]] for row in non_outliers)
            non_outlier_row_ids = {row.row_id for row in non_outliers}
            outliers = [row for row in members if row.row_id not in non_outlier_row_ids]
            box = {
                "element_id": f"box-{index + 1:06d}",
                "element_type": "box_summary",
                "group": name if grouped else None,
                "x": float(index + 1),
                "n": int(array.size),
                "q1": q1,
                "median": median,
                "q3": q3,
                "iqr": iqr,
                "lower_fence": lower_fence,
                "upper_fence": upper_fence,
                "whisker_low": whislo,
                "whisker_high": whishi,
                "percentile_method": method,
                "whisker_iqr_multiplier": whisker,
                "source_row_ids": [row.row_id for row in members],
                "outlier_row_ids": [row.row_id for row in outliers],
                "outliers": [numeric[row.row_id][value["column"]] for row in outliers],
            }
            boxes.append(box)
            elements.append(box)
            for outlier_index, row in enumerate(outliers, start=1):
                elements.append(
                    {
                        "element_id": f"box-{index + 1:06d}-outlier-{outlier_index:06d}",
                        "element_type": "box_outlier",
                        "group": name if grouped else None,
                        "source_row_id": row.row_id,
                        "file_line": row.file_line,
                        "raw_value": _raw(row.values.get(value["column"])),
                        "plotted_x": float(index + 1),
                        "plotted_y": numeric[row.row_id][value["column"]],
                        "style": _encoding_json({name: styles[name]})[name],
                    }
                )
        if not boxes or not elements:
            raise VizError("NO_DATA", f"Boxplot {figure_id} produced no drawable box or outlier elements")
        boxplot_statistics: dict[str, Any] = {
            "percentile_method": method,
            "whisker_iqr_multiplier": whisker,
            "groups": boxes,
        }
        boxplot_statistics["subtitle"] = (
            f"Whiskers: {boxplot_statistics['whisker_iqr_multiplier']:g}×IQR observed extrema; n: "
            + ", ".join(f"{box['group'] or 'all'}={box['n']}" for box in boxplot_statistics["groups"])
        )
        prepared.update(
            {
                "value": value,
                "group": group,
                "percentile_method": method,
                "whisker_iqr_multiplier": whisker,
                "styles": styles,
                "excluded_invalid": category_exclusions + invalid_exclusions,
                "plot_data": {"boxes": boxes, "subtitle": boxplot_statistics["subtitle"]},
                "statistics": boxplot_statistics,
                "ledger_elements": elements,
            }
        )
        return prepared

    # heatmap
    variables_spec = _required(figure, "variables", f"figures.{figure_id}")
    if not isinstance(variables_spec, list) or len(variables_spec) < 2:
        raise VizError("VARIABLES_INVALID", f"Heatmap {figure_id} requires at least two variables")
    variables: list[dict[str, Any]] = []
    metadata = figure.get("variable_metadata", {})
    if not isinstance(metadata, dict):
        raise VizError("VARIABLES_INVALID", f"Heatmap {figure_id} variable_metadata must be an object")
    for index, item in enumerate(variables_spec):
        if isinstance(item, str):
            meta = metadata.get(item, {})
            if not isinstance(meta, dict):
                raise VizError("VARIABLES_INVALID", f"Heatmap variable metadata for {item} must be an object")
            variables.append({"column": item, "label": str(meta.get("label", item)), "unit": str(meta.get("unit", ""))})
        else:
            variable = _require_mapping(item, f"figures.{figure_id}.variables[{index}]")
            column = _column(variable, f"figures.{figure_id}.variables[{index}]")
            variables.append({"column": column, "label": _nonempty_string(variable.get("label", column), "variable.label"), "unit": str(variable.get("unit", ""))})
    columns = [item["column"] for item in variables]
    if len(set(columns)) != len(columns):
        raise VizError("VARIABLES_INVALID", f"Heatmap {figure_id} variables must be unique")
    # Invalid entries remain as NaN only with explicit case authorization, so
    # each pair can use its own complete observations and exact n.
    _, numeric, invalid_exclusions = _quantitative_rows(filtered, columns, figure_id, allow_exclude)
    if allow_exclude:
        numeric = {}
        for row in filtered:
            numeric[row.row_id] = {}
            for column in columns:
                try:
                    numeric[row.row_id][column] = _numeric(row.values.get(column))
                except ValueError:
                    numeric[row.row_id][column] = float("nan")
        valid = filtered
    else:
        valid = filtered
    if not valid:
        raise VizError("NO_DATA", f"Heatmap {figure_id} has no rows")
    for column in columns:
        array = np.asarray([numeric[row.row_id][column] for row in valid], dtype=float)
        finite = array[np.isfinite(array)]
        if finite.size < 2:
            raise VizError("SAMPLE_TOO_SMALL", f"Heatmap variable {column!r} has fewer than two valid observations")
        if np.all(finite == finite[0]):
            raise VizError("CONSTANT_COLUMN", f"Heatmap variable {column!r} is constant; Pearson r is undefined")
    show_n = figure.get("show_n", False)
    if not isinstance(show_n, bool):
        raise VizError("SPEC_FIELD", f"figures.{figure_id}.show_n must be boolean")
    cells: list[dict[str, Any]] = []
    matrix = np.empty((len(columns), len(columns)), dtype=float)
    for i, left in enumerate(columns):
        for j, right in enumerate(columns):
            pair_rows = [row for row in valid if math.isfinite(numeric[row.row_id][left]) and math.isfinite(numeric[row.row_id][right])]
            pair_row_ids = {row.row_id for row in pair_rows}
            n = len(pair_rows)
            if n < 2:
                raise VizError("SAMPLE_TOO_SMALL", f"Heatmap pair {left!r}/{right!r} has fewer than two paired rows")
            x_array = np.asarray([numeric[row.row_id][left] for row in pair_rows], dtype=float)
            y_array = np.asarray([numeric[row.row_id][right] for row in pair_rows], dtype=float)
            if not np.all(np.isfinite(x_array)) or not np.all(np.isfinite(y_array)):
                raise VizError("NUMERIC_INVALID", f"Heatmap pair {left!r}/{right!r} contains non-finite values after pairwise completion")
            # Scale before centering: centering raw values near 1e308 can
            # overflow even though the dimensionless Pearson coefficient is
            # perfectly well conditioned after this exact scale transformation.
            x_scale = float(np.max(np.abs(x_array)))
            y_scale = float(np.max(np.abs(y_array)))
            if not math.isfinite(x_scale) or not math.isfinite(y_scale) or x_scale == 0 or y_scale == 0:
                raise VizError("CONSTANT_COLUMN", f"Heatmap pair {left!r}/{right!r} has a zero or invalid scale")
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                x_scaled = x_array / x_scale
                y_scaled = y_array / y_scale
                x_centered = x_scaled - np.mean(x_scaled)
                y_centered = y_scaled - np.mean(y_scaled)
                x_ss = float(np.dot(x_centered, x_centered))
                y_ss = float(np.dot(y_centered, y_centered))
                cross = float(np.dot(x_centered, y_centered))
            if not all(math.isfinite(value) for value in (x_ss, y_ss, cross)) or not np.all(np.isfinite(x_centered)) or not np.all(np.isfinite(y_centered)):
                raise VizError("NUMERIC_OVERFLOW", f"Heatmap pair {left!r}/{right!r} produced non-finite scaled Pearson intermediates")
            denominator = math.sqrt(x_ss) * math.sqrt(y_ss)
            if denominator <= 0 or not math.isfinite(denominator):
                raise VizError("CONSTANT_COLUMN", f"Heatmap pair {left!r}/{right!r} is constant after pairwise completion")
            r = cross / denominator
            if not math.isfinite(r):
                raise VizError("NUMERIC_INVALID", f"Heatmap pair {left!r}/{right!r} produced a non-finite Pearson coefficient")
            rounding_tolerance = 16 * float(np.finfo(float).eps) * max(1, n)
            if abs(r) > 1.0 + rounding_tolerance:
                raise VizError("NUMERIC_INVALID", f"Heatmap pair {left!r}/{right!r} produced |r| > 1 beyond floating-point rounding tolerance")
            # Only a demonstrated tiny floating-point overshoot may be clamped.
            r = max(-1.0, min(1.0, r))
            if i == j:
                r = 1.0  # exact mathematical diagonal after constant/n checks
            matrix[i, j] = r
            cells.append(
                {
                    "element_id": f"cell-{i + 1:02d}-{j + 1:02d}",
                    "element_type": "pearson_cell",
                    "row": i,
                    "column": j,
                    "x_variable": right,
                    "y_variable": left,
                    "r": r,
                    "n": n,
                    "source_row_ids": [row.row_id for row in pair_rows],
                    "pairwise_excluded_row_ids": [row.row_id for row in valid if row.row_id not in pair_row_ids],
                    "color_scale_min": -1.0,
                    "color_scale_max": 1.0,
                    **_heatmap_annotation_style(r),
                }
            )
    heatmap_statistics: dict[str, Any] = {
        "method": "Pearson product-moment correlation",
        "pairwise_complete": True,
        "cmap": HEATMAP_CMAP_NAME,
        "annotation_contrast_method": "sRGB relative luminance; select the larger of black/white contrast for each actual cividis cell",
        "min_contrast_ratio": min(cell["contrast_ratio"] for cell in cells),
        "cells": cells,
    }
    heatmap_statistics["subtitle"] = "r=Pearson correlation" + ("; n=pairwise-complete rows" if show_n else "")
    prepared.update(
        {
            "variables": variables,
            "show_n": show_n,
            "styles": {},
            "excluded_invalid": invalid_exclusions,
            "plot_data": {
                "variables": variables,
                "cells": cells,
                "matrix": matrix.tolist(),
                "show_n": show_n,
                "cmap": HEATMAP_CMAP_NAME,
                "min_contrast_ratio": heatmap_statistics["min_contrast_ratio"],
                "subtitle": heatmap_statistics["subtitle"],
            },
            "statistics": heatmap_statistics,
            "ledger_elements": cells,
        }
    )
    return prepared


def prepare_all(spec: dict[str, Any], tables: dict[str, Table]) -> list[dict[str, Any]]:
    figures = _required(spec, "figures", "spec")
    if not isinstance(figures, list) or not figures:
        raise VizError("MISSING_FIELD", "spec.figures must be a nonempty array")
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw_figure in enumerate(figures):
        figure = _require_mapping(raw_figure, f"figures[{index}]")
        source_id = figure.get("source")
        if source_id not in tables:
            raise VizError("SOURCE_REFERENCE", f"Figure at index {index} references an undeclared source: {source_id!r}")
        prepared = prepare_figure(figure, index, tables[source_id])
        if prepared["figure_id"] in seen:
            raise VizError("FIGURE_ID", f"Duplicate figure_id: {prepared['figure_id']}")
        seen.add(prepared["figure_id"])
        result.append(prepared)
    return result


# ---------------------------------------------------------------------------
# Captions, ledgers and rendering


def _filter_text(filters: list[dict[str, Any]]) -> str:
    if not filters:
        return "None; no implicit sampling, top-N, deduplication or outlier deletion was applied."
    return "; ".join(f"`{item['column']} {item['op']} {json.dumps(item['value'], ensure_ascii=False)}`" for item in filters)


def _invalid_text(exclusions: list[dict[str, Any]]) -> str:
    if not exclusions:
        return "No required-value observations were excluded."
    parts = []
    for item in exclusions:
        reasons = ", ".join(f"{value['column']}: {value['reason']}" for value in item.get("invalid_values", []))
        parts.append(f"{item['source_row_id']} ({reasons})")
    return f"Authorized exclusion of {len(exclusions)} row(s): " + "; ".join(parts)


def caption_for(prepared: dict[str, Any]) -> str:
    kind = prepared["kind"]
    invalid_description = _invalid_text(prepared["excluded_invalid"])
    if kind == "heatmap" and prepared["excluded_invalid"]:
        invalid_description = invalid_description.replace("Authorized exclusion of", "Authorized pairwise exclusion of invalid entries on", 1)
    lines = [f"# {prepared['title']}", "", prepared["caption"], "", f"- **Source:** `{prepared['source']}`.", f"- **Explicit filters:** {_filter_text(prepared['filters'])}", f"- **Invalid/missing/non-finite handling:** {invalid_description}"]
    if kind in {"scatter", "line"}:
        lines.append(f"- **Axes:** x = {_axis_label(prepared['x'])} ({prepared['x']['scale']}); y = {_axis_label(prepared['y'])} ({prepared['y']['scale']}).")
        lines.append(f"- **Observations:** {prepared['statistics']['point_count']} plotted vertices; every vertex is listed with its source row ID in `evidence/visual-ledger.json`.")
        if kind == "scatter":
            stats = prepared["statistics"]
            lines.append(
                f"- **Exact coordinate coincidence:** {stats['point_count']} rows occupy {stats['unique_xy_count']} unique `(x,y)` coordinates; "
                f"{stats['coincident_extra_rows']} coincident extra rows involve {stats['coincident_rows_involved']} rows at "
                f"{stats['coincident_xy_count']} repeated site(s), with at most {stats['max_coincident_n']} rows at one site. "
                "Transparency can reveal density but cannot make every exactly coincident observation separately visible."
            )
            lines.append(
                f"- **Within/across groups:** Within groups, {stats['within_group_unique_xy_count']} unique `(group,x,y)` combinations and "
                f"{stats['within_group_coincident_extra_rows']} extra repeated rows; across groups, "
                f"{stats['cross_group_coincident_xy_count']} shared coordinate site(s), {stats['cross_group_coincident_rows_involved']} involved rows, "
                f"{stats['cross_group_coincident_extra_rows']} extra row(s) beyond one per distinct group per shared site, "
                f"{stats['cross_group_coincident_group_pair_sites']} group-pair site(s), and {stats['cross_group_coincident_point_pairs']} cross-group row pair(s). "
                f"Scatter alpha={stats['alpha']:.2f}; no jitter, sampling, deduplication or coordinate changes were applied."
            )
            if prepared["plot_data"]["subtitle"]:
                lines.append(f"- **Title note:** {prepared['plot_data']['subtitle']}.")
        if prepared["group"]:
            lines.append(f"- **Groups:** `{prepared['group']['column']}`; both color and marker shape encode groups" + (", with distinct line styles for lines." if kind == "line" else "."))
        if kind == "line":
            lines.append(f"- **Connection order:** {'explicitly sorted by x' if prepared['sort_x'] else 'source/query row order; sort_x=false'}; no undisclosed missing-observation bridging or interpolation is applied.")
    elif kind == "bar":
        error_kind = prepared["error"]["kind"]
        ddof = prepared["error"]["ddof"]
        if error_kind == "sd":
            error_text = f"SD error bars (sample standard deviation with ddof={ddof})"
        elif error_kind == "se":
            error_text = f"SE error bars (SE = SD / sqrt(n), where SD is the standard deviation with ddof={ddof})"
        else:
            error_text = "no error bars (error.kind=none)"
        lines.append(f"- **Statistic:** {prepared['statistics']['stat']} by `{prepared['category']['column']}`; {error_text}. Bars start at a zero baseline.")
        if prepared["show_n"]:
            if error_kind == "none":
                n_text = "Each bar prints its exact integer sample size as `n=<integer>` beyond the bar end: above for nonnegative bars and below for negative bars."
            else:
                n_text = "Each bar prints its exact integer sample size as `n=<integer>` outside the error range: above the upper end for nonnegative bars and below the lower end for negative bars."
        else:
            n_text = "No sample-size labels are drawn on the bars (show_n=false); exact integer n values remain in the group values below, statistics and visual ledger."
        lines.append(f"- **Sample-size labels:** {n_text}")
        lines.append(f"- **Title note:** {prepared['plot_data']['subtitle']}.")
        lines.append("- **Group values:** " + "; ".join(f"{bar['category']}: n={bar['n']}, aggregate={bar['aggregate']:.8g}, SD={bar['sd'] if bar['sd'] is not None else 'not defined'}, SE={bar['se'] if bar['se'] is not None else 'not defined'}" for bar in prepared["plot_data"]["bars"]) + ".")
        lines.append("- **Inference:** No p-values or significance marks were computed or added.")
    elif kind == "histogram":
        lines.append(f"- **Distribution:** n={prepared['statistics']['n']}; {prepared['statistics']['bin_count']} bins; heights are {'probability density (bin count / (n × bin width))' if prepared['density'] else 'counts (density=false)'}.")
        lines.append(f"- **Title note:** {prepared['statistics']['subtitle']}.")
        lines.append("- **Bin membership:** Every edge, count/height and contributing source row ID is stored in `evidence/visual-ledger.json`; the rightmost edge is included in the final bin.")
    elif kind == "boxplot":
        lines.append(f"- **Summary:** Boxes show Q1/median/Q3 using the declared `{prepared['percentile_method']}` percentile method; whiskers are observed extrema within Q1 − {prepared['whisker_iqr_multiplier']}×IQR and Q3 + {prepared['whisker_iqr_multiplier']}×IQR; points beyond are outliers.")
        lines.append(f"- **Title note:** {prepared['statistics']['subtitle']}.")
        lines.append("- **Group values:** " + "; ".join(f"{box['group'] or 'all'}: n={box['n']}, Q1={box['q1']:.8g}, median={box['median']:.8g}, Q3={box['q3']:.8g}, whiskers=[{box['whisker_low']:.8g}, {box['whisker_high']:.8g}]" for box in prepared["plot_data"]["boxes"]) + ".")
        lines.append("- **Interpretation:** A boxplot summarizes a distribution; it is not an SD/SE error bar or a confidence interval.")
    elif kind == "heatmap":
        lines.append("- **Statistic:** Pearson product-moment correlation on pairwise-complete observations; color is fixed to r ∈ [-1, 1]. Exact n for every cell is recorded in the statistics and visual ledger" + (" and printed beside r." if prepared["show_n"] else "."))
        lines.append(f"- **Title note:** {prepared['statistics']['subtitle']}.")
        lines.append(
            "- **Annotation contrast:** Each cell selects black or white text by the larger sRGB relative-luminance contrast against its actual "
            f"{prepared['statistics']['cmap']} background; minimum selected contrast={prepared['statistics']['min_contrast_ratio']:.6g}:1. "
            "Per-cell background/text colors and both candidate ratios are recorded; this is not a complete WCAG or final-size legibility certification."
        )
        lines.append(
            "- **Axis-label key:** "
            + "; ".join(
                f"{_axis_label(variable)} = `{variable['column']}`" for variable in prepared["variables"]
            )
            + ". This declared key remains in the caption rather than an additional in-figure line to avoid overcrowding; any fuller abbreviations supplied in the case caption are preserved above."
        )
        lines.append("- **Pairs:** " + "; ".join(f"{cell['y_variable']}–{cell['x_variable']}: r={cell['r']:.8g}, n={cell['n']}" for cell in prepared["plot_data"]["cells"] if cell["row"] <= cell["column"]) + ".")
    lines.extend(["", "The ledger supports recomputation of visual encodings; it does not by itself certify experimental validity, causality, complete accessibility, or compliance with an unspecified journal.", ""])
    return "\n".join(lines)


def _effective_mapping(item: dict[str, Any]) -> dict[str, Any]:
    mapping_keys = (
        "x", "y", "group", "category", "value", "error", "sort_x", "x_type",
        "categories", "density", "percentile_method", "whisker_iqr_multiplier",
        "variables", "show_n",
    )
    return {key: copy.deepcopy(item[key]) for key in mapping_keys if key in item}


def public_ledger(prepared: list[dict[str, Any]], case_id: str) -> dict[str, Any]:
    return {
        "schema_version": "scientific-visual-ledger/v1",
        "case_id": case_id,
        "figures": [
            {
                "figure_id": item["figure_id"],
                "kind": item["kind"],
                "source": item["source"],
                "mapping": _effective_mapping(item),
                "filters": item["filters"],
                "filter_exclusions": item["filter_exclusions"],
                "excluded_invalid": item["excluded_invalid"],
                "encoding": _encoding_json(item["styles"]),
                "subtitle": item["plot_data"].get("subtitle"),
                **({
                    "alpha": item["plot_data"]["alpha"],
                    "coincidence": item["plot_data"]["coincidence"],
                } if item["kind"] == "scatter" else {}),
                "elements": item["ledger_elements"],
            }
            for item in prepared
        ],
    }


def _set_axes(ax: Any, prepared: dict[str, Any]) -> None:
    if prepared["kind"] in {"scatter", "line"}:
        ax.set_xlabel(_axis_label(prepared["x"]))
        ax.set_ylabel(_axis_label(prepared["y"]))
        ax.set_xscale(prepared["x"]["scale"])
        ax.set_yscale(prepared["y"]["scale"])
        if prepared["x_type"] == "category":
            positions = [float(index) for index in range(len(prepared["categories"]))]
            ax.set_xticks(positions, prepared["categories"])
        elif prepared["x_type"] == "temporal":
            locator = mdates.AutoDateLocator()
            ax.xaxis.set_major_locator(locator)
            ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    elif prepared["kind"] == "bar":
        ax.set_xlabel(prepared["category"]["label"])
        ax.set_ylabel(_axis_label(prepared["value"]))
    elif prepared["kind"] in {"histogram", "boxplot"}:
        ax.set_ylabel("Density" if prepared["kind"] == "histogram" and prepared["density"] else "Count" if prepared["kind"] == "histogram" else _axis_label(prepared["value"]))
        if prepared["kind"] == "histogram":
            ax.set_xlabel(_axis_label(prepared["value"]))
        else:
            ax.set_xlabel(prepared["group"]["label"] if prepared["group"] else "")
    ax.grid(axis="y", color="#D9D9D9", linewidth=0.5, alpha=0.7)
    ax.set_axisbelow(True)


_LEGEND_LOCATIONS = ("upper left", "upper right", "lower left", "lower right")
_LAYOUT_MAX_ITERATIONS = 12


def _bbox_extents(bbox: Any) -> list[float]:
    return [float(value) for value in bbox.extents]


def _padded_bbox(bbox: Any, padding: float) -> Any:
    return mtransforms.Bbox.from_extents(
        float(bbox.x0) - padding,
        float(bbox.y0) - padding,
        float(bbox.x1) + padding,
        float(bbox.y1) + padding,
    )


def _scatter_marker_bounds(collection: Any, clearance_px: float, dpi: float) -> list[Any]:
    """Return actual per-marker display bounds, not a collection-wide extent.

    PathCollection.get_window_extent() is intentionally not used: for the
    offset-based scatter collections used here it can be empty/invalid.  Its
    marker paths, scale matrices, and display-transformed offsets are reliable.
    """
    paths = collection.get_paths()
    matrices = collection.get_transforms()
    offsets = collection.get_offset_transform().transform(collection.get_offsets())
    linewidths = collection.get_linewidths()
    if not paths or len(matrices) == 0 or len(offsets) == 0:
        return []
    result = []
    for index, center in enumerate(offsets):
        if not all(math.isfinite(float(value)) for value in center):
            continue
        path = paths[index % len(paths)]
        transform = mtransforms.Affine2D(matrices[index % len(matrices)])
        local = path.get_extents(transform)
        linewidth = float(linewidths[index % len(linewidths)]) if len(linewidths) else 0.0
        padding = clearance_px + 0.5 + 0.5 * linewidth * dpi / 72.0
        marker = mtransforms.Bbox.from_extents(
            float(local.x0 + center[0]), float(local.y0 + center[1]),
            float(local.x1 + center[0]), float(local.y1 + center[1]),
        )
        result.append(_padded_bbox(marker, padding))
    return result


def _line_data_bounds(line: Any, clearance_px: float, dpi: float) -> tuple[list[Any], list[Any]]:
    """Measure line-vertex marker bounds and individual line-segment bounds."""
    data = np.asarray(line.get_xydata(), dtype=float)
    if data.ndim != 2 or data.shape[1] != 2 or len(data) == 0:
        return [], []
    display = line.get_transform().transform(data)
    finite = np.all(np.isfinite(display), axis=1)
    marker_style = mmarkers.MarkerStyle(line.get_marker())
    marker_transform = marker_style.get_transform() + mtransforms.Affine2D().scale(
        float(line.get_markersize()) * dpi / 72.0
    )
    local = marker_style.get_path().get_extents(marker_transform)
    edge_width = line.get_markeredgewidth()
    edge_width = 0.0 if edge_width is None else float(edge_width)
    marker_padding = clearance_px + 0.5 + 0.5 * edge_width * dpi / 72.0
    marker_bounds = []
    for center in display[finite]:
        marker = mtransforms.Bbox.from_extents(
            float(local.x0 + center[0]), float(local.y0 + center[1]),
            float(local.x1 + center[0]), float(local.y1 + center[1]),
        )
        marker_bounds.append(_padded_bbox(marker, marker_padding))

    segment_bounds = []
    segment_padding = clearance_px + 0.5 + 0.5 * float(line.get_linewidth()) * dpi / 72.0
    for start, end in zip(display[:-1], display[1:]):
        if not np.all(np.isfinite(start)) or not np.all(np.isfinite(end)):
            continue
        segment = mtransforms.Bbox.from_extents(
            float(min(start[0], end[0])), float(min(start[1], end[1])),
            float(max(start[0], end[0])), float(max(start[1], end[1])),
        )
        segment_bounds.append(_padded_bbox(segment, segment_padding))
    return marker_bounds, segment_bounds


def _intersection_area(left: Any, right: Any) -> float:
    width = max(0.0, min(float(left.x1), float(right.x1)) - max(float(left.x0), float(right.x0)))
    height = max(0.0, min(float(left.y1), float(right.y1)) - max(float(left.y0), float(right.y0)))
    return width * height


def _legend_collision_score(legend_bbox: Any, markers: list[Any], segments: list[Any]) -> dict[str, Any]:
    marker_areas = [_intersection_area(legend_bbox, marker) for marker in markers]
    segment_areas = [_intersection_area(legend_bbox, segment) for segment in segments]
    marker_count = sum(area > 0 for area in marker_areas)
    segment_count = sum(area > 0 for area in segment_areas)
    return {
        "collision_count": marker_count + segment_count,
        "marker_collision_count": marker_count,
        "line_segment_collision_count": segment_count,
        "collision_area_px2": float(sum(marker_areas) + sum(segment_areas)),
    }


def _place_group_legend(
    fig: Any,
    ax: Any,
    prepared: dict[str, Any],
    data_artists: list[Any],
) -> tuple[Any, dict[str, Any]]:
    """Use a collision-free corner, or a measured outside-axes fallback.

    Unlike V2, a least-colliding inside corner is not accepted when every
    corner intersects data.  The two outside alternatives participate in
    constrained layout and are checked against both data and canvas bounds.
    """
    # A preceding outside fallback changes the axes rectangle.  Remove it
    # before collecting a new, internally consistent set of measurements.
    previous = ax.get_legend()
    if previous is not None:
        previous.remove()
    active = getattr(fig, "_layout_lab_active_legend", None)
    if active is not None:
        active.remove()
        fig._layout_lab_active_legend = None
    fig.canvas.draw()
    clearance_px = max(
        1.0,
        float(prepared["export"]["min_font_pt"]) * float(fig.dpi) / 72.0 * 0.75,
    )

    def data_bounds() -> tuple[list[Any], list[Any]]:
        markers: list[Any] = []
        segments: list[Any] = []
        for artist in data_artists:
            if prepared["kind"] == "scatter":
                markers.extend(_scatter_marker_bounds(artist, clearance_px, float(fig.dpi)))
            else:
                artist_markers, artist_segments = _line_data_bounds(artist, clearance_px, float(fig.dpi))
                markers.extend(artist_markers)
                segments.extend(artist_segments)
        return markers, segments

    # Matplotlib's automatic discovery silently drops labels beginning with
    # "_".  Preserve the historical path for ordinary labels, but bind explicit
    # artists/labels when a legal category (including "__all__") needs it.
    artist_labels = [str(artist.get_label()) for artist in data_artists]
    explicit_labels = any(label.startswith("_") for label in artist_labels)

    def make_legend(location: str) -> Any:
        if location.startswith("outside "):
            if explicit_labels:
                handles, labels = data_artists, artist_labels
            else:
                handles, labels = ax.get_legend_handles_labels()
            return fig.legend(handles=handles, labels=labels, title=prepared["group"]["label"], frameon=False, loc=location)
        if explicit_labels:
            return ax.legend(handles=data_artists, labels=artist_labels, title=prepared["group"]["label"], frameon=False, loc=location)
        return ax.legend(title=prepared["group"]["label"], frameon=False, loc=location)

    markers, segments = data_bounds()
    candidates = []
    for location in _LEGEND_LOCATIONS:
        legend = make_legend(location)
        legend.set_in_layout(False)
        fig.canvas.draw()
        legend_bbox = legend.get_window_extent(fig.canvas.get_renderer())
        score = _legend_collision_score(legend_bbox, markers, segments)
        candidates.append({"location": location, "legend_bbox_display_px": _bbox_extents(legend_bbox), **score})
        legend.remove()

    selected_inside = min(
        enumerate(candidates),
        key=lambda item: (
            item[1]["collision_count"],
            item[1]["collision_area_px2"],
            item[0],
        ),
    )[1]
    selected = selected_inside
    outside_candidates: list[dict[str, Any]] = []
    fallback_used = selected_inside["collision_count"] > 0
    if fallback_used:
        for order, location in enumerate(("outside lower center", "outside center right")):
            legend = make_legend(location)
            # Outside legends must reserve space rather than being painted over
            # the data or beyond the fixed canvas.
            legend.set_in_layout(True)
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            legend_bbox = legend.get_window_extent(renderer)
            current_markers, current_segments = data_bounds()
            score = _legend_collision_score(legend_bbox, current_markers, current_segments)
            margin_px = max(1.0, float(fig.dpi) / 300.0)
            clipped = (
                float(legend_bbox.x0) < float(fig.bbox.x0) + margin_px
                or float(legend_bbox.y0) < float(fig.bbox.y0) + margin_px
                or float(legend_bbox.x1) > float(fig.bbox.x1) - margin_px
                or float(legend_bbox.y1) > float(fig.bbox.y1) - margin_px
            )
            axes_bbox = ax.bbox
            candidate = {
                "location": location,
                "order": order,
                "legend_bbox_display_px": _bbox_extents(legend_bbox),
                "axes_bbox_display_px": _bbox_extents(axes_bbox),
                "axes_area_px2": float(axes_bbox.width * axes_bbox.height),
                "legend_clipped": clipped,
                **score,
            }
            outside_candidates.append(candidate)
            legend.remove()
            viable = (
                not candidate["legend_clipped"]
                and candidate["collision_count"] == 0
                and candidate["axes_bbox_display_px"][2] - candidate["axes_bbox_display_px"][0] > 0.20 * fig.bbox.width
                and candidate["axes_bbox_display_px"][3] - candidate["axes_bbox_display_px"][1] > 0.20 * fig.bbox.height
            )
            if viable:
                selected = candidate
                break
        else:
            raise VizError(
                "LAYOUT_LEGEND_UNFITTABLE",
                f"Figure {prepared['figure_id']} has data collisions at all four inside corners and no collision-free outside legend fits the fixed canvas",
            )

    legend = make_legend(selected["location"])
    legend.set_in_layout(fallback_used)
    fig._layout_lab_active_legend = legend
    fig.canvas.draw()
    final_markers, final_segments = data_bounds()
    final_bbox = legend.get_window_extent(fig.canvas.get_renderer())
    final_score = _legend_collision_score(final_bbox, final_markers, final_segments)
    evidence = {
        "strategy": "collision-free measured corner when available; otherwise first viable measured outside bottom/right fallback in declared order",
        "selected_location": selected["location"],
        "selected_collision_count": final_score["collision_count"],
        "selected_collision_area_px2": final_score["collision_area_px2"],
        "marker_count": len(final_markers),
        "line_segment_count": len(final_segments),
        "data_clearance_px": clearance_px,
        "fallback_used": fallback_used,
        "fallback_reason": "all four inside corners intersect data" if fallback_used else None,
        "candidates": candidates,
        "outside_candidates": outside_candidates,
        "selected_legend_bbox_display_px": _bbox_extents(final_bbox),
        "selected_axes_bbox_display_px": _bbox_extents(ax.bbox),
    }
    if final_score["collision_count"]:
        raise VizError("LAYOUT_LEGEND_COLLISION", f"Figure {prepared['figure_id']} selected legend still intersects measured data")
    return legend, evidence


def _text_width_px(renderer: Any, artist: Any, value: str) -> float:
    """Measure unrotated text lines with the actual artist font properties."""
    if not value:
        return 0.0
    return max(
        float(renderer.get_text_width_height_descent(line or " ", artist.get_fontproperties(), False)[0])
        for line in value.split("\n")
    )


def _wrap_artist_to_width(fig: Any, artist: Any, max_width_px: float, role: str, value: str | None = None) -> dict[str, Any]:
    """Wrap without truncation, font reduction, or synthetic hyphen insertion."""
    original = artist.get_text() if value is None else str(value)
    if not math.isfinite(max_width_px) or max_width_px <= 1:
        raise VizError("LAYOUT_TEXT_WIDTH", f"No positive measured width is available for {role}")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()

    def width(text: str) -> float:
        return _text_width_px(renderer, artist, text)

    def split_token(token: str) -> tuple[list[str], str]:
        """Split only an individually over-wide token, preserving every character."""
        complete: list[str] = []
        remaining = token
        while remaining and width(remaining) > max_width_px:
            low, high = 1, len(remaining)
            while low < high:
                middle = (low + high + 1) // 2
                if width(remaining[:middle]) <= max_width_px:
                    low = middle
                else:
                    high = middle - 1
            if low == len(remaining):
                break
            complete.append(remaining[:low])
            remaining = remaining[low:]
        return complete, remaining

    wrapped_lines: list[str] = []
    for source_line in original.split("\n"):
        words = source_line.split()
        if not words:
            wrapped_lines.append("")
            continue
        current = ""
        for original_word in words:
            word = original_word
            if current and width(current + " " + word) <= max_width_px:
                current += " " + word
                continue
            if current:
                wrapped_lines.append(current)
                current = ""
            pieces, remainder = split_token(word)
            wrapped_lines.extend(pieces)
            current = remainder
        if current:
            wrapped_lines.append(current)
    wrapped = "\n".join(wrapped_lines)
    if "".join(wrapped.split()) != "".join(original.split()):
        raise VizError("LAYOUT_TEXT_CHANGED", f"Measured wrapping changed non-whitespace text for {role}")
    artist.set_text(wrapped)
    return {
        "role": role,
        "original_text": original,
        "wrapped_text": wrapped,
        "max_width_px": float(max_width_px),
        "line_count": len(wrapped_lines),
        "max_line_width_px": width(wrapped),
        "font_size_pt": float(artist.get_fontsize()),
        "changed": wrapped != original,
    }


def _apply_controlled_wrapping(
    fig: Any,
    ax: Any,
    prepared: dict[str, Any],
    force_heatmap: bool = False,
) -> list[dict[str, Any]]:
    """Wrap semantic text blocks independently using actual display widths."""
    is_heatmap = prepared["kind"] == "heatmap"
    if float(prepared["export"]["placement_width_in"]) > 4.0 and not (is_heatmap and force_heatmap):
        return []
    engine = fig.get_layout_engine()
    records: list[dict[str, Any]] = []
    original_xlabel = ax.xaxis.label.get_text()
    original_ylabel = ax.yaxis.label.get_text()
    original_heat_labels = [_axis_label(item) for item in prepared["variables"]] if prepared["kind"] == "heatmap" else []

    def wrap_heat_ticks(x_budget: float, y_budget: float, role_suffix: str, keep_records: bool) -> None:
        wrapped_x = []
        for index, item in enumerate(ax.get_xticklabels()):
            record = _wrap_artist_to_width(fig, item, x_budget, f"heatmap-x-tick-{index}{role_suffix}", original_heat_labels[index])
            wrapped_x.append(record["wrapped_text"])
            if keep_records:
                records.append(record)
        # FixedFormatter recreates tick Text values on every draw.  Updating
        # the formatter is essential; Text.set_text() alone is transient.
        ax.set_xticks(range(len(wrapped_x)), wrapped_x)
        wrapped_y = []
        for index, item in enumerate(ax.get_yticklabels()):
            record = _wrap_artist_to_width(fig, item, y_budget, f"heatmap-y-tick-{index}{role_suffix}", original_heat_labels[index])
            wrapped_y.append(record["wrapped_text"])
            if keep_records:
                records.append(record)
        ax.set_yticks(range(len(wrapped_y)), wrapped_y)
        fig.canvas.draw()

    # Measure against a stable, unshrunk axes rectangle.  Otherwise the first
    # constrained-layout draw with an unwrapped long label can create a tiny
    # axes and force an unnecessarily tall, over-wrapped result.
    fig.set_layout_engine(None)
    try:
        fig.canvas.draw()
        # An axes-centered title can remain off-canvas even when its width is
        # below the figure width, because y labels and colorbars shift the axes.
        # A constrained-layout suptitle has a stable figure-centered anchor.
        title_size = ax.title.get_fontsize()
        title_weight = ax.title.get_fontweight()
        ax.set_title("")
        title = fig.suptitle(prepared["title"], fontsize=title_size, fontweight=title_weight)
        title_record = _wrap_artist_to_width(fig, title, float(fig.bbox.width) * 0.94, "title", prepared["title"])
        records.append(title_record)
        wrapped_title = title.get_text()
        subtitle = prepared["plot_data"].get("subtitle", "")
        if subtitle:
            subtitle_record = _wrap_artist_to_width(fig, title, float(fig.bbox.width) * 0.94, "subtitle", subtitle)
            records.append(subtitle_record)
            title.set_text(wrapped_title + "\n" + subtitle_record["wrapped_text"])
        else:
            title.set_text(wrapped_title)

        if prepared["kind"] != "heatmap":
            if original_xlabel:
                _wrap_artist_to_width(fig, ax.xaxis.label, float(ax.bbox.width) * 0.90, "x-axis-label-provisional", original_xlabel)
            if original_ylabel:
                _wrap_artist_to_width(fig, ax.yaxis.label, float(ax.bbox.height) * 0.85, "y-axis-label-provisional", original_ylabel)
        else:
            # The 0.62 provisional factor reserves room for the colorbar before
            # constrained layout has measured the fully wrapped decorations.
            provisional = float(ax.bbox.width) / max(1, len(original_heat_labels)) * 0.62
            wrap_heat_ticks(provisional, float(fig.bbox.width) * 0.26, "-provisional", False)
    finally:
        fig.set_layout_engine(engine)
        fig.canvas.draw()

    if prepared["kind"] != "heatmap":
        if original_xlabel:
            # Account for both the final axes width and its off-center position.
            center = float(ax.bbox.x0 + ax.bbox.x1) / 2.0
            centered = 2.0 * min(center - float(fig.bbox.x0) - 4.0, float(fig.bbox.x1) - 4.0 - center)
            budget = max(2.0, min(float(ax.bbox.width) * 0.94, centered))
            records.append(_wrap_artist_to_width(fig, ax.xaxis.label, budget, "x-axis-label", original_xlabel))
        if original_ylabel:
            center = float(ax.bbox.y0 + ax.bbox.y1) / 2.0
            centered = 2.0 * min(center - float(fig.bbox.y0) - 4.0, float(fig.bbox.y1) - 4.0 - center)
            budget = max(2.0, min(float(ax.bbox.height) * 0.90, centered))
            records.append(_wrap_artist_to_width(fig, ax.yaxis.label, budget, "y-axis-label", original_ylabel))
        fig.canvas.draw()
    else:
        budget = float(ax.bbox.width) / max(1, len(original_heat_labels)) * 0.90
        # Horizontal y-tick labels can use a dedicated left-margin budget;
        # forcing them into one cell width causes excessive vertical stacking.
        wrap_heat_ticks(budget, float(fig.bbox.width) * 0.28, "", True)
    return records


def _heatmap_tick_overlap_evidence(ax: Any) -> dict[str, Any]:
    """Measure adjacent heatmap tick-label collisions after final layout."""
    renderer = ax.figure.canvas.get_renderer()
    result: dict[str, Any] = {}
    for name, labels in (("x", ax.get_xticklabels()), ("y", ax.get_yticklabels())):
        visible = [item for item in labels if item.get_visible() and item.get_text().strip()]
        boxes = [(item.get_text(), item.get_window_extent(renderer)) for item in visible]
        collisions = []
        for index, ((left_text, left), (right_text, right)) in enumerate(zip(boxes[:-1], boxes[1:])):
            area = _intersection_area(left, right)
            if area > 0:
                collisions.append({"indices": [index, index + 1], "texts": [left_text, right_text], "area_px2": area})
        result[name] = {"label_count": len(boxes), "collision_count": len(collisions), "collisions": collisions}
    result["collision_count"] = result["x"]["collision_count"] + result["y"]["collision_count"]
    return result


def _text_collision(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any] | None:
    """Return a display-bbox intersection record only for real positive area."""
    left_box = left["bbox_display_px"]
    right_box = right["bbox_display_px"]
    width = max(0.0, min(left_box[2], right_box[2]) - max(left_box[0], right_box[0]))
    height = max(0.0, min(left_box[3], right_box[3]) - max(left_box[1], right_box[1]))
    area = width * height
    if area <= 0:
        return None
    return {
        "indices": [left["index"], right["index"]],
        "texts": [left["text"], right["text"]],
        "boxes_display_px": [left_box, right_box],
        "intersection_width_px": width,
        "intersection_height_px": height,
        "area_px2": area,
    }


def _categorical_tick_overlap_evidence(fig: Any, ax: Any, prepared: dict[str, Any]) -> dict[str, Any] | None:
    """Measure final adjacent x-tick bboxes on supported ordinary category axes."""
    supported = prepared["kind"] in {"bar", "boxplot"} or (
        prepared["kind"] == "line" and prepared.get("x_type") == "category"
    )
    if not supported:
        return None
    renderer = fig.canvas.get_renderer()
    lower, upper = sorted(float(value) for value in ax.xaxis.get_view_interval())
    records = []
    for index, tick in enumerate(ax.xaxis.get_major_ticks()):
        label = tick.label1
        location = float(tick.get_loc())
        if not tick.get_visible() or not label.get_visible() or not label.get_text().strip():
            continue
        if not lower <= location <= upper:
            continue
        center_x = float(ax.transData.transform((location, 0.0))[0])
        records.append({
            "index": index,
            "location": location,
            "center_x_display_px": center_x,
            "text": label.get_text(),
            "bbox_display_px": _bbox_extents(label.get_window_extent(renderer)),
            "font_size_pt": float(label.get_fontsize()),
            "_tick": tick,
            "_artist": label,
        })
    collisions = []
    for left, right in zip(records[:-1], records[1:]):
        collision = _text_collision(left, right)
        if collision is not None:
            collisions.append(collision)
    return {"label_count": len(records), "collision_count": len(collisions), "collisions": collisions, "labels": records}


def _bar_n_label_overlap_evidence(fig: Any, ax: Any, prepared: dict[str, Any]) -> dict[str, Any] | None:
    """Measure every bar-n text pair while retaining its declared bar identity."""
    if prepared["kind"] != "bar" or not prepared.get("show_n"):
        return None
    annotations = prepared["plot_data"].get("n_annotations", [])
    artists = list(ax.texts)
    renderer = fig.canvas.get_renderer()
    records = []
    mapping_valid = len(annotations) == len(artists)
    for index, (annotation, artist) in enumerate(zip(annotations, artists)):
        x, y = (float(value) for value in artist.get_position())
        mapping_valid = mapping_valid and (
            artist.get_text() == annotation["text"]
            and x == float(annotation["x"])
            and math.isfinite(y)
        )
        if not artist.get_visible() or not artist.get_text().strip():
            continue
        records.append({
            "index": index,
            "bar_element_id": annotation["bar_element_id"],
            "category": annotation["category"],
            "text": artist.get_text(),
            "position_data": [x, y],
            "horizontal_alignment": artist.get_horizontalalignment(),
            "vertical_alignment": artist.get_verticalalignment(),
            "bbox_display_px": _bbox_extents(artist.get_window_extent(renderer)),
            "font_size_pt": float(artist.get_fontsize()),
            "_artist": artist,
        })
    collisions = []
    for left_index, left in enumerate(records):
        for right in records[left_index + 1:]:
            collision = _text_collision(left, right)
            if collision is not None:
                collision["bar_element_ids"] = [left["bar_element_id"], right["bar_element_id"]]
                collisions.append(collision)
    return {
        "annotation_count": len(records),
        "mapping_valid": mapping_valid,
        "collision_count": len(collisions),
        "collisions": collisions,
        "annotations": records,
    }


def _public_collision_evidence(value: dict[str, Any] | None) -> dict[str, Any] | None:
    """Drop private artist handles before storing collision measurements."""
    if value is None:
        return None

    def clean(item: Any) -> Any:
        if isinstance(item, dict):
            return {key: clean(child) for key, child in item.items() if not key.startswith("_")}
        if isinstance(item, list):
            return [clean(child) for child in item]
        return item

    return clean(value)


def _wrap_categorical_ticks(fig: Any, ax: Any, prepared: dict[str, Any], evidence: dict[str, Any]) -> list[dict[str, Any]]:
    """Apply one lossless measured wrapping plan to labels in actual collisions."""
    labels = evidence["labels"]
    involved = {index for collision in evidence["collisions"] for index in collision["indices"]}
    original = [item["text"] for item in labels]
    wrapped = list(original)
    records = []
    for position, item in enumerate(labels):
        if item["index"] not in involved:
            continue
        neighbor_distances = []
        if position:
            neighbor_distances.append(item["center_x_display_px"] - labels[position - 1]["center_x_display_px"])
        if position + 1 < len(labels):
            neighbor_distances.append(labels[position + 1]["center_x_display_px"] - item["center_x_display_px"])
        positive = [float(value) for value in neighbor_distances if value > 0 and math.isfinite(value)]
        budget = min(positive) * 0.90 if positive else 0.0
        record = _wrap_artist_to_width(
            fig,
            item["_artist"],
            budget,
            f"ordinary-x-tick-{item['index']}",
            item["text"],
        )
        record["adjacent_center_budget_px"] = budget
        records.append(record)
        wrapped[position] = record["wrapped_text"]
    if any("".join(after.split()) != "".join(before.split()) for before, after in zip(original, wrapped)):
        raise VizError("LAYOUT_TEXT_CHANGED", "Ordinary categorical tick wrapping changed non-whitespace text")
    # FixedFormatter must own the wrapped values; changing Text alone is undone
    # by the next constrained-layout draw.  Locations and sequence stay exact.
    ax.set_xticks([item["location"] for item in labels], wrapped)
    fig.canvas.draw()
    return records


def _stagger_bar_n_labels(fig: Any, ax: Any, prepared: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    """Move alternate n labels one measured line outward and reserve y range.

    The analytical data-space shift compensates for the simultaneous y-limit
    expansion, so the final display-space row separation is the measured text
    height plus clearance rather than an approximate data-space nudge.
    """
    if not evidence["mapping_valid"]:
        raise VizError("LAYOUT_N_LABEL_COLLISION", "Bar n-label artists no longer match their declared bars")
    ordered = sorted(evidence["annotations"], key=lambda item: (item["position_data"][0], item["index"]))
    if len(ordered) < 2:
        raise VizError("LAYOUT_N_LABEL_COLLISION", "A single bar n label cannot be repaired by two-row staggering")
    if any(item["vertical_alignment"] not in {"bottom", "top"} for item in ordered):
        raise VizError("LAYOUT_N_LABEL_COLLISION", "Bar n labels have an unsupported vertical anchor")
    # Positive and negative labels live on different sides of the baseline.
    # Alternate ranks independently within each vertical-anchor direction;
    # global x parity would leave every same-sign label on the same row.
    row_by_index: dict[int, int] = {}
    for vertical_alignment in ("bottom", "top"):
        direction_ordered = sorted(
            (item for item in ordered if item["vertical_alignment"] == vertical_alignment),
            key=lambda item: (item["position_data"][0], item["index"]),
        )
        for rank, item in enumerate(direction_ordered):
            row_by_index[item["index"]] = rank % 2
    max_height = max(item["bbox_display_px"][3] - item["bbox_display_px"][1] for item in ordered)
    clearance_px = max(2.0, max_height * 0.10)
    row_shift_px = max_height + clearance_px
    lower, upper = (float(value) for value in ax.get_ylim())
    span = upper - lower
    axes_height = float(ax.bbox.height)
    shifted = [item for item in ordered if row_by_index[item["index"]] == 1]
    positive = any(item["vertical_alignment"] == "bottom" for item in shifted)
    negative = any(item["vertical_alignment"] == "top" for item in shifted)
    expanded_sides = int(positive) + int(negative)
    denominator = axes_height - expanded_sides * row_shift_px
    if not all(math.isfinite(value) for value in (span, axes_height, denominator)) or not (
        span > 0 and axes_height > 0 and denominator > 1.0
    ):
        raise VizError("LAYOUT_N_LABEL_COLLISION", "Bar axes are too small for two measured n-label rows")
    shift_data = row_shift_px * span / denominator
    new_lower = lower - shift_data if negative else lower
    new_upper = upper + shift_data if positive else upper
    placements = []
    for item in ordered:
        artist = item["_artist"]
        x, y = item["position_data"]
        row = row_by_index[item["index"]]
        direction = 1.0 if item["vertical_alignment"] == "bottom" else -1.0
        new_y = y + direction * shift_data if row else y
        if row:
            # Moving farther above a positive error/bar end, or farther below a
            # negative one, preserves the declared n-position semantics.
            artist.set_position((x, new_y))
        placements.append({
            "index": item["index"],
            "bar_element_id": item["bar_element_id"],
            "category": item["category"],
            "text": item["text"],
            "row": row,
            "direction": "outward_positive" if direction > 0 else "outward_negative",
            "original_position_data": [x, y],
            "new_position_data": [x, new_y],
        })
    ax.set_ylim(new_lower, new_upper)
    fig.canvas.draw()
    return {
        "strategy": "alternate labels independently in x order for each vertical-anchor direction; only each direction's second row moves one measured text height plus clearance outward",
        "maximum_text_height_px": max_height,
        "row_clearance_px": clearance_px,
        "requested_row_shift_px": row_shift_px,
        "data_shift_per_expanded_side": shift_data,
        "original_y_limits": [lower, upper],
        "new_y_limits": [new_lower, new_upper],
        "placements": placements,
    }


def _ordinary_collision_error(prepared: dict[str, Any], recovery: dict[str, Any], detail: str) -> VizError:
    tick_count = (recovery["initial"]["categorical_ticks"] or {}).get("collision_count", 0)
    if tick_count:
        return VizError("LAYOUT_TICK_COLLISION", f"Figure {prepared['figure_id']} categorical tick labels remain unfittable after one measured rearrangement: {detail}")
    return VizError("LAYOUT_N_LABEL_COLLISION", f"Figure {prepared['figure_id']} bar n labels remain unfittable after one measured rearrangement: {detail}")


def _heatmap_annotation_evidence(ax: Any, artists: list[Any]) -> dict[str, Any]:
    """Verify that every cell annotation stays inside its own data cell."""
    renderer = ax.figure.canvas.get_renderer()
    records = []
    for artist in artists:
        x, y = (float(value) for value in artist.get_position())
        corners = ax.transData.transform([(x - 0.5, y - 0.5), (x + 0.5, y + 0.5)])
        cell = mtransforms.Bbox.from_extents(
            float(min(corners[:, 0])), float(min(corners[:, 1])),
            float(max(corners[:, 0])), float(max(corners[:, 1])),
        )
        text = artist.get_window_extent(renderer)
        overflow = {
            "left": max(0.0, float(cell.x0 - text.x0)),
            "bottom": max(0.0, float(cell.y0 - text.y0)),
            "right": max(0.0, float(text.x1 - cell.x1)),
            "top": max(0.0, float(text.y1 - cell.y1)),
        }
        records.append({
            "text": artist.get_text(),
            "cell_row": y,
            "cell_column": x,
            "cell_bbox_display_px": _bbox_extents(cell),
            "text_bbox_display_px": _bbox_extents(text),
            "overflow_px": overflow,
            "fits_cell": all(value <= 0.5 for value in overflow.values()),
        })
    failures = [item for item in records if not item["fits_cell"]]
    return {"annotation_count": len(records), "overflow_count": len(failures), "overflow": failures, "annotations": records}


def _text_bounds_snapshot(fig: Any, margin_px: float) -> dict[str, Any]:
    """Inspect every visible text artist against the real export canvas."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    figure_bbox = fig.bbox

    # Axis objects retain Text instances for locator values just outside the
    # current view interval.  Axis.draw() omits those ticks; treating their
    # never-painted labels as canvas clipping would shrink an otherwise valid
    # figure.  Distinguish those retained labels from labels actually drawn.
    all_tick_labels: set[int] = set()
    active_tick_labels: set[int] = set()
    for axes in fig.axes:
        for axis in (axes.xaxis, axes.yaxis):
            lower, upper = sorted(float(value) for value in axis.get_view_interval())
            for tick in [*axis.get_major_ticks(), *axis.get_minor_ticks()]:
                location = float(tick.get_loc())
                in_view = lower <= location <= upper
                for label in (tick.label1, tick.label2):
                    identity = id(label)
                    all_tick_labels.add(identity)
                    if tick.get_visible() and label.get_visible() and in_view:
                        active_tick_labels.add(identity)

    records = []
    for text in fig.findobj(match=mtext.Text):
        if id(text) in all_tick_labels and id(text) not in active_tick_labels:
            continue
        if not text.get_visible() or not str(text.get_text()).strip():
            continue
        bbox = text.get_window_extent(renderer=renderer)
        extents = _bbox_extents(bbox)
        if not all(math.isfinite(value) for value in extents):
            raise VizError("LAYOUT_CLIPPED", "A visible text artist has non-finite window extents")
        overflow = {
            "left": max(0.0, float(figure_bbox.x0) + margin_px - float(bbox.x0)),
            "bottom": max(0.0, float(figure_bbox.y0) + margin_px - float(bbox.y0)),
            "right": max(0.0, float(bbox.x1) - float(figure_bbox.x1) + margin_px),
            "top": max(0.0, float(bbox.y1) - float(figure_bbox.y1) + margin_px),
        }
        records.append(
            {
                "text": str(text.get_text()),
                "bbox_display_px": extents,
                "overflow_px": overflow,
                "clipped": any(value > 0 for value in overflow.values()),
            }
        )
    clipped = [item for item in records if item["clipped"]]
    return {
        "figure_bbox_display_px": _bbox_extents(figure_bbox),
        "safety_margin_px": margin_px,
        "text_count": len(records),
        "clipped_count": len(clipped),
        "clipped_text": clipped,
        "texts": records,
    }


def _fit_text_to_figure(
    fig: Any,
    figure_id: str,
    initial_rect: Iterable[float] = (0.0, 0.0, 1.0, 1.0),
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Iteratively reserve real measured margins without changing figure size."""
    rect = [float(value) for value in initial_rect]
    margin_px = max(1.0, float(fig.dpi) / 300.0)
    initial_clipped: list[dict[str, Any]] | None = None
    snapshot = _text_bounds_snapshot(fig, margin_px)
    for iteration in range(_LAYOUT_MAX_ITERATIONS + 1):
        if initial_clipped is None:
            initial_clipped = copy.deepcopy(snapshot["clipped_text"])
        if not snapshot["clipped_count"]:
            evidence = {
                "iterations": iteration,
                "rect": rect,
                "initial_clipped_text": initial_clipped,
                "final": snapshot,
            }
            return evidence, snapshot
        if iteration == _LAYOUT_MAX_ITERATIONS:
            break

        overflow = {
            side: max(float(item["overflow_px"][side]) for item in snapshot["clipped_text"])
            for side in ("left", "bottom", "right", "top")
        }
        # Constrained layout reallocates the *whole* available axis rectangle:
        # for example, reserving space for a colorbar on the right can move a
        # long y-tick label on the left.  Updating only the currently clipped
        # side then ping-pongs between opposite edges without reaching a state
        # that satisfies both.  Reserve the largest measured overflow on both
        # sides of that axis together.  This is a deterministic feasibility
        # search over successively smaller rectangles, not a label-specific
        # adjustment, and every candidate is still checked against all text.
        step_px = margin_px
        horizontal_px = max(overflow["left"], overflow["right"])
        vertical_px = max(overflow["bottom"], overflow["top"])
        if horizontal_px:
            delta = (horizontal_px + step_px) / float(fig.bbox.width)
            rect[0] += delta
            rect[2] -= delta
        if vertical_px:
            delta = (vertical_px + step_px) / float(fig.bbox.height)
            rect[1] += delta
            rect[3] -= delta
        if rect[2] - rect[0] <= 0.02 or rect[3] - rect[1] <= 0.02:
            break
        engine = fig.get_layout_engine()
        if engine is None:
            break
        engine.set(rect=tuple(rect))
        snapshot = _text_bounds_snapshot(fig, margin_px)

    examples = "; ".join(
        f"{item['text']!r} bbox={item['bbox_display_px']}"
        for item in snapshot["clipped_text"][:3]
    )
    raise VizError(
        "LAYOUT_CLIPPED",
        f"Figure {figure_id} text remains outside the fixed canvas after deterministic layout iterations: {examples}",
    )


class _HeatmapRecoveryRequested(Exception):
    """Request one clean rebuild for recoverable ordinary-wide heatmap layout."""


def _finalize_layout(
    fig: Any,
    ax: Any,
    prepared: dict[str, Any],
    data_artists: list[Any],
) -> dict[str, Any]:
    rect: Iterable[float] = (0.0, 0.0, 1.0, 1.0)
    heatmap_recovery = bool(getattr(fig, "_scientific_viz_heatmap_recovery", False))
    wrapping = _apply_controlled_wrapping(fig, ax, prepared, force_heatmap=heatmap_recovery)
    legend_evidence = None
    total_iterations = 0
    initial_clipped_text: list[dict[str, Any]] | None = None
    snapshot = None
    ordinary_recovery: dict[str, Any] | None = None
    needs_legend = prepared["kind"] in {"scatter", "line"} and bool(prepared["group"])
    wide_heatmap_wrapping = heatmap_recovery
    for _ in range(3):
        try:
            text_layout, _ = _fit_text_to_figure(fig, prepared["figure_id"], rect)
        except VizError as exc:
            # An unwrapped ordinary-wide heatmap can exhaust text fitting before
            # final tick-collision measurement.  Route only that early clipping
            # failure through the same single clean recovery; narrow, recovered,
            # non-heatmap and unrelated errors retain their original behavior.
            if (
                exc.code == "LAYOUT_CLIPPED"
                and prepared["kind"] == "heatmap"
                and float(prepared["export"]["placement_width_in"]) > 4.0
                and not wide_heatmap_wrapping
            ):
                raise _HeatmapRecoveryRequested(prepared["figure_id"]) from exc
            if ordinary_recovery is not None and exc.code == "LAYOUT_CLIPPED":
                raise _ordinary_collision_error(prepared, ordinary_recovery, exc.message) from exc
            raise
        if initial_clipped_text is None:
            initial_clipped_text = text_layout["initial_clipped_text"]
        rect = text_layout["rect"]
        total_iterations += text_layout["iterations"]
        if needs_legend:
            _, legend_evidence = _place_group_legend(fig, ax, prepared, data_artists)
        snapshot = _text_bounds_snapshot(fig, max(1.0, float(fig.dpi) / 300.0))
        if not snapshot["clipped_count"]:
            is_heatmap = prepared["kind"] == "heatmap"
            tick_overlap = _heatmap_tick_overlap_evidence(ax) if is_heatmap else None
            cell_annotations = _heatmap_annotation_evidence(ax, data_artists) if is_heatmap else None
            categorical_ticks = None if is_heatmap else _categorical_tick_overlap_evidence(fig, ax, prepared)
            bar_n_labels = None if is_heatmap else _bar_n_label_overlap_evidence(fig, ax, prepared)
            if tick_overlap and tick_overlap["collision_count"]:
                # The historical first pass is retained byte-for-byte when it
                # has no collision.  A real collision must not activate the
                # measured wrapper on axes already shrunk by the unwrapped
                # labels: those provisional dimensions can cause per-character
                # wrapping and reject an otherwise feasible fixed canvas.
                # Abort this unexported figure and let public render_figure
                # rebuild the artists once from their unchanged prepared data.
                if (
                    float(prepared["export"]["placement_width_in"]) > 4.0
                    and not wide_heatmap_wrapping
                ):
                    raise _HeatmapRecoveryRequested(prepared["figure_id"])
                raise VizError(
                    "LAYOUT_TICK_COLLISION",
                    f"Figure {prepared['figure_id']} wrapped heatmap tick labels still overlap: {tick_overlap}",
                )
            if cell_annotations and cell_annotations["overflow_count"]:
                examples = "; ".join(f"{item['text']!r}: {item['overflow_px']}" for item in cell_annotations["overflow"][:3])
                raise VizError("LAYOUT_CELL_TEXT_OVERFLOW", f"Figure {prepared['figure_id']} cell annotations exceed their cells at the unchanged font size: {examples}")

            ordinary_collision = bool(
                (categorical_ticks and categorical_ticks["collision_count"])
                or (bar_n_labels and bar_n_labels["collision_count"])
            )
            if ordinary_collision and ordinary_recovery is not None:
                raise _ordinary_collision_error(
                    prepared,
                    ordinary_recovery,
                    str({
                        "categorical_ticks": _public_collision_evidence(categorical_ticks),
                        "bar_n_labels": _public_collision_evidence(bar_n_labels),
                    }),
                )
            if ordinary_collision:
                # This is the sole ordinary-chart rearrangement.  It is entered
                # only after the final constrained-layout display bboxes above
                # prove an actual collision; a second residual collision blocks.
                ordinary_recovery = {
                    "initial": {
                        "categorical_ticks": categorical_ticks,
                        "bar_n_labels": bar_n_labels,
                    },
                    "tick_wrapping": [],
                    "n_staggering": None,
                }
                try:
                    if categorical_ticks and categorical_ticks["collision_count"]:
                        ordinary_recovery["tick_wrapping"] = _wrap_categorical_ticks(
                            fig, ax, prepared, categorical_ticks
                        )
                    if bar_n_labels and bar_n_labels["collision_count"]:
                        # Tick wrapping can change axes height.  Re-measure the
                        # unchanged n artists before calculating their one exact
                        # two-row shift, without changing their text or order.
                        current_n = _bar_n_label_overlap_evidence(fig, ax, prepared)
                        ordinary_recovery["n_staggering"] = _stagger_bar_n_labels(
                            fig, ax, prepared, current_n
                        )
                except VizError as exc:
                    raise _ordinary_collision_error(prepared, ordinary_recovery, exc.message) from exc
                continue
            if ordinary_recovery is not None:
                ordinary_recovery["final"] = {
                    "categorical_ticks": _public_collision_evidence(categorical_ticks),
                    "bar_n_labels": _public_collision_evidence(bar_n_labels),
                }

            legend = getattr(fig, "_layout_lab_active_legend", None) or ax.get_legend()
            if legend is not None:
                legend_bbox = legend.get_window_extent(fig.canvas.get_renderer())
                margin_px = max(1.0, float(fig.dpi) / 300.0)
                if (
                    legend_bbox.x0 < fig.bbox.x0 + margin_px
                    or legend_bbox.y0 < fig.bbox.y0 + margin_px
                    or legend_bbox.x1 > fig.bbox.x1 - margin_px
                    or legend_bbox.y1 > fig.bbox.y1 - margin_px
                ):
                    raise VizError("LAYOUT_CLIPPED", f"Figure {prepared['figure_id']} legend extends outside the fixed canvas")
            font_sizes = sorted({float(item.get_fontsize()) for item in fig.findobj(match=mtext.Text) if item.get_visible() and item.get_text().strip()})
            result = {
                "layout_iterations": total_iterations,
                "layout_rect": list(rect),
                "initial_clipped_text": initial_clipped_text,
                "legend": legend_evidence,
                "text_wrapping": wrapping,
                "heatmap_tick_overlap": tick_overlap,
                "heatmap_annotations": cell_annotations,
                "axes_bbox_display_px": _bbox_extents(ax.bbox),
                "font_sizes_pt": font_sizes,
                "minimum_observed_font_pt": min(font_sizes) if font_sizes else None,
                "text_bounds": snapshot,
            }
            if ordinary_recovery is not None:
                result["ordinary_layout_recovery"] = _public_collision_evidence(ordinary_recovery)
            return result
    assert snapshot is not None
    examples = "; ".join(item["text"] for item in snapshot["clipped_text"][:3])
    if ordinary_recovery is not None:
        raise _ordinary_collision_error(prepared, ordinary_recovery, f"text remains clipped: {examples}")
    raise VizError("LAYOUT_CLIPPED", f"Figure {prepared['figure_id']} layout still clips text after legend placement: {examples}")


def render_figure(prepared: dict[str, Any], directory: Path) -> dict[str, dict[str, Any]]:
    """Render through the public path, allowing one clean heatmap recovery."""
    try:
        return _render_figure_once(prepared, directory, heatmap_recovery=False)
    except _HeatmapRecoveryRequested:
        # No export occurs before final layout succeeds, so the failed historical
        # pass cannot leave a partial figure.  The second and final attempt starts
        # with fresh figure/axes artists and stable initial geometry.  Its forced
        # wrapper is marked active, preventing another recovery request.
        pass
    try:
        return _render_figure_once(prepared, directory, heatmap_recovery=True)
    except _HeatmapRecoveryRequested as exc:
        raise VizError(
            "LAYOUT_CLIPPED",
            f"Figure {prepared['figure_id']} heatmap layout did not converge after its single clean rebuild",
        ) from exc


def _render_figure_once(
    prepared: dict[str, Any],
    directory: Path,
    heatmap_recovery: bool,
) -> dict[str, dict[str, Any]]:
    export = prepared["export"]
    min_font = export["min_font_pt"]
    with plt.rc_context(
        {
            "font.family": list(export["font_families"]),
            "font.size": min_font,
            "axes.titlesize": max(min_font + 1, min_font),
            "axes.labelsize": min_font,
            "xtick.labelsize": min_font,
            "ytick.labelsize": min_font,
            "legend.fontsize": min_font,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.edgecolor": "white",
            "svg.fonttype": "none",
            "svg.hashsalt": "scientific-viz-v1",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    ):
        fig, ax = plt.subplots(
            figsize=(export["width_in"], export["height_in"]),
            constrained_layout=True,
            dpi=export["dpi"],
        )
        # Private artist-local state keeps the public _finalize_layout signature
        # unchanged for existing instrumentation and downstream callers.
        fig._scientific_viz_heatmap_recovery = heatmap_recovery
        kind = prepared["kind"]
        data_artists: list[Any] = []
        if kind in {"scatter", "line"}:
            points = prepared["plot_data"]["points"]
            # Style insertion order is the validated observed category order:
            # historical alphabetical order without a declaration, or the exact
            # declared order with one.  Filtering points never reorders points.
            groups = list(prepared["styles"])
            grouped = prepared["group"] is not None
            for name in groups:
                selected = [point for point in points if (point["group"] if grouped else "__all__") == name]
                xs = [point["plotted_x"] for point in selected]
                ys = [point["plotted_y"] for point in selected]
                style = prepared["styles"][name]
                # Keep the historical ungrouped artist label and preserve every
                # real grouped category verbatim, including a literal "__all__".
                label = name
                if kind == "scatter":
                    artist = ax.scatter(xs, ys, s=30, c=[style["color"]], marker=style["marker"], edgecolors="#222222", linewidths=0.35, alpha=prepared["plot_data"]["alpha"], label=label)
                else:
                    artist = ax.plot(xs, ys, color=style["color"], marker=style["marker"], linestyle=style["linestyle"], linewidth=1.25, markersize=4.2, label=label)[0]
                data_artists.append(artist)
            _set_axes(ax, prepared)
        elif kind == "bar":
            plot_data = prepared["plot_data"]
            bars = plot_data["bars"]
            xs = [bar["x"] for bar in bars]
            heights = [bar["aggregate"] for bar in bars]
            errors = [bar["error"] if bar["error"] is not None else 0 for bar in bars]
            ax.bar(xs, heights, width=0.72, color=PALETTE[0], edgecolor="#222222", linewidth=0.6, yerr=errors if prepared["error"]["kind"] != "none" else None, capsize=3, error_kw={"elinewidth": 0.8, "capthick": 0.8})
            ax.axhline(0, color="#222222", linewidth=0.7)
            ax.set_xticks(xs, [bar["category"] for bar in bars])
            ax.set_ylim(*plot_data["y_limits"])
            for annotation in plot_data["n_annotations"]:
                ax.text(
                    annotation["x"],
                    annotation["y"],
                    annotation["text"],
                    ha=annotation["horizontal_alignment"],
                    va=annotation["vertical_alignment"],
                    fontsize=min_font,
                    color="#222222",
                )
            _set_axes(ax, prepared)
        elif kind == "histogram":
            for item in prepared["plot_data"]["bins"]:
                ax.bar(item["left"], item["height"], width=item["width"], align="edge", color=PALETTE[0], edgecolor="#222222", linewidth=0.45, alpha=0.85)
            _set_axes(ax, prepared)
        elif kind == "boxplot":
            stats = []
            positions = []
            colors = []
            grouped = prepared["group"] is not None
            for item in prepared["plot_data"]["boxes"]:
                label = item["group"] if grouped else "All"
                style_name = item["group"] if grouped else "__all__"
                stats.append({"med": item["median"], "q1": item["q1"], "q3": item["q3"], "whislo": item["whisker_low"], "whishi": item["whisker_high"], "fliers": item["outliers"], "label": label})
                positions.append(item["x"])
                colors.append(prepared["styles"][style_name]["color"])
            artists = ax.bxp(stats, positions=positions, widths=0.58, patch_artist=True, showfliers=True, manage_ticks=False)
            for patch, color in zip(artists["boxes"], colors):
                patch.set_facecolor(color)
                patch.set_alpha(0.65)
                patch.set_edgecolor("#222222")
            for median in artists["medians"]:
                median.set_color("#000000")
                median.set_linewidth(1.2)
            for flier, color in zip(artists["fliers"], colors):
                flier.set_marker("o")
                flier.set_markerfacecolor(color)
                flier.set_markeredgecolor("#222222")
                flier.set_markersize(4)
            ax.set_xticks(positions, [(item["group"] if grouped else "All") for item in prepared["plot_data"]["boxes"]])
            _set_axes(ax, prepared)
        else:  # heatmap
            matrix = np.asarray(prepared["plot_data"]["matrix"], dtype=float)
            narrow = float(export["placement_width_in"]) <= 4.0
            # Equal square cells are useful at normal widths but can collapse a
            # narrow matrix after labels/colorbar reserve their space.  The
            # categorical row/column mapping is unchanged by aspect="auto".
            image = ax.imshow(matrix, cmap=HEATMAP_CMAP_NAME, vmin=-1, vmax=1, interpolation="nearest", aspect="auto" if narrow else "equal")
            labels = [_axis_label(item) for item in prepared["variables"]]
            ax.set_xticks(range(len(labels)), labels)
            ax.set_yticks(range(len(labels)), labels)
            for cell in prepared["plot_data"]["cells"]:
                # At narrow placement the subtitle and colorbar already define
                # r.  Omitting the repeated prefix preserves every numeric value
                # while avoiding cross-cell collisions at the unchanged 9 pt.
                text = f"{cell['r']:.3f}" if narrow else f"r={cell['r']:.3f}"
                if prepared["show_n"]:
                    text += f"\nn={cell['n']}"
                annotation = ax.text(cell["column"], cell["row"], text, ha="center", va="center", fontsize=min_font, color=cell["text_color"])
                data_artists.append(annotation)
            if narrow:
                colorbar = fig.colorbar(image, ax=ax, orientation="horizontal", shrink=0.80, aspect=25)
            else:
                colorbar = fig.colorbar(image, ax=ax, shrink=0.88)
            # Redundant direction text preserves the low-to-high reading in
            # grayscale without adding signs to every already dense cell.
            colorbar.set_label("Pearson r: dark=-1, light=+1", fontsize=min_font)
            colorbar.ax.tick_params(labelsize=min_font)
            colorbar.outline.set_linewidth(0.5)
        title = prepared["title"]
        subtitle = prepared["plot_data"].get("subtitle", "")
        if subtitle:
            title += "\n" + subtitle
        ax.set_title(title)
        try:
            prepared["_render_layout"] = _finalize_layout(fig, ax, prepared, data_artists)
        except Exception:
            plt.close(fig)
            raise
        outputs: dict[str, dict[str, Any]] = {}
        for fmt in export["formats"]:
            relative = f"figures/{prepared['figure_id']}.{fmt}"
            target = directory / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            metadata: dict[str, Any]
            if fmt == "svg":
                metadata = {"Date": None, "Creator": "scientific_viz.py"}
            elif fmt == "pdf":
                metadata = {"Creator": "scientific_viz.py", "CreationDate": _datetime.datetime(2000, 1, 1, tzinfo=_datetime.timezone.utc)}
            else:
                metadata = {"Software": "scientific_viz.py"}
            with warnings.catch_warnings(record=True) as caught_warnings:
                warnings.simplefilter("always", UserWarning)
                fig.savefig(target, format=fmt, dpi=export["dpi"], facecolor="white", edgecolor="white", metadata=metadata)
            missing_glyph_warnings = [
                str(item.message)
                for item in caught_warnings
                if "glyph" in str(item.message).lower() and "missing" in str(item.message).lower()
            ]
            if missing_glyph_warnings:
                plt.close(fig)
                raise VizError(
                    "FONT_GLYPH_MISSING",
                    f"Figure {prepared['figure_id']} has missing font glyphs; configure export.font_families with real fallback coverage: "
                    + _safe_message(missing_glyph_warnings[0]),
                )
            outputs[fmt] = {"path": relative, "sha256": sha256_file(target)}
        plt.close(fig)
    return outputs


# ---------------------------------------------------------------------------
# Dynamic output contract (documented JSON Schema subset)


SUPPORTED_SCHEMA_KEYS = {
    "type", "required", "properties", "items", "prefixItems", "enum", "const",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
    "minLength", "maxLength", "minItems", "maxItems", "pattern",
    "additionalProperties",
    # Non-constraining annotations are safe and are not validation claims.
    "title", "description", "$schema", "$id", "examples", "default",
}


def _inspect_schema(
    node: Any,
    location: str,
    invalid_code: str = "CONTRACT_UNSUPPORTED",
    unsupported_code: str | None = None,
) -> None:
    """Recursively inspect the one shared, non-resolving JSON Schema subset."""
    unsupported_code = unsupported_code or invalid_code
    if not isinstance(node, dict):
        raise VizError(invalid_code, f"Schema at {location} must be an object")
    unsupported = sorted(set(node) - SUPPORTED_SCHEMA_KEYS)
    if unsupported:
        raise VizError(unsupported_code, f"Unsupported JSON Schema constraint(s) at {location}: {', '.join(unsupported)}")
    if "type" in node:
        types = node["type"] if isinstance(node["type"], list) else [node["type"]]
        if not types or any(
            not isinstance(item, str)
            or item not in {"object", "array", "string", "number", "integer", "boolean", "null"}
            for item in types
        ):
            raise VizError(invalid_code, f"Unsupported type at {location}")
    if "required" in node and (not isinstance(node["required"], list) or not all(isinstance(item, str) for item in node["required"])):
        raise VizError(invalid_code, f"required at {location} must be an array of strings")
    if "properties" in node:
        if not isinstance(node["properties"], dict):
            raise VizError(invalid_code, f"properties at {location} must be an object")
        for key, child in node["properties"].items():
            _inspect_schema(child, f"{location}.properties.{key}", invalid_code, unsupported_code)
    if "prefixItems" in node:
        if not isinstance(node["prefixItems"], list):
            raise VizError(invalid_code, f"prefixItems at {location} must be an array of schema objects")
        for index, child in enumerate(node["prefixItems"]):
            _inspect_schema(child, f"{location}.prefixItems[{index}]", invalid_code, unsupported_code)
    if "items" in node:
        _inspect_schema(node["items"], f"{location}.items", invalid_code, unsupported_code)
    if isinstance(node.get("additionalProperties"), dict):
        _inspect_schema(node["additionalProperties"], f"{location}.additionalProperties", invalid_code, unsupported_code)
    elif "additionalProperties" in node and not isinstance(node["additionalProperties"], bool):
        raise VizError(invalid_code, f"additionalProperties at {location} must be boolean or a schema")
    for key in ("minLength", "maxLength", "minItems", "maxItems"):
        if key in node and (isinstance(node[key], bool) or not isinstance(node[key], int) or node[key] < 0):
            raise VizError(invalid_code, f"{key} at {location} must be a nonnegative integer")
    for key in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
        if key in node and (isinstance(node[key], bool) or not isinstance(node[key], (int, float)) or not math.isfinite(float(node[key]))):
            raise VizError(invalid_code, f"{key} at {location} must be a finite number")
    if "pattern" in node:
        if not isinstance(node["pattern"], str):
            raise VizError(invalid_code, f"pattern at {location} must be a string")
        try:
            re.compile(node["pattern"])
        except re.error as exc:
            raise VizError(invalid_code, f"Invalid regex at {location}: {exc}") from exc
    if "enum" in node and not isinstance(node["enum"], list):
        raise VizError(invalid_code, f"enum at {location} must be an array")


CONTRACT_WRAPPERS = ("schema", "result_schema", "result", "result.json", "result_json")


def output_contract(case_path: Path, case: dict[str, Any]) -> OutputContract:
    supplied = case.get("output_contract")
    source_path: str | None = None
    source_sha256: str
    if supplied is None:
        normalized = json_bytes(None)
        return OutputContract(None, None, [], None, sha256_bytes(normalized), normalized)
    if isinstance(supplied, str):
        path, source_path = _case_relative_file(case_path, supplied, "case.output_contract")
        source_sha256 = sha256_file(path)
        supplied = load_json(path, "output contract")
        if sha256_file(path) != source_sha256:
            raise VizError("CONTRACT_CHANGED", "External output contract changed while it was read")
    raw = _require_mapping(supplied, "case.output_contract")
    contract = copy.deepcopy(raw)
    normalized = json_bytes(contract)
    if source_path is None:
        source_sha256 = sha256_bytes(normalized)
    required_files = contract.get("required_files", [])
    if not isinstance(required_files, list) or not all(isinstance(item, str) for item in required_files):
        raise VizError("CONTRACT_UNSUPPORTED", "output_contract.required_files must be an array of output-relative path strings")
    normalized_files = [_safe_output_relative(item, "required_files entry") for item in required_files]
    if len(set(normalized_files)) != len(normalized_files):
        raise VizError("CONTRACT_UNSUPPORTED", "output_contract.required_files must not contain duplicates")
    _assert_no_casefold_path_conflicts(
        normalized_files, "CONTRACT_UNSUPPORTED", "output_contract.required_files"
    )
    wrappers = [key for key in CONTRACT_WRAPPERS if key in contract]
    if wrappers:
        first = contract[wrappers[0]]
        if any(not _json_equal(first, contract[key]) for key in wrappers[1:]):
            raise VizError("CONTRACT_CONFLICT", "Conflicting result schema wrapper aliases are not allowed")
        direct_keys = set(contract) - set(CONTRACT_WRAPPERS) - {"required_files"}
        if direct_keys:
            raise VizError("CONTRACT_CONFLICT", "Do not mix a wrapped result schema with direct schema constraints: " + ", ".join(sorted(direct_keys)))
        schema: Any = first
    else:
        schema = {key: value for key, value in contract.items() if key != "required_files"}
    if not isinstance(schema, dict):
        raise VizError("CONTRACT_UNSUPPORTED", "The result JSON Schema must be an object")

    _inspect_schema(schema, "$")
    return OutputContract(contract, schema, normalized_files, source_path, source_sha256, normalized)


def _json_equal(left: Any, right: Any) -> bool:
    return json.dumps(left, sort_keys=True, ensure_ascii=False, allow_nan=False) == json.dumps(right, sort_keys=True, ensure_ascii=False, allow_nan=False)


def validate_schema(instance: Any, schema: dict[str, Any], location: str = "$") -> list[str]:
    errors: list[str] = []
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]

        def matches(kind: str) -> bool:
            if kind == "object":
                return isinstance(instance, dict)
            if kind == "array":
                return isinstance(instance, list)
            if kind == "string":
                return isinstance(instance, str)
            if kind == "number":
                return isinstance(instance, (int, float)) and not isinstance(instance, bool) and math.isfinite(float(instance))
            if kind == "integer":
                return (isinstance(instance, int) and not isinstance(instance, bool)) or (isinstance(instance, float) and math.isfinite(instance) and instance.is_integer())
            if kind == "boolean":
                return isinstance(instance, bool)
            return instance is None

        if not any(matches(kind) for kind in types):
            errors.append(f"{location}: expected type {schema['type']}")
            return errors
    if "enum" in schema and not any(_json_equal(instance, candidate) for candidate in schema["enum"]):
        errors.append(f"{location}: value is not in enum")
    if "const" in schema and not _json_equal(instance, schema["const"]):
        errors.append(f"{location}: value does not equal const")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        number = float(instance)
        if not math.isfinite(number):
            errors.append(f"{location}: number must be finite")
        if "minimum" in schema and number < schema["minimum"]:
            errors.append(f"{location}: below minimum {schema['minimum']}")
        if "maximum" in schema and number > schema["maximum"]:
            errors.append(f"{location}: above maximum {schema['maximum']}")
        if "exclusiveMinimum" in schema and number <= schema["exclusiveMinimum"]:
            errors.append(f"{location}: not above exclusiveMinimum {schema['exclusiveMinimum']}")
        if "exclusiveMaximum" in schema and number >= schema["exclusiveMaximum"]:
            errors.append(f"{location}: not below exclusiveMaximum {schema['exclusiveMaximum']}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{location}: shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{location}: longer than maxLength {schema['maxLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            errors.append(f"{location}: does not match pattern {schema['pattern']!r}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{location}: fewer than minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{location}: more than maxItems {schema['maxItems']}")
        prefix = schema.get("prefixItems", [])
        for index, child_schema in enumerate(prefix):
            if index < len(instance):
                errors.extend(validate_schema(instance[index], child_schema, f"{location}[{index}]"))
        if "items" in schema:
            for index, item in enumerate(instance):
                if index >= len(prefix):
                    errors.extend(validate_schema(item, schema["items"], f"{location}[{index}]"))
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{location}: missing required property {key!r}")
        properties = schema.get("properties", {})
        for key, item in instance.items():
            if key in properties:
                errors.extend(validate_schema(item, properties[key], f"{location}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{location}: additional property {key!r} is forbidden")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors.extend(validate_schema(item, schema["additionalProperties"], f"{location}.{key}"))
    return errors


# ---------------------------------------------------------------------------
# FigureSpec-bound task acceptance (read-only assertions)


def _compile_acceptance(spec: dict[str, Any]) -> dict[str, Any]:
    """Compile the deliberately small acceptance language without executing it."""
    figures = spec.get("figures")
    if not isinstance(figures, list) or not figures:
        # Preserve the base FigureSpec error for an incomplete plan/render spec;
        # sources-only execution remains available only through profile.
        raise VizError("MISSING_FIELD", "spec.figures must be a nonempty array")
    if "acceptance" not in spec:
        raise VizError("REQUIREMENTS_MISSING", "A complete figures spec must contain acceptance")
    acceptance = spec["acceptance"]
    if not isinstance(acceptance, dict):
        raise VizError("REQUIREMENTS_INVALID", "spec.acceptance must be an object")
    unknown = sorted(set(acceptance) - {"version", "requirements"})
    if unknown:
        raise VizError("REQUIREMENTS_INVALID", "Unknown acceptance field(s): " + ", ".join(unknown))
    if acceptance.get("version") != ACCEPTANCE_VERSION:
        raise VizError("REQUIREMENTS_INVALID", f"acceptance.version must be {ACCEPTANCE_VERSION!r}")
    requirements = acceptance.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        raise VizError("REQUIREMENTS_INVALID", "acceptance.requirements must be a nonempty array")

    declared_svg: set[str] = set()
    for index, figure in enumerate(figures):
        if not isinstance(figure, dict):
            raise VizError("REQUIREMENTS_INVALID", f"figures[{index}] must be an object while compiling acceptance")
        figure_id = figure.get("figure_id")
        export = figure.get("export")
        formats = export.get("formats") if isinstance(export, dict) else None
        if isinstance(figure_id, str) and isinstance(formats, list) and "svg" in formats:
            declared_svg.add(f"figures/{figure_id}.svg")

    compiled: list[dict[str, Any]] = []
    seen: set[str] = set()
    common = {"id", "source", "kind", "path"}
    for index, raw in enumerate(requirements):
        label = f"acceptance.requirements[{index}]"
        if not isinstance(raw, dict):
            raise VizError("REQUIREMENTS_INVALID", f"{label} must be an object")
        requirement_id = raw.get("id")
        if not isinstance(requirement_id, str) or not ID_RE.fullmatch(requirement_id):
            raise VizError("REQUIREMENTS_INVALID", f"{label}.id must use the shared lowercase ASCII ID syntax")
        if requirement_id in seen:
            raise VizError("REQUIREMENTS_INVALID", f"Duplicate acceptance requirement id: {requirement_id}")
        seen.add(requirement_id)
        source = raw.get("source")
        if not isinstance(source, dict) or set(source) != {"document", "quote"}:
            raise VizError("REQUIREMENTS_INVALID", f"{label}.source must contain exactly document and quote")
        for source_field in ("document", "quote"):
            if not isinstance(source.get(source_field), str) or not source[source_field].strip():
                raise VizError("REQUIREMENTS_INVALID", f"{label}.source.{source_field} must be a nonempty string")
        kind = raw.get("kind")
        if not isinstance(kind, str) or kind not in {"json_schema", "svg_text"}:
            raise VizError("REQUIREMENTS_UNSUPPORTED", f"{label}.kind must be json_schema or svg_text")
        try:
            path = _safe_output_relative(raw.get("path"), f"{label}.path")
        except VizError as exc:
            raise VizError("REQUIREMENTS_INVALID", _safe_message(exc.message)) from exc
        if path.casefold() == AUDIT_REPORT_PATH.casefold():
            raise VizError("REQUIREMENTS_INVALID", "validation.json cannot be an acceptance target")

        item = copy.deepcopy(raw)
        item["path"] = path
        if kind == "json_schema":
            if set(raw) != common | {"pointer", "schema"}:
                raise VizError("REQUIREMENTS_INVALID", f"{label} must contain exactly id/source/kind/path/pointer/schema")
            pointer = raw.get("pointer")
            if not isinstance(pointer, str) or (pointer and not pointer.startswith("/")):
                raise VizError("REQUIREMENTS_INVALID", f"{label}.pointer must be an RFC 6901 JSON Pointer string")
            for token in pointer.split("/")[1:]:
                escape = 0
                while escape < len(token):
                    if token[escape] != "~":
                        escape += 1
                        continue
                    if escape + 1 >= len(token) or token[escape + 1] not in {"0", "1"}:
                        raise VizError("REQUIREMENTS_INVALID", f"{label}.pointer contains an invalid ~ escape")
                    escape += 2
            if not path.endswith(".json"):
                raise VizError("REQUIREMENTS_INVALID", f"{label}.path must name a JSON document")
            _inspect_schema(raw.get("schema"), f"$.acceptance.requirements[{index}].schema", "REQUIREMENTS_INVALID", "REQUIREMENTS_UNSUPPORTED")
        else:
            if set(raw) != common | {"contains"}:
                raise VizError("REQUIREMENTS_INVALID", f"{label} must contain exactly id/source/kind/path/contains")
            contains = raw.get("contains")
            if (
                not isinstance(contains, list)
                or not contains
                or any(not isinstance(value, str) or value == "" for value in contains)
                or len(set(contains)) != len(contains)
            ):
                raise VizError("REQUIREMENTS_INVALID", f"{label}.contains must be a nonempty array of unique nonempty strings")
            if not path.endswith(".svg") or path not in declared_svg:
                raise VizError("REQUIREMENTS_INVALID", f"{label}.path must be a FigureSpec-declared SVG export")
        compiled.append(item)
    _assert_no_casefold_path_conflicts(
        [item["path"] for item in compiled],
        "REQUIREMENTS_INVALID",
        "acceptance requirement paths",
    )
    return {"version": ACCEPTANCE_VERSION, "requirements": compiled}


def _effective_required_files(contract: OutputContract, acceptance: dict[str, Any]) -> list[str]:
    combined = list(contract.required_files) + [item["path"] for item in acceptance["requirements"]]
    _assert_no_casefold_path_conflicts(
        combined, "REQUIREMENTS_INVALID", "effective required/acceptance paths"
    )
    # Exact duplicates remain one obligation; only conflicting casefold aliases
    # are invalid.  No stage temporarily lowercases a path for a disk lookup.
    return list(dict.fromkeys(combined))


def _pointer_tokens(pointer: str) -> list[str]:
    if pointer == "":
        return []
    return [token.replace("~1", "/").replace("~0", "~") for token in pointer.split("/")[1:]]


def _resolve_json_pointer(document: Any, pointer: str) -> Any:
    current = document
    for token in _pointer_tokens(pointer):
        if isinstance(current, dict):
            if token not in current:
                raise KeyError(token)
            current = current[token]
        elif isinstance(current, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", token):
                raise KeyError(token)
            try:
                index = int(token)
            except ValueError as exc:
                # Python limits conversion of extremely long decimal strings;
                # an unresolvable array index is still a normal target miss.
                raise KeyError(token) from exc
            if index >= len(current):
                raise KeyError(token)
            current = current[index]
        else:
            raise KeyError(token)
    return current


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if isinstance(value, str):
        return "string"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return "unknown"


def _actual_summary(value: Any) -> dict[str, Any]:
    summary: dict[str, Any] = {"json_type": _json_type(value)}
    if isinstance(value, (dict, list, str)):
        summary["length"] = len(value)
    return summary


def _acceptance_base(requirement: dict[str, Any], status: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": requirement["id"],
        "status": status,
        "path": requirement["path"],
    }
    if requirement["kind"] == "json_schema":
        result["pointer"] = requirement["pointer"]
    return result


def _acceptance_report(results: list[dict[str, Any]]) -> dict[str, Any]:
    summary = {
        status: sum(1 for item in results if item["status"] == status)
        for status in ("checked", "failed", "not_checked")
    }
    status = "failed" if summary["failed"] else "not_checked" if summary["not_checked"] else "checked"
    return {"version": ACCEPTANCE_VERSION, "status": status, "summary": summary, "results": results}


def _acceptance_not_checked(acceptance: dict[str, Any], reason: str) -> dict[str, Any]:
    results = []
    for requirement in acceptance["requirements"]:
        item = _acceptance_base(requirement, "not_checked")
        item.update({"code": "NOT_CHECKED", "detail": reason})
        results.append(item)
    return _acceptance_report(results)


def _bounded_errors(errors: list[str]) -> list[str]:
    if len(errors) <= 30:
        return errors
    return errors[:30] + [f"additional errors omitted: {len(errors) - 30}"]


def _svg_editable_text(path: Path) -> list[str]:
    import xml.etree.ElementTree as ET

    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, UnicodeError, ValueError) as exc:
        raise VizError("REQUIREMENT_TARGET_INVALID", f"SVG target cannot be parsed: {_safe_message(str(exc))}") from exc
    def local_name(tag: Any) -> str:
        return str(tag).rsplit("}", 1)[-1]

    if local_name(root.tag) != "svg":
        raise VizError("REQUIREMENT_TARGET_INVALID", "SVG target root is not svg")
    return ["".join(node.itertext()) for node in root.iter() if local_name(node.tag) == "text"]


def _evaluate_acceptance(
    acceptance: dict[str, Any],
    documents: dict[str, Any] | None = None,
    output: Path | None = None,
    deferred_paths: Iterable[str] = (),
    final: bool = False,
) -> dict[str, Any]:
    """Evaluate assertions without any write API or access outside safe output."""
    documents = documents or {}
    deferred = set(deferred_paths)
    results: list[dict[str, Any]] = []
    for requirement in acceptance["requirements"]:
        path = requirement["path"]
        kind = requirement["kind"]
        if not final and path in deferred:
            item = _acceptance_base(requirement, "not_checked")
            item.update({"code": "NOT_CHECKED", "detail": "The real target is not available at this stage."})
            results.append(item)
            continue

        document: Any = None
        svg_texts: list[str] | None = None
        have_target = False
        if final and kind == "json_schema" and path == "result.json" and path not in documents:
            # A terminal assertion must never read the pre-commit disk result.
            item = _acceptance_base(requirement, "failed")
            item.update({
                "code": "REQUIREMENT_TARGET_INVALID",
                "errors": ["The verified success-candidate result.json was not supplied."],
            })
            results.append(item)
            continue
        if kind == "json_schema" and path in documents:
            document = documents[path]
            have_target = True
        elif output is not None:
            try:
                target, _ = _output_file(output, path, f"acceptance target {requirement['id']}")
                if kind == "json_schema":
                    document = load_json(target, f"acceptance target {requirement['id']}")
                else:
                    svg_texts = _svg_editable_text(target)
                have_target = True
            except VizError as exc:
                item = _acceptance_base(requirement, "failed")
                code = "REQUIREMENT_TARGET_MISSING" if exc.code == "REQUIRED_FILE" else "REQUIREMENT_TARGET_INVALID"
                item.update({"code": code, "errors": [_safe_message(exc.message)]})
                results.append(item)
                continue

        if not have_target:
            item = _acceptance_base(requirement, "failed" if final else "not_checked")
            item.update({
                "code": "REQUIREMENT_TARGET_MISSING" if final else "NOT_CHECKED",
                "detail": "No trustworthy target document is available.",
            })
            results.append(item)
            continue

        if kind == "json_schema":
            try:
                actual = _resolve_json_pointer(document, requirement["pointer"])
            except KeyError:
                item = _acceptance_base(requirement, "failed")
                item.update({"code": "REQUIREMENT_TARGET_MISSING", "errors": ["JSON Pointer target does not exist"]})
                results.append(item)
                continue
            errors = validate_schema(actual, requirement["schema"])
            item = _acceptance_base(requirement, "failed" if errors else "checked")
            item["actual"] = _actual_summary(actual)
            if errors:
                item.update({"code": "REQUIREMENT_FAILED", "errors": _bounded_errors(errors)})
            results.append(item)
        else:
            assert svg_texts is not None
            nonempty = [text for text in svg_texts if text.strip()]
            errors: list[str] = []
            if not nonempty:
                errors.append("SVG has no nonempty editable text nodes")
            for expected in requirement["contains"]:
                if not any(expected in text for text in svg_texts):
                    errors.append(f"SVG text substring not found in any single text node: {expected!r}")
            item = _acceptance_base(requirement, "failed" if errors else "checked")
            item["actual"] = {"text_node_count": len(svg_texts)}
            if errors:
                item.update({"code": "REQUIREMENT_FAILED", "errors": _bounded_errors(errors)})
            results.append(item)
    return _acceptance_report(results)


def _raise_acceptance_failure(report: dict[str, Any]) -> None:
    failed = next((item for item in report["results"] if item["status"] == "failed"), None)
    if failed is None:
        return
    detail = failed.get("errors", [failed.get("detail", "acceptance target was not checked")])[0]
    raise VizError(
        failed.get("code", "REQUIREMENT_FAILED"),
        f"Acceptance requirement {failed['id']} failed: {_safe_message(detail)}",
    )


def _acceptance_virtual_documents(
    spec: dict[str, Any], case_id: str, prepared: list[dict[str, Any]]
) -> dict[str, Any]:
    plot_data, statistics, ledger = _expected_public_figure_data(prepared, case_id)
    return {
        SPEC_COPY_PATH: spec,
        "tables/plot-data.json": plot_data,
        "tables/statistics.json": statistics,
        "evidence/visual-ledger.json": ledger,
        "evidence/accessibility.json": _expected_accessibility(prepared),
    }


def _schema_allows(schema: dict[str, Any] | None, value: Any) -> bool:
    if schema is None:
        return True
    return not validate_schema(value, schema, "$.status")


_STATUS_VALUES = {
    "pending": ("partial", "pending", "in_progress"),
    "success": ("success", "complete", "completed"),
    "failure": ("failed", "failure", "error", "partial"),
}


def _field_status_schema(schema: dict[str, Any] | None, field: str) -> dict[str, Any] | None:
    if schema is None:
        return None
    properties = schema.get("properties", {})
    return properties.get(field) if isinstance(properties, dict) else None


def _transition_status(
    result: dict[str, Any], schema: dict[str, Any] | None, phase: str
) -> dict[str, Any]:
    transitioned = copy.deepcopy(result)
    for field in ("status", "run_status"):
        if field not in transitioned:
            continue
        field_schema = _field_status_schema(schema, field)
        selected = next(
            (value for value in _STATUS_VALUES[phase] if _schema_allows(field_schema, value)),
            None,
        )
        if selected is None:
            if phase == "failure":
                # A failed audit must never leave a success/complete claim.  A
                # contract without any failure or partial state is itself invalid.
                selected = "failed"
            else:
                code = "CONTRACT_UNSUPPORTED" if phase == "pending" else "CONTRACT_FAIL"
                raise VizError(code, f"Contract field {field!r} has no supported {phase} status value")
        transitioned[field] = selected
    return transitioned


RESULT_ALIASES = {"run_status": "status", "deliverables": "deliverables", "change_records": "changes"}


def _project_nested_value(value: Any, schema: dict[str, Any] | None) -> Any:
    """Recursively remove fields forbidden by nested strict object schemas."""
    if schema is None:
        return copy.deepcopy(value)
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        properties = properties if isinstance(properties, dict) else {}
        keys = list(properties) if schema.get("additionalProperties") is False else list(value)
        projected: dict[str, Any] = {}
        for key in keys:
            if key not in value:
                continue
            child_schema = properties.get(key)
            if child_schema is None and isinstance(schema.get("additionalProperties"), dict):
                child_schema = schema["additionalProperties"]
            projected[key] = _project_nested_value(value[key], child_schema)
        return projected
    if isinstance(value, list):
        prefix = schema.get("prefixItems", [])
        items_schema = schema.get("items")
        projected_items = []
        for index, item in enumerate(value):
            child_schema = prefix[index] if index < len(prefix) else items_schema
            projected_items.append(_project_nested_value(item, child_schema))
        return projected_items
    return copy.deepcopy(value)


def _project_result(
    canonical: dict[str, Any], schema: dict[str, Any] | None, result_values: Any
) -> dict[str, Any]:
    """Project internal result data through, and only through, the contract."""
    if result_values is None:
        explicit: dict[str, Any] = {}
    else:
        explicit = _require_mapping(result_values, "spec.result_values")
    known = set(canonical) | set(RESULT_ALIASES)
    conflicts = sorted(set(explicit) & known)
    if conflicts:
        raise VizError("RESULT_VALUES", "spec.result_values may fill only otherwise unknown fields; conflicts: " + ", ".join(conflicts))

    values = dict(canonical)
    values["deliverables"] = canonical["deliverables"]
    values["run_status"] = canonical["status"]
    values["change_records"] = canonical["changes"]
    values.update(copy.deepcopy(explicit))
    if schema is not None and schema.get("additionalProperties") is False:
        properties = schema.get("properties", {})
        allowed = list(properties) if isinstance(properties, dict) else []
    else:
        allowed = list(canonical)
        if schema is not None and isinstance(schema.get("properties"), dict):
            allowed.extend(key for key in schema["properties"] if key not in allowed)
        allowed.extend(key for key in explicit if key not in allowed)
    properties = schema.get("properties", {}) if schema is not None else {}
    properties = properties if isinstance(properties, dict) else {}
    projected = {
        key: _project_nested_value(values[key], properties.get(key))
        for key in allowed
        if key in values
    }
    return _transition_status(projected, schema, "pending")


# ---------------------------------------------------------------------------
# Render orchestration


def _case_and_spec(case_path: Path, spec_path: Path) -> tuple[dict[str, Any], dict[str, Any], str]:
    case = _require_mapping(load_json(case_path, "case JSON"), "case")
    spec = _require_mapping(load_json(spec_path, "figure specification"), "figure specification")
    if spec.get("spec_version") != SPEC_VERSION:
        raise VizError("SPEC_VERSION", f"spec_version must be {SPEC_VERSION!r}")
    spec_case_id = _nonempty_string(_required(spec, "case_id", "spec"), "spec.case_id")
    case_id = case.get("case_id", case.get("id", spec_case_id))
    case_id = _nonempty_string(case_id, "case.case_id")
    if case_id != spec_case_id:
        raise VizError("CASE_ID", "case_id in case and figure specification must match")
    return case, spec, case_id


def _source_public(table: Table) -> dict[str, Any]:
    result: dict[str, Any] = {
        "source_id": table.source_id,
        "type": table.adapter["type"],
        "path": table.relative_path,
        "sha256": table.sha256,
        "row_count": table.profile["row_count"],
        "column_count": table.profile["column_count"],
        "columns": list(table.columns),
        "profile": table.profile,
    }
    if table.adapter.get("source_url") is not None:
        result["source_url"] = str(table.adapter["source_url"])
    if table.adapter["type"] == "sqlite":
        result["query"] = table.adapter["query"]
        result["read_only"] = True
    return result


def _environment() -> dict[str, Any]:
    return {
        "schema_version": "scientific-viz-environment/v1",
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "matplotlib_version": matplotlib.__version__,
        "pillow_version": Image.__version__,
        "platform": platform.platform(),
        "matplotlib_backend": "Agg",
        "script": "scientific_viz.py",
        "dependencies": ["Python standard library", "NumPy", "Matplotlib", "Pillow"],
        "rc_params": {"figure.facecolor": "white", "axes.facecolor": "white", "svg.fonttype": "none", "svg.hashsalt": "scientific-viz-v1", "pdf.fonttype": 42, "ps.fonttype": 42},
        "network_used": False,
    }


def _core_artifacts() -> dict[str, str]:
    return {
        "plot_data": "tables/plot-data.json",
        "statistics": "tables/statistics.json",
        "provenance": "evidence/provenance.json",
        "environment": "evidence/environment.json",
        "visual_ledger": "evidence/visual-ledger.json",
        "run_log": "evidence/run.log",
        "accessibility": "evidence/accessibility.json",
        "output_contract": "evidence/output-contract.json",
        "reproduction": REPRODUCTION_PATH,
        "code": RENDERER_COPY_PATH,
        "reproduce": REPRODUCE_COPY_PATH,
        "figure_spec": SPEC_COPY_PATH,
        "manifest": "evidence/manifest.json",
    }


def _contract_provenance(contract: OutputContract) -> dict[str, Any]:
    result: dict[str, Any] = {
        "mode": contract.mode,
        "sha256": contract.source_sha256,
        "snapshot_path": "evidence/output-contract.json",
        "snapshot_sha256": sha256_bytes(contract.normalized),
    }
    if contract.source_path is not None:
        result["path"] = contract.source_path
    return result


def _source_snapshot_paths(tables: dict[str, Table]) -> dict[str, str]:
    """Return collision-free output paths for every declared source."""
    snapshots: dict[str, str] = {}
    collisions: dict[str, str] = {}
    reserved = {"CON", "PRN", "AUX", "NUL"} | {f"COM{index}" for index in range(1, 10)} | {f"LPT{index}" for index in range(1, 10)}
    for source_id in sorted(tables):
        windows_stem = source_id.split(".", 1)[0].rstrip(" ").upper()
        if (
            source_id.strip() != source_id
            or source_id in {"", ".", ".."}
            or source_id.endswith((" ", "."))
            or any(ord(character) < 32 or character in '<>:"/\\|?*' for character in source_id)
            or windows_stem in reserved
        ):
            raise VizError("SOURCE_ID", f"Source ID {source_id!r} cannot be used as one safe snapshot path component")
        relative = _safe_output_relative(
            f"snapshots/{source_id}/{tables[source_id].relative_path}",
            f"source snapshot {source_id}",
        )
        # Reject aliases on case-insensitive filesystems even when rendering on
        # a case-sensitive host, so a snapshot set remains unambiguous.
        collision_key = os.path.normcase(relative).casefold()
        if collision_key in collisions:
            raise VizError(
                "REPRODUCTION_PATH_CONFLICT",
                f"Source snapshot paths collide for {collisions[collision_key]!r} and {source_id!r}",
            )
        collisions[collision_key] = source_id
        snapshots[source_id] = relative
    return snapshots


def _figure_and_caption_paths(prepared: list[dict[str, Any]]) -> list[str]:
    paths: list[str] = []
    for item in prepared:
        paths.extend(f"figures/{item['figure_id']}.{fmt}" for fmt in item["export"]["formats"])
        paths.append(f"captions/{item['figure_id']}.md")
    return paths


def _manifest_paths(prepared: list[dict[str, Any]], tables: dict[str, Table]) -> list[str]:
    # A hash manifest cannot contain its own hash.  Every other core artifact,
    # reproduction input, caption and requested figure format is included.
    paths = [path for key, path in _core_artifacts().items() if key != "manifest"]
    paths.extend(_figure_and_caption_paths(prepared))
    paths.extend(_source_snapshot_paths(tables).values())
    return sorted(set(paths))


def _validate_output_path_identities(
    prepared: list[dict[str, Any]],
    tables: dict[str, Table],
    effective_required: Iterable[str],
) -> None:
    """Apply the same reserved-spelling policy to dynamic built-in artifacts."""
    generated = set(BUILTIN_OUTPUT_PATHS)
    generated.update(_figure_and_caption_paths(prepared))
    generated.update(_source_snapshot_paths(tables).values())
    _assert_no_casefold_path_conflicts(
        sorted(generated), "REPRODUCTION_PATH_CONFLICT", "built-in output artifacts"
    )
    _assert_no_casefold_path_conflicts(
        sorted(generated) + list(effective_required),
        "REQUIREMENTS_INVALID",
        "built-in and effective required/acceptance paths",
    )


def _deliverable_schema(schema: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return the schema that actually applies to a projected deliverables field."""
    if schema is None:
        return None
    properties = schema.get("properties", {})
    if isinstance(properties, dict) and "deliverables" in properties:
        return properties["deliverables"]
    if schema.get("additionalProperties") is False:
        return None  # the strict projection omits the field entirely
    additional = schema.get("additionalProperties")
    return additional if isinstance(additional, dict) else None


def _deliverable_paths(
    prepared: list[dict[str, Any]],
    tables: dict[str, Table],
    required_files: Iterable[str] = (),
    schema: dict[str, Any] | None = None,
) -> list[str]:
    """Project real paths through deliverables bounds without splitting a figure.

    With no maxItems, retain the complete generated/required union.  Otherwise
    use the same documented priority order during render and audit.  A figure's
    requested formats and caption form one atomic bundle; required_files cannot
    reintroduce part of a bundle that did not fit.  maxItems limits only this
    public enumeration, never generation, required-file checks or the manifest.
    """
    normalized_required = {
        _safe_output_relative(relative, "required_files entry") for relative in required_files
    }
    manifest_paths = set(_manifest_paths(prepared, tables))
    generated = manifest_paths | {"evidence/manifest.json", "result.json"}
    available = generated | normalized_required
    deliverable_schema = _deliverable_schema(schema) or {}
    minimum = deliverable_schema.get("minItems", 0)
    maximum = deliverable_schema.get("maxItems")
    if maximum is not None and maximum < minimum:
        raise VizError(
            "CONTRACT_FAIL",
            f"deliverables maxItems {maximum} is below minItems {minimum}; no projection can satisfy the contract",
        )
    if maximum is None:
        if len(available) < minimum:
            raise VizError(
                "CONTRACT_FAIL",
                f"deliverables requires minItems {minimum}, but only {len(available)} unique safe generated/required paths are available; refusing to invent placeholders",
            )
        return sorted(available)

    selected: list[str] = []
    selected_set: set[str] = set()

    def add(path: str) -> None:
        if path in available and path not in selected_set and len(selected) < maximum:
            selected.append(path)
            selected_set.add(path)

    add("result.json")

    # FigureSpec order is the documented tie-break between figures.  Formats
    # retain their declared order and are followed by the caption.  Skip a whole
    # bundle if it does not fit; later phases never add its individual members.
    figure_paths = set(_figure_and_caption_paths(prepared))
    for item in prepared:
        bundle = [f"figures/{item['figure_id']}.{fmt}" for fmt in item["export"]["formats"]]
        bundle.append(f"captions/{item['figure_id']}.md")
        if len(selected) + len(bundle) <= maximum:
            for path in bundle:
                add(path)

    # Core public artifacts precede additional required files and snapshots.
    # The named evidence is ordered explicitly rather than relying on dict or
    # filesystem iteration order.  Lower-priority core evidence remains real
    # and manifest-covered even when the public list has no room for it.
    core_priority = [
        RENDERER_COPY_PATH,
        REPRODUCE_COPY_PATH,
        SPEC_COPY_PATH,
        "tables/plot-data.json",
        "tables/statistics.json",
        "evidence/provenance.json",
        REPRODUCTION_PATH,
        "evidence/manifest.json",
        "evidence/environment.json",
        "evidence/visual-ledger.json",
        "evidence/output-contract.json",
        "evidence/run.log",
        "evidence/accessibility.json",
    ]
    for path in core_priority:
        add(path)

    # Additional contract requirements are real paths supplied by the case;
    # their existence is still independently enforced in full during audit.
    for path in sorted(normalized_required - generated):
        if path not in figure_paths:
            add(path)
    for path in sorted(_source_snapshot_paths(tables).values()):
        add(path)
    for path in sorted(available - figure_paths):
        add(path)

    if len(selected) < minimum:
        raise VizError(
            "CONTRACT_FAIL",
            f"deliverables cannot reach minItems {minimum} within maxItems {maximum}: only {len(selected)} unique safe paths can be selected from {len(available)} candidates without placeholders or partial figure/caption bundles",
        )
    return selected


def _expected_reproduction(
    case_path: Path,
    spec_path: Path,
    case_id: str,
    tables: dict[str, Table],
    prepared: list[dict[str, Any]],
) -> dict[str, Any]:
    snapshots = _source_snapshot_paths(tables)
    runtime = _environment()
    output_code = f"<original-output>/{REPRODUCE_COPY_PATH}"
    output_spec = f"<original-output>/{SPEC_COPY_PATH}"
    command_prefix = ["python", output_code]
    font_families = sorted({family for item in prepared for family in item["export"]["font_families"]})
    return {
        "schema_version": "scientific-viz-reproduction/v1",
        "case_id": case_id,
        "inputs": {
            "case": {"path": case_path.name, "sha256": sha256_file(case_path)},
            "figure_spec": {
                "path": spec_path.name,
                "sha256": sha256_file(spec_path),
                "output_path": SPEC_COPY_PATH,
            },
        },
        "code": {
            "path": RENDERER_COPY_PATH,
            "sha256": sha256_file(Path(__file__).resolve()),
            "reproduce": {
                "path": REPRODUCE_COPY_PATH,
                "sha256": sha256_file(Path(__file__).resolve()),
                "byte_exact_with": RENDERER_COPY_PATH,
            },
        },
        "sources": [
            {
                "source_id": source_id,
                "case_path": tables[source_id].relative_path,
                "sha256": tables[source_id].sha256,
                "snapshot_path": snapshots[source_id],
                "snapshot_sha256": tables[source_id].sha256,
            }
            for source_id in sorted(tables)
        ],
        "rerun": {
            "working_directory": "the original case directory containing the recorded case file and case-relative source tree",
            "render_command": command_prefix + [
                "render", "--case", case_path.name, "--spec", output_spec, "--output", "<new-empty-output>",
            ],
            "audit_command": command_prefix + [
                "audit", "--case", case_path.name, "--spec", output_spec, "--output", "<new-empty-output>",
            ],
            "prerequisites": {
                "python_version": runtime["python_version"],
                "numpy_version": runtime["numpy_version"],
                "matplotlib_version": runtime["matplotlib_version"],
                "pillow_version": runtime["pillow_version"],
                "font_families": font_families,
                "font_environment": "Match the original installed font files, font discovery/fallback configuration and Matplotlib font cache, not merely the family names.",
                "recorded_environment": "evidence/environment.json",
                "path_placeholders": "Replace <original-output> with a non-absolute path to this output and <new-empty-output> with a non-absolute path to a new empty output directory; execute the argument arrays from the stated working directory.",
            },
        },
        "scope": [
            "Source snapshots bind the analysis to exact input bytes; they are not scientific findings or independent evidence of scientific validity.",
            "Byte-for-byte figure reproduction requires the recorded Python, NumPy, Matplotlib, Pillow and font environment; byte identity is not promised across different environments.",
        ],
    }


def _copy_reproduction_inputs(
    root: Path,
    case_path: Path,
    spec_path: Path,
    tables: dict[str, Table],
) -> None:
    snapshots = _source_snapshot_paths(tables)
    copies: list[tuple[Path, str, str]] = [
        (Path(__file__).resolve(), RENDERER_COPY_PATH, "renderer copy"),
        (Path(__file__).resolve(), REPRODUCE_COPY_PATH, "unified reproduce entrypoint copy"),
        (spec_path, SPEC_COPY_PATH, "figure specification copy"),
    ]
    for source_id in sorted(tables):
        source_path, _ = _case_relative_file(
            case_path, tables[source_id].adapter["path"], f"sources.{source_id}.path"
        )
        copies.append((source_path, snapshots[source_id], f"source snapshot {source_id}"))
    for source, relative, label in copies:
        target, normalized = _output_file(root, relative, label, must_exist=False)
        if target.exists():
            raise VizError("REPRODUCTION_PATH_CONFLICT", f"Refusing to replace an existing reproduction artifact: {normalized}")
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copyfile(source, target)
        except OSError as exc:
            raise VizError("REPRODUCTION_COPY", f"Cannot copy {label}: {_safe_message(str(exc))}") from exc
        if not _same_bytes(source, target):
            raise VizError("REPRODUCTION_COPY", f"Copied bytes differ from the original for {normalized}")


def _write_manifest(
    root: Path, prepared: list[dict[str, Any]], tables: dict[str, Table], case_id: str
) -> None:
    files = []
    for relative in _manifest_paths(prepared, tables):
        path, normalized = _output_file(root, relative, "manifest artifact")
        files.append({"path": normalized, "sha256": sha256_file(path)})
    write_json(
        root / "evidence/manifest.json",
        {
            "schema_version": "scientific-evidence-manifest/v1",
            "case_id": case_id,
            "renderer_sha256": sha256_file(Path(__file__).resolve()),
            "files": files,
        },
    )


def _expected_accessibility(prepared: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema_version": "scientific-accessibility/v1",
        "palette": list(PALETTE),
        "figures": [
            {
                "figure_id": item["figure_id"],
                "background": "white",
                "minimum_intended_font_pt": item["export"]["min_font_pt"],
                "export_width_in": item["export"]["width_in"],
                "placement_width_in": item["export"]["placement_width_in"],
                "placement_scale": item["export"]["placement_scale"],
                "effective_min_font_pt": item["export"]["effective_min_font_pt"],
                "font_families": list(item["export"]["font_families"]),
                **({
                    "scatter_alpha": item["plot_data"]["alpha"],
                    "unique_xy_count": item["statistics"]["unique_xy_count"],
                    "coincident_extra_rows": item["statistics"]["coincident_extra_rows"],
                } if item["kind"] == "scatter" else {}),
                **({
                    "heatmap_cmap": item["statistics"]["cmap"],
                    "minimum_annotation_contrast_ratio": item["statistics"]["min_contrast_ratio"],
                } if item["kind"] == "heatmap" else {}),
                "group_encoding": _encoding_json(item["styles"]),
                "redundant_group_encoding": item["kind"] in {"scatter", "line", "boxplot"},
                "editable_svg_text": "svg" in item["export"]["formats"],
                "trueType_pdf_fonts_requested": "pdf" in item["export"]["formats"],
                "caption": f"captions/{item['figure_id']}.md",
            }
            for item in prepared
        ],
        "checks": [
            "white background",
            "minimum intended font size",
            "declared placement width, placement scale and effective minimum font size; explicit placements below 7 pt are blocking",
            "per-cell heatmap black/white contrast selection from actual cividis sRGB backgrounds",
            "redundant marker/line-style group encodings where grouped",
            "editable SVG text when requested",
            "missing Matplotlib glyph warnings are blocking",
        ],
        "not_certified": [
            "complete WCAG compliance",
            "every color-vision deficiency and grayscale condition",
            "journal acceptance",
            "complete PDF font embedding, substitution or Unicode coverage certification",
        ],
    }


def _expected_run_log(case_id: str, tables: dict[str, Table], prepared: list[dict[str, Any]]) -> str:
    lines = ["command=render", f"case_id={case_id}", f"spec_version={SPEC_VERSION}", "network_used=false"]
    for table in tables.values():
        lines.append(f"source={table.source_id} path={table.relative_path} sha256={table.sha256} rows={table.profile['row_count']} columns={table.profile['column_count']}")
    for item in prepared:
        lines.append(f"figure={item['figure_id']} kind={item['kind']} formats={','.join(item['export']['formats'])} excluded_invalid={len(item['excluded_invalid'])}")
    lines.append("status=partial (audit required before completion)")
    return "\n".join(lines) + "\n"


def _profile(case_path: Path, spec_path: Path) -> None:
    """Print a deterministic sources-only profile without preparing figures."""
    _, spec, case_id = _case_and_spec(case_path, spec_path)
    tables = load_sources(case_path, spec)
    _source_snapshot_paths(tables)
    profile = {
        "schema_version": "scientific-viz-profile/v1",
        "case_id": case_id,
        "sources": [_source_public(tables[key]) for key in sorted(tables)],
    }
    _assert_no_machine_paths(profile)
    sys.stdout.buffer.write(json_bytes(profile))


def _plan(case_path: Path, spec_path: Path) -> None:
    """Preflight preparation and delivery responsibilities without exporting."""
    case, spec, case_id = _case_and_spec(case_path, spec_path)
    contract = output_contract(case_path, case)
    _assert_reproduction_publication_inputs(spec, contract)
    schema = contract.schema
    acceptance = _compile_acceptance(spec)
    effective_required = _effective_required_files(contract, acceptance)
    tables = load_sources(case_path, spec)
    _source_snapshot_paths(tables)
    prepared = prepare_all(spec, tables)
    _validate_output_path_identities(prepared, tables, effective_required)

    figure_summaries = []
    for item in prepared:
        _assert_no_machine_paths(caption_for(item))
        figure_summaries.append(
            {
                "figure_id": item["figure_id"],
                "kind": item["kind"],
                "source": item["source"],
                "effective_mapping": _effective_mapping(item),
                "filters": copy.deepcopy(item["filters"]),
                "export": copy.deepcopy(item["export"]),
            }
        )

    render_generated = sorted(
        set(_manifest_paths(prepared, tables))
        | {"evidence/manifest.json", "result.json"}
    )
    audit_generated = [AUDIT_REPORT_PATH]
    agent_required = sorted(
        set(effective_required) - set(render_generated) - set(audit_generated)
    )
    predicted_deliverables = _deliverable_paths(
        prepared, tables, effective_required, schema
    )
    required_not_enumerated = sorted(
        set(effective_required) - set(predicted_deliverables)
    )
    virtual_documents = _acceptance_virtual_documents(spec, case_id, prepared)
    deferred_acceptance = sorted(
        {item["path"] for item in acceptance["requirements"]} - set(virtual_documents)
    )
    acceptance_report = _evaluate_acceptance(
        acceptance,
        documents=virtual_documents,
        deferred_paths=deferred_acceptance,
    )

    # This probe reuses the real projection/status logic only for top-level key
    # availability and explicit unknown values.  It is not a generated result,
    # and its deliberately empty nested values are never emitted or validated.
    projection_probe = {
        "case_id": case_id,
        "status": "partial",
        "figures": [],
        "deliverables": predicted_deliverables,
        "sources": [],
        "analysis": {},
        "uncertainty": [],
        "changes": [],
        "environment": "evidence/environment.json",
        "artifacts": _core_artifacts(),
    }
    projected = _project_result(
        projection_probe, schema, spec.get("result_values")
    )
    required_result_fields = schema.get("required", []) if schema is not None else []
    missing_result_values = sorted(
        key for key in required_result_fields if key not in projected
    )

    explicit_values = spec.get("result_values")
    explicit_values = {} if explicit_values is None else explicit_values
    known_result_fields = set(projection_probe) | set(RESULT_ALIASES)
    result_value_errors: list[str] = []
    if schema is not None:
        properties = schema.get("properties", {})
        properties = properties if isinstance(properties, dict) else {}
        additional = schema.get("additionalProperties")
        for key in sorted(explicit_values):
            if key in known_result_fields:
                continue  # Built-in conflicts were rejected by _project_result.
            value_schema = properties.get(key)
            if value_schema is None and isinstance(additional, dict):
                value_schema = additional
            if value_schema is not None:
                result_value_errors.extend(
                    validate_schema(explicit_values[key], value_schema, f"$.{key}")
                )

    completion_blockers = [
        f"agent must supply required file: {path}" for path in agent_required
    ]
    completion_blockers.extend(
        f"missing required result value: {key}" for key in missing_result_values
    )
    completion_blockers.extend(
        f"invalid explicit result value: {error}" for error in result_value_errors
    )
    for requirement_result in acceptance_report["results"]:
        if requirement_result["status"] == "failed":
            completion_blockers.append(
                f"requirement {requirement_result['id']} failed: {requirement_result.get('code', 'REQUIREMENT_FAILED')}"
            )
        elif requirement_result["status"] == "not_checked":
            completion_blockers.append(
                f"requirement {requirement_result['id']} deferred: {requirement_result['path']}"
            )
    plan = {
        "schema_version": "scientific-viz-plan/v1",
        "case_id": case_id,
        "render_ready": acceptance_report["status"] != "failed",
        "completion_blockers": sorted(completion_blockers),
        "figures": figure_summaries,
        "render_generated": render_generated,
        "audit_generated": audit_generated,
        "agent_required": agent_required,
        "predicted_deliverables": predicted_deliverables,
        "required_not_enumerated": required_not_enumerated,
        "missing_result_values": missing_result_values,
        "result_value_errors": result_value_errors,
        "acceptance": acceptance_report,
        "deferred": [
            "real figure exports and all generated-file hashes",
            "full generated-result JSON Schema audit",
            "font, export-format, and byte-for-byte reproduction checks",
            "visual quality, scientific validity, and causal interpretation review",
        ] + [
            f"acceptance requirement {item['id']}: {item['path']}"
            for item in acceptance_report["results"] if item["status"] == "not_checked"
        ],
    }
    _assert_no_machine_paths(plan)
    sys.stdout.buffer.write(json_bytes(plan))
    _raise_acceptance_failure(acceptance_report)


def _render(case_path: Path, spec_path: Path, output: Path) -> None:
    _ensure_output_available(output)
    case, spec, case_id = _case_and_spec(case_path, spec_path)
    # Parse and recursively inspect the contract during render too: unsupported
    # constraints must never be silently deferred or ignored.
    contract = output_contract(case_path, case)
    _assert_reproduction_publication_inputs(spec, contract)
    schema = contract.schema
    acceptance = _compile_acceptance(spec)
    effective_required = _effective_required_files(contract, acceptance)
    case_hash = sha256_file(case_path)
    spec_hash = sha256_file(spec_path)
    tables = load_sources(case_path, spec)
    # Validate every snapshot destination before creating any output, including
    # sources declared in FigureSpec but not referenced by a figure.
    _source_snapshot_paths(tables)
    prepared = prepare_all(spec, tables)
    _validate_output_path_identities(prepared, tables, effective_required)
    virtual_documents = _acceptance_virtual_documents(spec, case_id, prepared)
    preflight_report = _evaluate_acceptance(
        acceptance,
        documents=virtual_documents,
        deferred_paths=sorted(
            {item["path"] for item in acceptance["requirements"]} - set(virtual_documents)
        ),
    )
    _raise_acceptance_failure(preflight_report)
    render_generated = set(_manifest_paths(prepared, tables)) | {"evidence/manifest.json", "result.json"}
    agent_required = sorted(set(effective_required) - render_generated - {AUDIT_REPORT_PATH})
    parent = output.resolve().parent
    parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".scientific-viz-render-", dir=str(parent)))
    committed = False
    try:
        contract_snapshot = staging / "evidence/output-contract.json"
        contract_snapshot.parent.mkdir(parents=True, exist_ok=True)
        contract_snapshot.write_bytes(contract.normalized)
        plot_data = {"schema_version": "scientific-plot-data/v1", "case_id": case_id, "figures": {item["figure_id"]: item["plot_data"] for item in prepared}}
        statistics = {"schema_version": "scientific-statistics/v1", "case_id": case_id, "figures": {item["figure_id"]: item["statistics"] for item in prepared}}
        ledger = public_ledger(prepared, case_id)
        write_json(staging / "tables/plot-data.json", plot_data)
        write_json(staging / "tables/statistics.json", statistics)
        write_json(staging / "evidence/visual-ledger.json", ledger)
        result_figures: list[dict[str, Any]] = []
        provenance_figures: list[dict[str, Any]] = []
        for item in prepared:
            outputs = render_figure(item, staging)
            caption_relative = f"captions/{item['figure_id']}.md"
            caption_path = staging / caption_relative
            caption_path.parent.mkdir(parents=True, exist_ok=True)
            caption_text = caption_for(item)
            _assert_no_machine_paths(caption_text)
            caption_path.write_text(caption_text, encoding="utf-8", newline="\n")
            result_figures.append(
                {
                    "figure_id": item["figure_id"],
                    "kind": item["kind"],
                    "title": item["title"],
                    "source": item["source"],
                    "files": {fmt: data["path"] for fmt, data in outputs.items()},
                    "sha256": {fmt: data["sha256"] for fmt, data in outputs.items()},
                    "caption": caption_relative,
                }
            )
            provenance_figures.append(
                {
                    "figure_id": item["figure_id"],
                    "kind": item["kind"],
                    "source": item["source"],
                    "export": item["export"],
                    "outputs": [{"format": fmt, "path": data["path"], "sha256": data["sha256"]} for fmt, data in outputs.items()],
                    "caption": {"path": caption_relative, "sha256": sha256_file(caption_path)},
                }
            )
        sources_public = [_source_public(tables[key]) for key in sorted(tables)]
        provenance = {
            "schema_version": "scientific-provenance/v1",
            "case_id": case_id,
            "case_file": case_path.name,
            "case_sha256": case_hash,
            "figure_spec_file": spec_path.name,
            "figure_spec_sha256": spec_hash,
            "renderer_file": "scientific_viz.py",
            "renderer_sha256": sha256_file(Path(__file__).resolve()),
            "output_contract": _contract_provenance(contract),
            "sources": sources_public,
            "figures": provenance_figures,
            "path_convention": "Source paths are relative to the case file; artifact paths are relative to output.",
        }
        write_json(staging / "evidence/provenance.json", provenance)
        environment = _environment()
        write_json(staging / "evidence/environment.json", environment)
        accessibility = _expected_accessibility(prepared)
        write_json(staging / "evidence/accessibility.json", accessibility)
        run_log = _expected_run_log(case_id, tables, prepared)
        _assert_no_machine_paths(run_log)
        (staging / "evidence/run.log").write_text(run_log, encoding="utf-8", newline="\n")
        _copy_reproduction_inputs(staging, case_path, spec_path, tables)
        write_json(
            staging / REPRODUCTION_PATH,
            _expected_reproduction(case_path, spec_path, case_id, tables, prepared),
        )
        excluded_total = sum(len(item["excluded_invalid"]) for item in prepared)
        canonical_result = {
            "case_id": case_id,
            "status": "partial",
            "figures": result_figures,
            "deliverables": _deliverable_paths(prepared, tables, effective_required, schema),
            "sources": [{key: value for key, value in source.items() if key != "profile"} for source in sources_public],
            "analysis": {
                "figure_count": len(prepared),
                "plot_data": "tables/plot-data.json",
                "statistics": "tables/statistics.json",
                "visual_ledger": "evidence/visual-ledger.json",
                "authorized_invalid_exclusions": excluded_total,
                "summary": "Figures and statistics were generated from the hashed local sources; audit is required for completion.",
            },
            "uncertainty": [
                "Rendering validates data-to-figure consistency, not experimental design, causality or unspecified journal compliance.",
                "Completion is permitted only after a successful independent source-recomputing audit; prior to that audit the status is partial.",
            ],
            "changes": [
                {"kind": "generated", "description": f"Created {len(prepared)} figure(s), structured statistics, captions and evidence from local source files."},
                {"kind": "invalid_value_exclusion", "authorized_rows": excluded_total, "description": "All authorized exclusions are identified by source row ID in captions and visual-ledger.json; no implicit cleaning was applied."},
            ],
            "environment": "evidence/environment.json",
            "artifacts": _core_artifacts(),
        }
        _write_manifest(staging, prepared, tables, case_id)
        result = _project_result(canonical_result, schema, spec.get("result_values"))
        write_json(staging / "result.json", result)
        for table in tables.values():
            source_path, _ = _case_relative_file(case_path, table.adapter["path"], f"sources.{table.source_id}.path")
            if sha256_file(source_path) != table.sha256:
                raise VizError("SOURCE_CHANGED", f"Source {table.source_id} changed during rendering")
        if sha256_file(case_path) != case_hash or sha256_file(spec_path) != spec_hash:
            raise VizError("INPUT_CHANGED", "Case or figure specification changed during rendering")
        if not _same_bytes(staging / RENDERER_COPY_PATH, Path(__file__).resolve()):
            raise VizError("RENDERER_CHANGED", "The running renderer file changed during rendering")
        if not _same_bytes(staging / REPRODUCE_COPY_PATH, Path(__file__).resolve()):
            raise VizError("REPRODUCTION_COPY", "code/reproduce.py is not byte-exact with the running renderer")
        if not _same_bytes(staging / SPEC_COPY_PATH, spec_path):
            raise VizError("INPUT_CHANGED", "The figure specification copy differs from the current input specification")
        # Re-read every available asserted artifact from staging.  Final result
        # semantics and Agent-supplied files remain honestly deferred to audit.
        staging_report = _evaluate_acceptance(
            acceptance,
            output=staging,
            deferred_paths=set(agent_required) | {"result.json"},
        )
        _raise_acceptance_failure(staging_report)
        _ensure_output_available(output)
        if output.exists():
            output.rmdir()  # only an already checked empty directory
        os.replace(staging, output)
        committed = True
    finally:
        if not committed and staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


# ---------------------------------------------------------------------------
# Audit: reload actual sources, recompute, and inspect real exported files


AUDIT_CHECK_IDS = [
    "input_and_provenance",
    "source_hashes",
    "independent_recomputation",
    "result_references",
    "required_files",
    "figure_file_integrity",
    "output_contract",
    "task_requirements",
]


def _checked(check_id: str, detail: str) -> dict[str, str]:
    return {"id": check_id, "status": "checked", "detail": detail}


def _report(
    case_id: str,
    checks: list[dict[str, str]],
    failure: VizError | None,
    acceptance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    completed = {item["id"] for item in checks}
    all_checks = list(checks)
    if failure is not None:
        for check_id in AUDIT_CHECK_IDS:
            if check_id not in completed:
                all_checks.append({"id": check_id, "status": "not_checked", "detail": "Not reached because an earlier blocking audit check failed."})
    all_checks.extend(
        [
            {"id": "experimental_and_causal_validity", "status": "not_checked", "detail": "Outside the guarantees of this deterministic figure audit."},
            {"id": "unspecified_journal_compliance", "status": "not_checked", "detail": "No unspecified journal requirements are inferred or certified."},
        ]
    )
    counts = {status: sum(1 for item in all_checks if item["status"] == status) for status in ("checked", "failed", "not_checked")}
    report: dict[str, Any] = {
        "schema_version": REPORT_VERSION,
        "case_id": case_id,
        "status": "failed" if failure else "checked",
        "checks": all_checks,
        "summary": counts,
        "deterministic": True,
    }
    if acceptance is not None:
        report["acceptance"] = acceptance
    if failure:
        report["error"] = {"code": failure.code, "message": _safe_message(failure.message)}
    return report


def _load_output_json(output: Path, relative: str, label: str) -> Any:
    path, _ = _output_file(output, relative, label)
    return load_json(path, label)


def _expected_public_figure_data(prepared: list[dict[str, Any]], case_id: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    return (
        {"schema_version": "scientific-plot-data/v1", "case_id": case_id, "figures": {item["figure_id"]: item["plot_data"] for item in prepared}},
        {"schema_version": "scientific-statistics/v1", "case_id": case_id, "figures": {item["figure_id"]: item["statistics"] for item in prepared}},
        public_ledger(prepared, case_id),
    )


def _assert_same_json(actual: Any, expected: Any, label: str) -> None:
    if not _json_equal(actual, expected):
        raise VizError("RECOMPUTATION_MISMATCH", f"{label} differs from an independent reload and recomputation of the actual sources")


def _audit_reproduction(
    case_path: Path,
    spec_path: Path,
    output: Path,
    case_id: str,
    tables: dict[str, Table],
    prepared: list[dict[str, Any]],
) -> None:
    code_copy, _ = _output_file(output, RENDERER_COPY_PATH, "reproduction renderer copy")
    if not _same_bytes(code_copy, Path(__file__).resolve()):
        raise VizError("RENDERER_TAMPER", "output/code/scientific_viz.py differs byte-for-byte from the running renderer")
    reproduce_copy, _ = _output_file(output, REPRODUCE_COPY_PATH, "unified reproduce entrypoint")
    if not _same_bytes(reproduce_copy, Path(__file__).resolve()) or not _same_bytes(reproduce_copy, code_copy):
        raise VizError("REPRODUCE_TAMPER", "output/code/reproduce.py must be byte-for-byte identical to code/scientific_viz.py and the running renderer")
    spec_copy, _ = _output_file(output, SPEC_COPY_PATH, "reproduction figure specification copy")
    if not _same_bytes(spec_copy, spec_path):
        raise VizError("INPUT_TAMPER", "output/code/figure_spec.json differs byte-for-byte from the current input specification")
    snapshots = _source_snapshot_paths(tables)
    for source_id in sorted(tables):
        snapshot, normalized = _output_file(output, snapshots[source_id], f"source snapshot {source_id}")
        actual_source, _ = _case_relative_file(
            case_path, tables[source_id].adapter["path"], f"sources.{source_id}.path"
        )
        if not _same_bytes(snapshot, actual_source):
            raise VizError("SOURCE_TAMPER", f"Source snapshot differs byte-for-byte from the actual source for {source_id}: {normalized}")
    reproduction_path, _ = _output_file(output, REPRODUCTION_PATH, "reproduction record")
    try:
        actual_reproduction = reproduction_path.read_bytes()
    except OSError as exc:
        raise VizError("REPRODUCTION_MISMATCH", f"Cannot read reproduction.json: {_safe_message(str(exc))}") from exc
    expected_reproduction = json_bytes(
        _expected_reproduction(case_path, spec_path, case_id, tables, prepared)
    )
    if actual_reproduction != expected_reproduction:
        raise VizError("REPRODUCTION_MISMATCH", "reproduction.json differs from the current inputs, runtime record and source snapshot bindings")


def _audit_png(path: Path, export: dict[str, Any], figure_id: str) -> str:
    try:
        with Image.open(path) as image:
            image.load()
            if image.format != "PNG":
                raise VizError("PNG_INVALID", f"Figure {figure_id} is not a PNG")
            width_px, height_px = image.size
            # FigureCanvasAgg uses integer canvas extents (truncation of the
            # floating-point inch*dpi bbox), not tight-bbox expansion or rounding.
            expected = (int(export["width_in"] * export["dpi"]), int(export["height_in"] * export["dpi"]))
            if (width_px, height_px) != expected:
                raise VizError("PNG_SIZE", f"Figure {figure_id} PNG pixels are {width_px}x{height_px}; expected {expected[0]}x{expected[1]}")
            dpi = image.info.get("dpi")
            if not dpi or len(dpi) != 2 or not all(math.isfinite(float(item)) for item in dpi):
                raise VizError("PNG_DPI", f"Figure {figure_id} PNG lacks finite resolution metadata")
            if any(abs(float(item) - export["dpi"]) > 0.6 for item in dpi):
                raise VizError("DPI_TOO_LOW" if min(float(item) for item in dpi) < export["dpi"] else "PNG_DPI", f"Figure {figure_id} PNG metadata dpi={tuple(round(float(item), 3) for item in dpi)}; expected {export['dpi']}")
            physical = (width_px / float(dpi[0]), height_px / float(dpi[1]))
            if abs(physical[0] - export["width_in"]) > 0.01 or abs(physical[1] - export["height_in"]) > 0.01:
                raise VizError("PNG_PHYSICAL_SIZE", f"Figure {figure_id} PNG physical dimensions do not match the specification")
            rgb = image.convert("RGB")
            extrema = rgb.getextrema()
            if all(low == high for low, high in extrema):
                raise VizError("PNG_EMPTY", f"Figure {figure_id} PNG is a blank single-color image")
            return f"{width_px}x{height_px}px at {float(dpi[0]):.3f}x{float(dpi[1]):.3f}dpi"
    except VizError:
        raise
    except Exception as exc:
        raise VizError("PNG_INVALID", f"Figure {figure_id} PNG cannot be reopened: {_safe_message(str(exc))}") from exc


def _audit_svg(path: Path, export: dict[str, Any], figure_id: str) -> str:
    import xml.etree.ElementTree as ET

    try:
        tree = ET.parse(path)
        root = tree.getroot()
        if not root.tag.endswith("svg"):
            raise VizError("SVG_INVALID", f"Figure {figure_id} SVG root is not svg")
        texts = [node for node in root.iter() if node.tag.endswith("text")]
        if not texts or not any("".join(node.itertext()).strip() for node in texts):
            raise VizError("SVG_TEXT", f"Figure {figure_id} SVG has no editable text elements; scientific text must not be converted only to paths")
        width = root.attrib.get("width", "")
        height = root.attrib.get("height", "")
        expected_width = export["width_in"] * 72
        expected_height = export["height_in"] * 72
        number = re.compile(r"^([0-9.]+)(pt|in)?$")
        width_match = number.match(width)
        height_match = number.match(height)
        if not width_match or not height_match:
            raise VizError("SVG_SIZE", f"Figure {figure_id} SVG lacks parseable physical width/height")
        width_pt = float(width_match.group(1)) * (72 if width_match.group(2) == "in" else 1)
        height_pt = float(height_match.group(1)) * (72 if height_match.group(2) == "in" else 1)
        if abs(width_pt - expected_width) > 0.1 or abs(height_pt - expected_height) > 0.1:
            raise VizError("SVG_SIZE", f"Figure {figure_id} SVG physical dimensions do not match the specification")
        return f"parseable SVG with {len(texts)} editable text elements"
    except VizError:
        raise
    except (ET.ParseError, OSError, ValueError) as exc:
        raise VizError("SVG_INVALID", f"Figure {figure_id} SVG cannot be parsed: {_safe_message(str(exc))}") from exc


def _audit_pdf_font_resources(payload: bytes, figure_id: str) -> str:
    """Check the classic indirect-object Type42 dialect emitted by Matplotlib.

    This deliberately does not claim to parse arbitrary PDF object streams or to
    certify glyph coverage.  Every discovered Type0 font must have a resolvable
    ToUnicode stream and CIDFontType2 -> FontDescriptor -> FontFile2 chain.
    """
    failure_prefix = f"Figure {figure_id} PDF font resources"
    objects: dict[int, bytes] = {}
    object_pattern = re.compile(rb"(?m)^(\d+)\s+(\d+)\s+obj\b[ \t\r\n]*(.*?)\s*endobj", re.DOTALL)
    for match in object_pattern.finditer(payload):
        number = int(match.group(1))
        if int(match.group(2)) != 0:
            raise VizError("PDF_FONT_RESOURCE", failure_prefix + " use a nonzero object generation outside the supported Matplotlib Type42 dialect")
        if number in objects:
            raise VizError("PDF_FONT_RESOURCE", failure_prefix + f" contain duplicate indirect object {number}")
        objects[number] = match.group(3)

    def reference(body: bytes, key: bytes, owner: str) -> int:
        match = re.search(rb"/" + key + rb"\s+(\d+)\s+0\s+R\b", body)
        if not match:
            raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": {owner} lacks an indirect /{key.decode('ascii')} reference")
        number = int(match.group(1))
        if number not in objects:
            raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": {owner} /{key.decode('ascii')} target {number} 0 R is missing")
        return number

    type0_fonts = [
        (number, body)
        for number, body in objects.items()
        if re.search(rb"/Type\s*/Font\b", body) and re.search(rb"/Subtype\s*/Type0\b", body)
    ]
    if not type0_fonts:
        raise VizError(
            "PDF_FONT_RESOURCE",
            failure_prefix + " contain no parseable Type0 font; only the current Matplotlib Type42 classic-object dialect is accepted",
        )
    summaries: list[str] = []
    for font_number, font in type0_fonts:
        base_match = re.search(rb"/BaseFont\s*/([^\s/\[\]<>()]+)", font)
        if not base_match:
            raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": Type0 object {font_number} lacks BaseFont")
        base_font = base_match.group(1).decode("ascii", "replace")
        to_unicode_number = reference(font, b"ToUnicode", f"Type0 object {font_number}")
        if not re.search(rb"\bstream\r?\n", objects[to_unicode_number]):
            raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": ToUnicode object {to_unicode_number} is not a stream")
        descendants_match = re.search(rb"/DescendantFonts\s*\[(.*?)\]", font, re.DOTALL)
        if not descendants_match:
            raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": Type0 object {font_number} lacks DescendantFonts")
        descendant_numbers = [int(item) for item in re.findall(rb"(\d+)\s+0\s+R\b", descendants_match.group(1))]
        if not descendant_numbers:
            raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": Type0 object {font_number} has no descendant font reference")
        font_file_numbers: list[int] = []
        for descendant_number in descendant_numbers:
            if descendant_number not in objects:
                raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": descendant font object {descendant_number} is missing")
            descendant = objects[descendant_number]
            if not re.search(rb"/Subtype\s*/CIDFontType2\b", descendant):
                raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": descendant object {descendant_number} is not CIDFontType2")
            descriptor_number = reference(descendant, b"FontDescriptor", f"CIDFontType2 object {descendant_number}")
            descriptor = objects[descriptor_number]
            if not re.search(rb"/Type\s*/FontDescriptor\b", descriptor):
                raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": object {descriptor_number} is not a FontDescriptor")
            font_file_number = reference(descriptor, b"FontFile2", f"FontDescriptor object {descriptor_number}")
            font_file = objects[font_file_number]
            if not re.search(rb"/Length1\s+\d+\b", font_file) or not re.search(rb"\bstream\r?\n", font_file):
                raise VizError("PDF_FONT_RESOURCE", failure_prefix + f": FontFile2 object {font_file_number} lacks Length1 or a stream")
            font_file_numbers.append(font_file_number)
        summaries.append(
            f"BaseFont={base_font} [subset={'yes' if '+' in base_font else 'no'}; Type0 object {font_number}; "
            f"CIDFontType2; FontFile2 object(s) {','.join(str(item) for item in font_file_numbers)} with embedded stream resource; "
            f"ToUnicode object {to_unicode_number} with stream resource]"
        )
    return "; ".join(summaries)


def _audit_pdf(path: Path, export: dict[str, Any], figure_id: str) -> str:
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise VizError("PDF_INVALID", f"Figure {figure_id} PDF cannot be read: {_safe_message(str(exc))}") from exc
    if not payload.startswith(b"%PDF-"):
        raise VizError("PDF_INVALID", f"Figure {figure_id} PDF header is missing")
    pages = len(re.findall(rb"/Type\s*/Page(?!s)\b", payload))
    if pages != 1:
        raise VizError("PDF_PAGES", f"Figure {figure_id} PDF must contain exactly one page marker")
    if b"%%EOF" not in payload[-2048:] or not re.search(rb"startxref\s+\d+\s+%%EOF\s*$", payload[-4096:]):
        raise VizError("PDF_INVALID", f"Figure {figure_id} PDF lacks a terminal startxref/EOF sequence")
    if not re.search(rb"(?:^|[\r\n])xref[\r\n]", payload) or b"trailer" not in payload:
        raise VizError("PDF_INVALID", f"Figure {figure_id} PDF lacks xref/trailer structure")
    media = re.search(rb"/MediaBox\s*\[\s*0(?:\.0+)?\s+0(?:\.0+)?\s+([0-9.]+)\s+([0-9.]+)\s*\]", payload)
    if not media:
        raise VizError("PDF_SIZE", f"Figure {figure_id} PDF lacks a parseable MediaBox")
    width, height = float(media.group(1)), float(media.group(2))
    if abs(width - export["width_in"] * 72) > 0.2 or abs(height - export["height_in"] * 72) > 0.2:
        raise VizError("PDF_SIZE", f"Figure {figure_id} PDF MediaBox does not match physical dimensions")
    font_resources = _audit_pdf_font_resources(payload, figure_id)
    return (
        "PDF signature, xref, trailer, startxref/EOF, MediaBox and one page checked; "
        "Type42 font resource chains checked: " + font_resources
    )


def _validate_provenance_figures(provenance: dict[str, Any], prepared: list[dict[str, Any]]) -> None:
    saved_figures = provenance.get("figures")
    expected = {item["figure_id"]: item for item in prepared}
    if not isinstance(saved_figures, list) or len(saved_figures) != len(prepared):
        raise VizError("PROVENANCE_INVALID", "provenance.figures must contain exactly one entry per specified figure")
    ids = [item.get("figure_id") if isinstance(item, dict) else None for item in saved_figures]
    if len(set(ids)) != len(ids) or set(ids) != set(expected):
        raise VizError("PROVENANCE_INVALID", "provenance figure IDs must be unique, complete and exactly match FigureSpec")
    for saved in saved_figures:
        figure_id = saved["figure_id"]
        item = expected[figure_id]
        if saved.get("kind") != item["kind"] or saved.get("source") != item["source"] or saved.get("export") != item["export"]:
            raise VizError("PROVENANCE_INVALID", f"Figure mapping/export differs from provenance for {figure_id}")
        formats = item["export"]["formats"]
        outputs = saved.get("outputs")
        if not isinstance(outputs, list) or len(outputs) != len(formats):
            raise VizError("PROVENANCE_INVALID", f"Figure output list is incomplete for {figure_id}")
        output_formats = [entry.get("format") if isinstance(entry, dict) else None for entry in outputs]
        if len(set(output_formats)) != len(output_formats) or set(output_formats) != set(formats):
            raise VizError("PROVENANCE_INVALID", f"Figure output formats must be unique and complete for {figure_id}")
        for entry in outputs:
            expected_path = f"figures/{figure_id}.{entry['format']}"
            if entry.get("path") != expected_path:
                raise VizError("FIGURE_PATH", f"Unexpected output path for figure {figure_id}: {entry.get('path')}")
        caption = saved.get("caption")
        if not isinstance(caption, dict) or caption.get("path") != f"captions/{figure_id}.md":
            raise VizError("PROVENANCE_INVALID", f"Caption reference differs from provenance for {figure_id}")


def _expected_provenance(
    case_path: Path,
    spec_path: Path,
    output: Path,
    case_id: str,
    contract: OutputContract,
    tables: dict[str, Table],
    prepared: list[dict[str, Any]],
) -> dict[str, Any]:
    figures = []
    for item in prepared:
        figure_id = item["figure_id"]
        outputs = []
        for fmt in item["export"]["formats"]:
            relative = f"figures/{figure_id}.{fmt}"
            path, _ = _output_file(output, relative, "expected provenance figure")
            outputs.append({"format": fmt, "path": relative, "sha256": sha256_file(path)})
        caption_relative = f"captions/{figure_id}.md"
        caption_path, _ = _output_file(output, caption_relative, "expected provenance caption")
        figures.append(
            {
                "figure_id": figure_id,
                "kind": item["kind"],
                "source": item["source"],
                "export": item["export"],
                "outputs": outputs,
                "caption": {"path": caption_relative, "sha256": sha256_file(caption_path)},
            }
        )
    return {
        "schema_version": "scientific-provenance/v1",
        "case_id": case_id,
        "case_file": case_path.name,
        "case_sha256": sha256_file(case_path),
        "figure_spec_file": spec_path.name,
        "figure_spec_sha256": sha256_file(spec_path),
        "renderer_file": "scientific_viz.py",
        "renderer_sha256": sha256_file(Path(__file__).resolve()),
        "output_contract": _contract_provenance(contract),
        "sources": [_source_public(tables[key]) for key in sorted(tables)],
        "figures": figures,
        "path_convention": "Source paths are relative to the case file; artifact paths are relative to output.",
    }


def _audit_result_references(
    output: Path,
    result: dict[str, Any],
    tables: dict[str, Table],
    prepared: list[dict[str, Any]],
    required_files: list[str],
    schema: dict[str, Any] | None,
) -> None:
    """Audit only public fields that exist; internal evidence stays separate."""
    _assert_no_machine_paths(result)
    if "sources" in result:
        sources = result["sources"]
        if not isinstance(sources, list) or len(sources) != len(tables):
            raise VizError("RESULT_REFERENCE", "result.json sources must be a complete array")
        ids = [item.get("source_id") if isinstance(item, dict) else None for item in sources]
        if len(set(ids)) != len(ids) or set(ids) != set(tables):
            raise VizError("RESULT_REFERENCE", "result.json source IDs must be unique and complete")
        for source in sources:
            table = tables[source["source_id"]]
            if "sha256" in source and source.get("sha256") != table.sha256:
                raise VizError("RESULT_REFERENCE", f"result.json source hash mismatch for {table.source_id}")
            if "path" in source and source.get("path") != table.relative_path:
                raise VizError("RESULT_REFERENCE", f"result.json source path mismatch for {table.source_id}")

    expected = {item["figure_id"]: item for item in prepared}
    if "figures" in result:
        figures = result["figures"]
        if not isinstance(figures, list) or len(figures) != len(prepared):
            raise VizError("RESULT_REFERENCE", "result.json figures must contain exactly one entry per specified figure")
        ids = [item.get("figure_id") if isinstance(item, dict) else None for item in figures]
        if len(set(ids)) != len(ids) or set(ids) != set(expected):
            raise VizError("RESULT_REFERENCE", "result.json figure IDs must be unique, complete and exactly match FigureSpec")
        for figure in figures:
            figure_id = figure["figure_id"]
            item = expected[figure_id]
            formats = item["export"]["formats"]
            if any(key in figure and figure.get(key) != item[key] for key in ("kind", "title", "source")):
                raise VizError("RESULT_REFERENCE", f"result.json figure mapping mismatch for {figure_id}")
            files = figure.get("files")
            hashes = figure.get("sha256")
            if files is not None and (not isinstance(files, dict) or set(files) != set(formats)):
                raise VizError("RESULT_REFERENCE", f"result.json figure file formats must be unique and complete for {figure_id}")
            if hashes is not None and (not isinstance(hashes, dict) or set(hashes) != set(formats)):
                raise VizError("RESULT_REFERENCE", f"result.json figure hash formats must be unique and complete for {figure_id}")
            for fmt in formats:
                expected_path = f"figures/{figure_id}.{fmt}"
                supplied_path = files.get(fmt) if isinstance(files, dict) else expected_path
                path, normalized = _output_file(output, supplied_path, f"result figure {figure_id} {fmt}")
                if normalized != expected_path:
                    raise VizError("RESULT_REFERENCE", f"result.json path mismatch for {figure_id} {fmt}")
                if isinstance(hashes, dict) and hashes.get(fmt) != sha256_file(path):
                    raise VizError("FIGURE_HASH", f"result.json figure hash mismatch for {normalized}")
            if "caption" in figure:
                expected_caption = f"captions/{figure_id}.md"
                caption, normalized_caption = _output_file(output, figure.get("caption"), f"result caption {figure_id}")
                if normalized_caption != expected_caption:
                    raise VizError("RESULT_REFERENCE", f"Caption path mismatch for {figure_id}")
                # Its expected content was independently recomputed earlier.
                sha256_file(caption)

    if "deliverables" in result:
        deliverables = result["deliverables"]
        if not isinstance(deliverables, list) or any(not isinstance(item, str) for item in deliverables):
            raise VizError("RESULT_REFERENCE", "result.json deliverables must be an array of output-relative paths")
        normalized = []
        for item in deliverables:
            safe_item = _safe_output_relative(item, "result deliverable")
            # Only the audit's own contract-required report may be absent during
            # the first audit.  It is really written before a successful return;
            # every other listed deliverable must already be a real file.
            defer_self_report = safe_item == AUDIT_REPORT_PATH and AUDIT_REPORT_PATH in required_files
            _, normalized_item = _output_file(
                output, safe_item, "result deliverable", must_exist=not defer_self_report
            )
            normalized.append(normalized_item)
        expected_deliverables = _deliverable_paths(prepared, tables, required_files, schema)
        if len(normalized) != len(expected_deliverables) or len(set(normalized)) != len(normalized) or set(normalized) != set(expected_deliverables):
            raise VizError("RESULT_REFERENCE", "result.json deliverables must be unique and exactly match the schema-bounded deterministic priority selection; omitted optional evidence remains mandatory on disk and in the manifest")

    if "environment" in result:
        if result["environment"] != "evidence/environment.json":
            raise VizError("RESULT_REFERENCE", "result.environment must exactly reference evidence/environment.json")
        _output_file(output, result["environment"], "result.environment")
    if "analysis" in result:
        analysis = result["analysis"]
        if not isinstance(analysis, dict):
            raise VizError("RESULT_REFERENCE", "result.analysis must be an object when present")
        analysis_paths = {
            "plot_data": "tables/plot-data.json",
            "statistics": "tables/statistics.json",
            "visual_ledger": "evidence/visual-ledger.json",
        }
        for key, expected_path in analysis_paths.items():
            if key not in analysis:
                continue
            _, normalized = _output_file(output, analysis.get(key), f"result.analysis.{key}")
            if normalized != expected_path:
                raise VizError("RESULT_REFERENCE", f"result.analysis.{key} must reference {expected_path}")
    artifacts = result.get("artifacts", {})
    if not isinstance(artifacts, dict):
        raise VizError("RESULT_REFERENCE", "result.artifacts must be an object when present")
    for key, expected_path in _core_artifacts().items():
        if key in artifacts:
            _, normalized = _output_file(output, artifacts[key], f"result.artifacts.{key}")
            if normalized != expected_path:
                raise VizError("RESULT_REFERENCE", f"result.artifacts.{key} must reference {expected_path}")
    for field in ("uncertainty", "changes", "change_records"):
        if field in result and not isinstance(result[field], list):
            raise VizError("RESULT_REFERENCE", f"result.{field} must be an array when present")


def _audit_manifest(
    output: Path, case_id: str, prepared: list[dict[str, Any]], tables: dict[str, Table]
) -> None:
    manifest = _require_mapping(_load_output_json(output, "evidence/manifest.json", "manifest.json"), "manifest")
    if manifest.get("schema_version") != "scientific-evidence-manifest/v1" or manifest.get("case_id") != case_id:
        raise VizError("MANIFEST_INVALID", "Evidence manifest version/case_id mismatch")
    if manifest.get("renderer_sha256") != sha256_file(Path(__file__).resolve()):
        raise VizError("RENDERER_TAMPER", "Evidence manifest renderer hash differs from the running renderer")
    entries = manifest.get("files")
    if not isinstance(entries, list):
        raise VizError("MANIFEST_INVALID", "Evidence manifest files must be an array")
    paths = [entry.get("path") if isinstance(entry, dict) else None for entry in entries]
    if len(paths) != len(set(paths)) or set(paths) != set(_manifest_paths(prepared, tables)):
        raise VizError("MANIFEST_INVALID", "Evidence manifest paths must be unique and exactly cover all core evidence, reproduction code/spec/sources, captions and figure outputs")
    for entry in entries:
        path, normalized = _output_file(output, entry.get("path"), "manifest entry")
        if entry.get("sha256") != sha256_file(path):
            raise VizError("MANIFEST_HASH", f"Evidence manifest hash mismatch for {normalized}")


def _terminal_snapshot(path: Path) -> bytes | None:
    try:
        if not path.exists() and not path.is_symlink():
            return None
        return path.read_bytes()
    except OSError as exc:
        raise VizError(
            "TERMINAL_INTEGRITY",
            "Cannot snapshot the existing terminal state: " + _safe_message(str(exc)),
        ) from exc


def _restore_terminal_file(path: Path, previous: bytes | None) -> None:
    """Best-effort primitive used by the two-file transaction, with verification."""
    if previous is None:
        if path.exists() or path.is_symlink():
            path.unlink()
        if path.exists() or path.is_symlink():
            raise OSError("terminal path still exists after absent-state restoration")
        return
    try:
        if path.is_file() and path.read_bytes() == previous:
            return
    except OSError:
        # The atomic restore below may still succeed even if verification read
        # failed; any remaining error is reported to the transaction caller.
        pass
    atomic_write_bytes(path, previous)
    if not path.is_file() or path.read_bytes() != previous:
        raise OSError("terminal bytes differ after restoration")


def _commit_terminal_state(
    output: Path,
    result_payload: bytes | None,
    validation_payload: bytes,
    nonsuccess_payload: bytes | None,
) -> None:
    """Commit result/validation as a small rollback-protected transaction.

    atomic_write_bytes protects each individual file.  This outer transaction
    restores both old byte/existence states if either write or an injected
    interruption fails.  A rollback failure is never reported as success.
    """
    result_path = output / "result.json"
    validation_path = output / AUDIT_REPORT_PATH
    previous = {
        "result": (result_path, _terminal_snapshot(result_path)),
        "validation": (validation_path, _terminal_snapshot(validation_path)),
    }
    writes = []
    if result_payload is not None:
        writes.append((result_path, result_payload))
    writes.append((validation_path, validation_payload))
    try:
        for path, payload in writes:
            atomic_write_bytes(path, payload)
    except BaseException as exc:
        rollback_failures: list[str] = []
        for label, (path, old_payload) in previous.items():
            try:
                _restore_terminal_file(path, old_payload)
            except BaseException:
                # Continue restoring the other file, and never include raw
                # exception text that could disclose a machine-private path.
                rollback_failures.append(label)
        if rollback_failures:
            if nonsuccess_payload is not None:
                try:
                    atomic_write_bytes(result_path, nonsuccess_payload)
                except BaseException:
                    pass
            raise VizError(
                "TERMINAL_INTEGRITY",
                "Terminal state rollback failed for "
                + " and ".join(rollback_failures)
                + "; best-effort non-success result recovery was attempted",
            ) from exc
        if isinstance(exc, Exception):
            raise VizError(
                "TERMINAL_WRITE",
                "Could not commit result.json/validation.json; both previous terminal states were restored",
            ) from exc
        # KeyboardInterrupt/SystemExit are re-raised only after both states are
        # restored.  The caller can retry without amplifying a partial commit.
        raise


def _audit(case_path: Path, spec_path: Path, output: Path) -> bool:
    case_id = "unknown"
    result: dict[str, Any] | None = None
    schema: dict[str, Any] | None = None
    acceptance: dict[str, Any] | None = None
    acceptance_report: dict[str, Any] | None = None
    checks: list[dict[str, str]] = []
    failure: VizError | None = None
    candidate: dict[str, Any] | None = None
    try:
        case, spec, case_id = _case_and_spec(case_path, spec_path)
        contract = output_contract(case_path, case)
        schema = contract.schema
        if not output.is_dir():
            raise VizError("OUTPUT_NOT_FOUND", "Audit output directory does not exist or is not a directory")
        result = _require_mapping(_load_output_json(output, "result.json", "result.json"), "result.json")
        # Keep this inside the main try so an unsafe raw copy downgrades result
        # and produces a truthful failure report without echoing the secret.
        _assert_reproduction_publication_inputs(spec, contract)
        acceptance = _compile_acceptance(spec)
        effective_required = _effective_required_files(contract, acceptance)
        provenance = _require_mapping(_load_output_json(output, "evidence/provenance.json", "provenance.json"), "provenance")
        if provenance.get("case_id") != case_id or result.get("case_id") != case_id:
            raise VizError("CASE_ID", "Case ID differs across case, specification, provenance and result")
        if provenance.get("case_sha256") != sha256_file(case_path) or provenance.get("figure_spec_sha256") != sha256_file(spec_path):
            raise VizError("INPUT_TAMPER", "Case or figure specification hash differs from provenance")
        if provenance.get("renderer_file") != "scientific_viz.py" or provenance.get("renderer_sha256") != sha256_file(Path(__file__).resolve()):
            raise VizError("RENDERER_TAMPER", "The running renderer identity/hash differs from provenance")
        if provenance.get("output_contract") != _contract_provenance(contract):
            raise VizError("CONTRACT_TAMPER", "External/inline contract path or hash differs from provenance")
        contract_snapshot, _ = _output_file(output, "evidence/output-contract.json", "normalized output contract")
        if contract_snapshot.read_bytes() != contract.normalized:
            raise VizError("CONTRACT_TAMPER", "Current output contract differs from the saved normalized contract snapshot")
        checks.append(_checked("input_and_provenance", "Case/spec/renderer/contract hashes and case_id match provenance; normalized contract snapshot is unchanged."))

        tables = load_sources(case_path, spec)
        provenance_sources = provenance.get("sources")
        if not isinstance(provenance_sources, list) or len(provenance_sources) != len(tables):
            raise VizError("PROVENANCE_INVALID", "provenance.sources must contain exactly one entry per declared source")
        source_ids = [item.get("source_id") if isinstance(item, dict) else None for item in provenance_sources]
        if len(set(source_ids)) != len(source_ids):
            raise VizError("PROVENANCE_INVALID", "provenance source IDs must be unique")
        by_id = {item.get("source_id"): item for item in provenance_sources if isinstance(item, dict)}
        if set(by_id) != set(tables):
            raise VizError("PROVENANCE_INVALID", "Provenance source IDs differ from the figure specification")
        for source_id, table in tables.items():
            saved = by_id[source_id]
            if saved.get("sha256") != table.sha256:
                raise VizError("SOURCE_TAMPER", f"Actual source hash differs from provenance for {source_id}: expected {saved.get('sha256')}, recomputed {table.sha256}")
            if saved.get("path") != table.relative_path:
                raise VizError("SOURCE_TAMPER", f"Actual case-relative source path differs from provenance for {source_id}")
            if saved.get("row_count") != table.profile["row_count"] or saved.get("column_count") != table.profile["column_count"]:
                raise VizError("SOURCE_PROFILE", f"Actual row/column profile differs from provenance for {source_id}")
            if saved.get("profile") != table.profile:
                raise VizError("SOURCE_PROFILE", f"Actual detailed column profile differs from provenance for {source_id}")
        checks.append(_checked("source_hashes", f"Reloaded {len(tables)} actual source(s); SHA256 and row/column profiles match."))

        prepared = prepare_all(spec, tables)
        _validate_output_path_identities(prepared, tables, effective_required)
        _audit_reproduction(case_path, spec_path, output, case_id, tables, prepared)
        expected_plot, expected_stats, expected_ledger = _expected_public_figure_data(prepared, case_id)
        actual_plot = _load_output_json(output, "tables/plot-data.json", "plot-data.json")
        actual_stats = _load_output_json(output, "tables/statistics.json", "statistics.json")
        actual_ledger = _load_output_json(output, "evidence/visual-ledger.json", "visual-ledger.json")
        _assert_same_json(actual_plot, expected_plot, "plot-data.json")
        _assert_same_json(actual_stats, expected_stats, "statistics.json")
        _assert_same_json(actual_ledger, expected_ledger, "visual-ledger.json")
        _validate_provenance_figures(provenance, prepared)
        _assert_same_json(
            provenance,
            _expected_provenance(case_path, spec_path, output, case_id, contract, tables, prepared),
            "provenance.json",
        )
        actual_environment = _load_output_json(output, "evidence/environment.json", "environment.json")
        actual_accessibility = _load_output_json(output, "evidence/accessibility.json", "accessibility.json")
        _assert_same_json(actual_environment, _environment(), "environment.json")
        _assert_same_json(actual_accessibility, _expected_accessibility(prepared), "accessibility.json")
        run_log_path, _ = _output_file(output, "evidence/run.log", "run.log")
        try:
            actual_run_log = run_log_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise VizError("LOG_INVALID", f"run.log cannot be read as UTF-8: {_safe_message(str(exc))}") from exc
        if actual_run_log != _expected_run_log(case_id, tables, prepared):
            raise VizError("RECOMPUTATION_MISMATCH", "run.log is empty or differs from the deterministic render evidence")
        for item in prepared:
            caption_path, _ = _output_file(output, f"captions/{item['figure_id']}.md", "expected caption")
            try:
                actual_caption = caption_path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise VizError("CAPTION_INVALID", f"Caption for {item['figure_id']} cannot be read as UTF-8: {_safe_message(str(exc))}") from exc
            if actual_caption != caption_for(item):
                raise VizError("RECOMPUTATION_MISMATCH", f"Caption for {item['figure_id']} differs from verified structured values")
        checks.append(_checked("independent_recomputation", f"Recomputed {len(prepared)} figure(s) from source rows; plot data, statistics, every ledger element and captions match; scientific_viz.py and the unified reproduce.py entrypoint are byte-identical to the running renderer, the specification copy and every source snapshot match their current originals byte-for-byte, and reproduction.json matches the recorded inputs/runtime."))

        _audit_result_references(output, result, tables, prepared, effective_required, schema)
        checks.append(_checked("result_references", "Public result mappings present in the contract are unique, complete and path/hash checked; deliverables match the shared schema-bounded deterministic priority selection without partial figure/caption bundles, with only the audit's own required validation.json allowed to be pending; omitted optional evidence and every required file remain independently audited."))

        preexisting_required = [
            relative for relative in effective_required if relative != AUDIT_REPORT_PATH
        ]
        for relative in preexisting_required:
            _output_file(output, relative, "required_files entry")
        if AUDIT_REPORT_PATH in effective_required:
            required_detail = (
                f"All {len(preexisting_required)} other contract-required file(s) pre-exist within output; "
                "validation.json is produced by this audit and is satisfied by the final success/failure report, including on the first audit."
            )
        else:
            required_detail = f"All {len(preexisting_required)} contract-required file(s) exist within output."
        checks.append(_checked("required_files", required_detail))

        provenance_figures = provenance["figures"]
        expected_by_id = {item["figure_id"]: item for item in prepared}
        inspected: list[str] = []
        for saved in provenance_figures:
            figure_id = saved["figure_id"]
            item = expected_by_id[figure_id]
            for entry in saved["outputs"]:
                fmt = entry["format"]
                path, normalized = _output_file(output, entry["path"], f"provenance figure {figure_id}")
                actual_hash = sha256_file(path)
                if entry.get("sha256") != actual_hash:
                    raise VizError("FIGURE_HASH", f"Figure file hash differs from provenance for {normalized}")
                if fmt == "png":
                    detail = _audit_png(path, item["export"], figure_id)
                elif fmt == "svg":
                    detail = _audit_svg(path, item["export"], figure_id)
                else:
                    detail = _audit_pdf(path, item["export"], figure_id)
                inspected.append(normalized + ": " + detail)

        # Hash equality proves integrity only.  Re-run the actual renderer from
        # recomputed prepared data and compare every requested format byte for
        # byte, so synchronized hash edits cannot legitimize unrelated content.
        compared = 0
        with tempfile.TemporaryDirectory(prefix="scientific-viz-audit-rerender-") as temporary:
            rerender_root = Path(temporary)
            for item in prepared:
                expected_outputs = render_figure(item, rerender_root)
                for fmt in item["export"]["formats"]:
                    actual_path, normalized = _output_file(output, f"figures/{item['figure_id']}.{fmt}", "actual figure")
                    expected_path, _ = _output_file(rerender_root, expected_outputs[fmt]["path"], "freshly rendered figure")
                    if actual_path.read_bytes() != expected_path.read_bytes():
                        raise VizError("FIGURE_CONTENT", f"{normalized} differs byte-for-byte from a fresh render_figure export")
                    compared += 1
        _audit_manifest(output, case_id, prepared, tables)
        checks.append(
            _checked(
                "figure_file_integrity",
                "; ".join(inspected)
                + f"; compared all {compared} requested PNG/SVG/PDF export(s) byte-for-byte with fresh render_figure output in a temporary directory; "
                "retained PNG decode/size/dpi/nonblank, SVG XML/editable-text/physical-size, PDF signature/xref/trailer/startxref/EOF/page/MediaBox and current-Matplotlib Type42 FontFile2/ToUnicode resource-chain checks; verified complete evidence manifest hashes.",
            )
        )

        candidate = _transition_status(result, schema, "success")
        if schema is not None:
            schema_errors = validate_schema(candidate, schema)
            if schema_errors:
                raise VizError("CONTRACT_FAIL", "result.json violates output_contract: " + " | ".join(schema_errors[:30]))
        checks.append(_checked("output_contract", "Recursive supported JSON Schema constraints and status transition validated; unknown Agent-supplied fields were preserved."))
        verified_documents = {
            SPEC_COPY_PATH: _load_output_json(output, SPEC_COPY_PATH, "verified figure specification copy"),
            "tables/plot-data.json": actual_plot,
            "tables/statistics.json": actual_stats,
            "evidence/visual-ledger.json": actual_ledger,
            "evidence/accessibility.json": actual_accessibility,
            "result.json": candidate,
        }
        acceptance_report = _evaluate_acceptance(
            acceptance,
            documents=verified_documents,
            output=output,
            final=True,
        )
        _raise_acceptance_failure(acceptance_report)
        checks.append(_checked(
            "task_requirements",
            f"All {acceptance_report['summary']['checked']} mandatory acceptance requirement(s) passed on verified actual documents, the success-candidate result and real SVG exports; no requirement remains deferred.",
        ))
    except VizError as exc:
        failure = exc
        if checks:
            checks.append({"id": AUDIT_CHECK_IDS[len(checks)], "status": "failed", "detail": _safe_message(exc.message)})
        else:
            checks.append({"id": AUDIT_CHECK_IDS[0], "status": "failed", "detail": _safe_message(exc.message)})
    except Exception as exc:  # honest, deterministic CLI failure rather than a traceback with machine paths
        failure = VizError("AUDIT_INTERNAL", _safe_message(str(exc)))
        checks.append({"id": AUDIT_CHECK_IDS[min(len(checks), len(AUDIT_CHECK_IDS) - 1)], "status": "failed", "detail": failure.message})

    if acceptance is not None and acceptance_report is None:
        acceptance_report = _acceptance_not_checked(
            acceptance,
            "Not evaluated because an earlier blocking audit check failed.",
        )
    report = _report(case_id, checks, failure, acceptance_report)
    _assert_no_machine_paths(report)
    report_payload = json_bytes(report)
    validation_path = output / AUDIT_REPORT_PATH
    conflict = False
    if validation_path.exists():
        try:
            existing = validation_path.read_bytes()
        except OSError as exc:
            raise VizError("AUDIT_REPORT_EXISTS", f"Cannot read pre-existing validation report: {_safe_message(str(exc))}") from exc
        if existing != report_payload:
            conflict = True
    if failure is not None and result is not None:
        candidate = _transition_status(result, schema, "failure")
    if conflict:
        # Never overwrite a different report.  A failed audit still downgrades a
        # mutable result to partial, but a successful audit changes nothing.
        if failure is not None and candidate is not None and candidate != result:
            atomic_write_bytes(output / "result.json", json_bytes(candidate))
        raise VizError("AUDIT_REPORT_EXISTS", "A different validation.json already exists; refusing to overwrite it")
    nonsuccess_payload = None
    if result is not None:
        nonsuccess = candidate if failure is not None else _transition_status(result, schema, "failure")
        nonsuccess_payload = json_bytes(nonsuccess) if nonsuccess is not None else None
    result_payload = (
        json_bytes(candidate)
        if candidate is not None and candidate != result
        else None
    )
    _commit_terminal_state(output, result_payload, report_payload, nonsuccess_payload)
    if failure is not None:
        raise failure
    return True


# ---------------------------------------------------------------------------
# CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Profile, plan, render and independently audit evidence-ledgered scientific figures")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("render", "audit", "profile", "plan"):
        sub = subparsers.add_parser(command)
        sub.add_argument("--case", required=True, help="Path to case.json")
        sub.add_argument("--spec", required=True, help="Path to figure_spec.json")
        if command in {"render", "audit"}:
            sub.add_argument("--output", required=True, help="Output directory")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    case_path = Path(args.case).expanduser().resolve()
    spec_path = Path(args.spec).expanduser().resolve()
    try:
        if args.command == "render":
            output = Path(args.output).expanduser().resolve()
            _render(case_path, spec_path, output)
        elif args.command == "audit":
            output = Path(args.output).expanduser().resolve()
            _audit(case_path, spec_path, output)
        elif args.command == "profile":
            _profile(case_path, spec_path)
        else:
            _plan(case_path, spec_path)
        return 0
    except VizError as exc:
        print(f"scientific_viz {args.command} failed [{exc.code}]: {_safe_message(exc.message)}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"scientific_viz {args.command} failed [INTERNAL]: {_safe_message(str(exc))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
