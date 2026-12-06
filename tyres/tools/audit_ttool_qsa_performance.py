"""Read tTool's native QSA performance.log without operating the simulator."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re


HEADER = re.compile(r"Done with test \(points# (\d+) layers# (\d+) circum# (\d+) nodes# (\d+)\):")
TEST = re.compile(r"Automated test #(\d+):")
COUNTER = re.compile(r"  cnt: (\d+)")
TIME = re.compile(r"  (min|med|max|avg|sum): (\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(ms|s)")
TIME_KEYS = {"min", "med", "max", "avg", "sum", "count"}


def timings(lines: list[str], first: int) -> dict:
    values = {}
    for line in lines[first:]:
        value = TIME.fullmatch(line)
        count = COUNTER.fullmatch(line)
        if value:
            key, number, unit = value.groups()
            if key in values:
                raise ValueError(f"Duplicate {key} timing at line {first + 1}")
            seconds = float(number) * (0.001 if unit == "ms" else 1.0)
            if not math.isfinite(seconds):
                raise ValueError(f"Non-finite timing at line {first + 1}")
            values[key] = seconds
        elif count:
            values["count"] = int(count[1])
            break
        else:
            break
    if values.keys() != TIME_KEYS or values["count"] <= 0:
        raise ValueError(f"Missing or incomplete timing at line {first + 1}")
    return values


def find_runs(text: str, *, preceding_lines: int = 0) -> list[list[dict]]:
    lines = text.splitlines()
    starts = [(i, match) for i, line in enumerate(lines) if (match := HEADER.fullmatch(line))]
    runs: list[list[dict]] = []
    for ordinal, (i, header) in enumerate(starts):
        if i + 1 == len(lines):
            raise ValueError(f"Truncated test header at line {preceding_lines + i + 1}")
        test = TEST.fullmatch(lines[i + 1])
        if not test:
            continue
        points, layers, circum, nodes = map(int, header.groups())
        mesh = dict(points=points, layers=layers, circum=circum, nodes=nodes)
        if not all(mesh.values()) or points != layers * circum * nodes:
            raise ValueError(f"Inconsistent mesh at line {preceding_lines + i + 1}")
        end = starts[ordinal + 1][0] if ordinal + 1 < len(starts) else len(lines)
        test_lines = lines[i:end]
        row = dict(index=int(test[1]), line=preceding_lines + i + 1, mesh=mesh,
                   automated=timings(test_lines, 2))
        for key, label in (("calculate_dt", "Calculate DT:"),
                           ("calculate_forces", "Calculate Forces:"),
                           ("deformation_forces", "ComputeAllDeformationForces:"),
                           ("one_iteration", "One iteration:")):
            if label in test_lines:
                row[key] = timings(test_lines, test_lines.index(label) + 1)
        previous = runs[-1][-1] if runs else None
        if previous is None or row["index"] != previous["index"] + 1 or mesh != previous["mesh"]:
            runs.append([])
        runs[-1].append(row)
    return runs


def summarize(rows: list[dict], expected_tests: int | None) -> dict:
    iterations = [row["one_iteration"] for row in rows if "one_iteration" in row]
    start, end = rows[0], rows[-1]
    return dict(first_line=start["line"], last_test_line=end["line"],
                first_test=start["index"], last_test=end["index"], tests_logged=len(rows),
                mesh=start["mesh"],
                all_expected_timing_records=(start["index"] == 0 and len(rows) == expected_tests
                                             if expected_tests is not None else None),
                automated_sum_s=math.fsum(row["automated"]["sum"] for row in rows),
                one_iteration_sum_s=math.fsum(value["sum"] for value in iterations),
                one_iteration_count=sum(value["count"] for value in iterations),
                tests_with_iteration_timing=len(iterations), tests=rows)


def audit(path: Path, start_byte: int, expected_tests: int | None, prefix_sha256: str | None) -> dict:
    raw = path.read_bytes()
    if start_byte < 0 or start_byte > len(raw) or (start_byte and raw[start_byte - 1] != 10):
        raise ValueError("Byte start must be on a complete line boundary within the log")
    prefix = raw[:start_byte]
    if prefix_sha256 is not None and hashlib.sha256(prefix).hexdigest() != prefix_sha256.lower():
        raise ValueError("Log prefix differs from the pre-run fingerprint")
    runs = find_runs(raw[start_byte:].decode("utf-8-sig"), preceding_lines=prefix.count(b"\n"))
    if not runs:
        raise ValueError("No native automated timing records in the selected log bytes")
    return dict(schema_version=1, source=str(path.resolve()), source_sha256=hashlib.sha256(raw).hexdigest(),
                byte_range=[start_byte, len(raw)], expected_tests=expected_tests,
                scope="Native internal timing sums, not elapsed wall time. Ordered records may be only a prefix of a physical run.",
                metric_duration_unit="seconds", runs=[summarize(rows, expected_tests) for rows in runs])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--start-byte", type=int, default=0)
    parser.add_argument("--prefix-sha256", help="Verify the pre-run file prefix for an appended run")
    parser.add_argument("--expected-tests", type=int)
    args = parser.parse_args()
    if args.expected_tests is not None and args.expected_tests < 1:
        parser.error("--expected-tests must be positive")
    try:
        result = audit(args.log, args.start_byte, args.expected_tests, args.prefix_sha256)
        with args.out.open("x", encoding="utf-8") as report:
            json.dump(result, report, indent=2, allow_nan=False)
            report.write("\n")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Audited {len(result['runs'])} contiguous timing sequences in {args.log}")


if __name__ == "__main__":
    main()
