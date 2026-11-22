"""Strict numerical TGM source admission, without locale repair or physics guesses.

The database parser supplies raw assignments and line numbers. Its heuristic
``value`` result is deliberately ignored. Repeated sections retain identity.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
import re

from tyres.tools.build_tyre_database import EXPECTED_TUPLE_WIDTHS, parse_tgm_records

AXIS_KEYS = ("GaugePressure", "CarcassTemperature", "RotationSquared")
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z")


@dataclass(frozen=True)
class Issue:
    line: int
    key: str
    message: str


@dataclass(frozen=True)
class Assignment:
    line: int
    key: str
    raw_value: str


@dataclass(frozen=True)
class Section:
    ordinal: int
    name: str
    line: int
    raw_lines: tuple[str, ...]
    assignments: tuple[Assignment, ...]


@dataclass(frozen=True)
class NumericField:
    line: int
    key: str
    values: tuple[float, ...]


@dataclass(frozen=True)
class Node:
    ordinal: int
    section_ordinal: int
    line: int
    fields: tuple[NumericField, ...]

    @property
    def geometry(self) -> tuple[float, ...] | None:
        matches = [field.values for field in self.fields if field.key == "Geometry"]
        return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class TgmInput:
    source: str
    sha256: str
    sections: tuple[Section, ...]
    nodes: tuple[Node, ...]
    declared_node_count: int | None
    axes: dict[str, tuple[float, ...]]
    axis_fields: dict[str, tuple[NumericField, ...]]
    issues: tuple[Issue, ...]

    @property
    def valid(self) -> bool:
        return not self.issues

    def require_valid(self) -> "TgmInput":
        if self.issues:
            first = self.issues[0]
            raise ValueError(f"{self.source}:{first.line}: {first.key}: {first.message} ({len(self.issues)} issues)")
        return self


def strict_numbers(raw: str, width: int | None = None) -> tuple[float, ...]:
    if width is not None:
        if not (raw.startswith("(") and raw.endswith(")")):
            raise ValueError("expected parenthesized tuple")
        parts = raw[1:-1].split(",")
        if len(parts) != width:
            raise ValueError(f"expected {width} comma-separated fields, got {len(parts)}; ambiguous decimal commas are not repaired")
    else:
        parts = [raw]
    result = []
    for part in parts:
        token = part.strip()
        if NUMBER.fullmatch(token) is None:
            raise ValueError(f"invalid dot-decimal numeric token {token!r}")
        value = float(token)
        if not math.isfinite(value):
            raise ValueError("nonfinite numeric value")
        result.append(value)
    return tuple(result)


def load_tgm(path: Path | str) -> TgmInput:
    path = Path(path).resolve()
    data = path.read_bytes()
    lines = data.decode("utf-8-sig", errors="strict").splitlines()
    headers = [(i, match.group(1)) for i, line in enumerate(lines, 1)
               if (match := re.match(r"^\s*\[([^\]]+)\]", line))]
    starts = [line for line, _ in headers]
    groups: list[list[Assignment]] = [[] for _ in headers]
    # Reuse lexical assignment provenance, never the database's repaired value.
    for record in parse_tgm_records(path):
        index = bisect_right(starts, record["line_number"]) - 1
        if index >= 0:
            groups[index].append(Assignment(record["line_number"], record["key"], record["raw_value"]))
    sections = tuple(Section(i, name, start,
                             tuple(lines[start - 1:(starts[i + 1] - 1) if i + 1 < len(starts) else len(lines)]),
                             tuple(groups[i])) for i, (start, name) in enumerate(headers))
    issues: list[Issue] = []
    nodes = []
    for section in sections:
        if section.name != "Node":
            continue
        fields = []
        for assignment in section.assignments:
            width = EXPECTED_TUPLE_WIDTHS.get(assignment.key)
            if width is None:
                continue
            try:
                values = strict_numbers(assignment.raw_value, width)
                fields.append(NumericField(assignment.line, assignment.key, values))
            except ValueError as exc:
                issues.append(Issue(assignment.line, assignment.key, str(exc)))
        geometry_count = sum(a.key == "Geometry" for a in section.assignments)
        if geometry_count != 1:
            issues.append(Issue(section.line, "Geometry", f"expected exactly one Geometry assignment, got {geometry_count}"))
        nodes.append(Node(len(nodes), section.ordinal, section.line, tuple(fields)))
    qsa = [section for section in sections if section.name == "QuasiStaticAnalysis"]
    if len(qsa) != 1:
        issues.append(Issue(qsa[0].line if qsa else 1, "QuasiStaticAnalysis", f"expected exactly one section, got {len(qsa)}"))
    axis_fields: dict[str, list[NumericField]] = {key: [] for key in AXIS_KEYS}
    counts = []
    for section in qsa:
        for assignment in section.assignments:
            if assignment.key not in (*AXIS_KEYS, "NumNodes"):
                continue
            try:
                values = strict_numbers(assignment.raw_value)
                if assignment.key == "NumNodes":
                    if values[0] <= 0 or not values[0].is_integer():
                        raise ValueError("NumNodes must be a positive integer")
                    counts.append(int(values[0]))
                else:
                    axis_fields[assignment.key].append(NumericField(assignment.line, assignment.key, values))
            except ValueError as exc:
                issues.append(Issue(assignment.line, assignment.key, str(exc)))
    count = counts[0] if len(counts) == 1 else None
    if len(counts) != 1:
        issues.append(Issue(qsa[0].line if qsa else 1, "NumNodes", "expected one valid NumNodes declaration"))
    elif count != len(nodes):
        issues.append(Issue(qsa[0].line, "NumNodes", f"declared {count}, observed {len(nodes)} Node sections"))
    axes = {key: tuple(field.values[0] for field in values) for key, values in axis_fields.items()}
    for key, values in axes.items():
        if not values or any(a >= b for a, b in zip(values, values[1:])):
            issues.append(Issue(axis_fields[key][0].line if axis_fields[key] else 1, key, "axis must be nonempty and strictly increasing"))
    return TgmInput(str(path), hashlib.sha256(data).hexdigest(), sections, tuple(nodes), count,
                    axes, {key: tuple(value) for key, value in axis_fields.items()}, tuple(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tgm", type=Path)
    args = parser.parse_args()
    model = load_tgm(args.tgm)
    print(json.dumps({"source": model.source, "sha256": model.sha256, "valid": model.valid,
                      "nodes": len(model.nodes), "declared_nodes": model.declared_node_count,
                      "axes": model.axes, "issues": [asdict(issue) for issue in model.issues]}, indent=2))
    raise SystemExit(0 if model.valid else 1)


if __name__ == "__main__":
    main()
