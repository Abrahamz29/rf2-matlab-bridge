"""Recover the pinned archived Slick 1975 source without using its lookup data."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tyres.reconstruction.tgm_input import NUMBER, load_tgm, strict_numbers
from tyres.tools.build_tyre_database import (
    EXPECTED_TUPLE_RANGES, EXPECTED_TUPLE_WIDTHS, MATERIAL_KEYS, can_be_decimal_comma,
)
from tyres.tools.tgm_gen_ods import (
    CachedFormulaEvaluator, cell_output_text, load_formula_cells, load_named_ranges,
)
from tyres.tools.tyre_build_backend import admit_source_model


SOURCE = ROOT / "tyres/input/tgm/G_9.2-20.0-13x10_Soft_Slick_1975.tgm"
SOURCE_SHA256 = "f668b0a5ab53669901c858c9e0ac989e11a25af2fd3905bbbd91ea3296d1f75f"
WORKBOOK = ROOT / "input/TGM Gen V0.33 - GY F1 1975 Front copy.ods"
WORKBOOK_SHA256 = "7ba6fe06babe28b47c7eb5ed08a869b271f198c396b1fea27f6b04187ab9057a"
REPAIRED_SHA256 = "c3b4ff755dacd8443f82c534589b6cdb361c54065aea18c28f8b09ecb53e6def"
WIDTHS = {
    **EXPECTED_TUPLE_WIDTHS,
    "AnisoCarcassConductivityMult": 3,
    "TreadDepth": None,
    "RealtimeCamberLimit": None,
    "TotalMass": None,
    "TotalInertiaStandard": 3,
    "RingMass": None,
    "RingInertiaStandard": 3,
    "InternalGasMolarMass": None,
    "InternalGasSpecificHeatAtConstantVolume": 2,
}
LOCALIZED_NUMBER = re.compile(r"[+-]?\d+,\d+(?:[Ee][+-]?\d+)?\Z")


def numeric_partitions(value, width, ranges):
    if width is None:
        candidate = value.replace(",", ".")
        if NUMBER.fullmatch(candidate):
            yield candidate
        return
    pieces = value[1:-1].split(",")
    for spans in product((1, 2), repeat=width):
        if sum(spans) != len(pieces):
            continue
        tokens = []
        offset = 0
        for span, (low, high) in zip(spans, ranges, strict=True):
            parts = pieces[offset:offset + span]
            if span == 2 and not can_be_decimal_comma(*parts):
                break
            token = ".".join(parts)
            if not NUMBER.fullmatch(token) or not low <= float(token) <= high:
                break
            tokens.append(token)
            offset += span
        else:
            yield f"({','.join(tokens)})"


def workbook_partitions(ambiguous):
    cells = load_formula_cells(WORKBOOK)
    normalized = {}
    for key, cell in cells.items():
        if cell.value_type in {"float", "percentage", "currency"} and LOCALIZED_NUMBER.fullmatch(cell.display):
            display = cell.display.replace(",", ".")
            if float(display) == float(cell.value):
                cell = replace(cell, display=display)
        normalized[key] = cell
    evaluator = CachedFormulaEvaluator(normalized, load_named_ranges(WORKBOOK))
    matches = defaultdict(set)
    for cell in cells.values():
        if not cell.formula:
            continue
        cached_lines = {line.strip() for line in cell.display.splitlines()}
        affected = cached_lines & ambiguous.keys()
        if not affected:
            continue
        for line in cell_output_text(cell, evaluator).splitlines():
            name, _, value = line.strip().partition("=")
            if name not in WIDTHS:
                continue
            try:
                calculated = strict_numbers(value, WIDTHS[name])
            except ValueError:
                continue
            for raw in affected:
                if not raw.startswith(name + "="):
                    continue
                for candidate in ambiguous[raw]:
                    values = strict_numbers(candidate, WIDTHS[name])
                    # The third material field uses scientific TEXT. Its raw cached
                    # token has priority over the reevaluated number or rounding.
                    same_neighbors = (name in MATERIAL_KEYS and "TEXT(" in cell.formula
                                      and "e" in candidate[1:-1].split(",")[2].lower()
                                      and values[:2] == calculated[:2] and values[3:] == calculated[3:])
                    if values == calculated or same_neighbors:
                        matches[raw].add(candidate)
    return matches


def recover_source():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256 or sha256(WORKBOOK.read_bytes()).hexdigest() != WORKBOOK_SHA256:
        raise ValueError("Pinned Slick 1975 source or workbook differs")
    lines = raw[:raw.index(b"\n[LookupV2]\r\n") + 1].splitlines(keepends=True)
    old_model = load_tgm(SOURCE)
    malformed = []
    ambiguous = {}
    for section in old_model.sections:
        for field in section.assignments:
            if field.key not in WIDTHS:
                continue
            width = WIDTHS[field.key]
            try:
                strict_numbers(field.raw_value, width)
            except ValueError:
                expression = f"{field.key}={field.raw_value}"
                limits = EXPECTED_TUPLE_RANGES.get(field.key, [(-float("inf"), float("inf"))] * (width or 0))
                candidates = set(numeric_partitions(field.raw_value, width, limits))
                if len(candidates) != 1:
                    ambiguous[expression] = candidates
                malformed.append((field, expression, candidates))
    resolved = workbook_partitions(ambiguous)
    edits = Counter()
    changed_bytes = 0
    for field, expression, candidates in malformed:
        options = resolved[expression] if expression in ambiguous else candidates
        if len(options) != 1:
            raise ValueError(f"Line {field.line} has {len(options)} supported partitions")
        candidate = f"{field.key}={next(iter(options))}".encode("ascii")
        original = expression.encode("ascii")
        line = lines[field.line - 1]
        if (line.strip() != original or len(original) != len(candidate)
                or any(old != new and (old, new) != (44, 46) for old, new in zip(original, candidate, strict=True))):
            raise ValueError(f"Line {field.line} would change more than decimal separators")
        lines[field.line - 1] = line.replace(original, candidate, 1)
        edits[field.key] += 1
        changed_bytes += sum(old != new for old, new in zip(original, candidate, strict=True))
    repaired = b"".join(lines)
    if len(malformed) != 1349 or changed_bytes != 5162 or sha256(repaired).hexdigest() != REPAIRED_SHA256:
        raise ValueError("The recovered source differs from the verified locale repair")
    return repaired, edits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New source-only TGM file")
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    repaired, edits = recover_source()
    with TemporaryDirectory() as temporary:
        candidate = Path(temporary) / "candidate.tgm"
        candidate.write_bytes(repaired)
        model = admit_source_model(load_tgm(candidate), patch_sweep=True)
        if (len(model.nodes) != 75 or model.axes != load_tgm(SOURCE).axes
                or tuple(map(len, model.axes.values())) != (5, 3, 4)):
            raise ValueError("The original Slick 1975 grid or profile count differs")
    with args.out.open("xb") as output:
        output.write(repaired)
    print(json.dumps({"output": str(args.out), "sourceSha256": SOURCE_SHA256, "workbookSha256": WORKBOOK_SHA256,
                      "repairedSha256": REPAIRED_SHA256, "lineEdits": dict(edits)}, indent=2))


if __name__ == "__main__":
    main()
