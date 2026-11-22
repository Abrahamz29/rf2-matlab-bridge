"""Inventory explicitly selected reconstruction sources without modifying them.

Directories are scanned recursively. Output is deterministic for the same paths
and bytes; timestamps and inferred QSA record labels are deliberately omitted.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from tgm_lookup_extract import (parse_sections, parse_qsa_axes, decode_lookup_v2,
                                decode_lookup_data, decode_star85, split_assignment)


def payload_summary(payload: bytes) -> dict:
    return {"decoded_bytes": len(payload), "complete_32bit_words": len(payload) // 4,
            "trailing_bytes": len(payload) % 4,
            "sha256": hashlib.sha256(payload).hexdigest()}


def inspect_file(path: Path) -> dict:
    path = path.resolve(strict=True)
    data = path.read_bytes()
    result = {"path": str(path), "size_bytes": len(data),
              "sha256": hashlib.sha256(data).hexdigest()}
    if path.suffix.lower() != ".tgm":
        return result
    text = data.decode("utf-8", errors="replace")
    sections = parse_sections(text)
    result["tgm"] = {
        "section_occurrences": dict(sorted(Counter(re.findall(
            r"^\s*\[([^\]\r\n]+)\]", text, re.MULTILINE)).items())),
        "qsa_axis_declarations": parse_qsa_axes(sections.get("QuasiStaticAnalysis", [])),
        "record_layout": "unknown; axis declarations do not establish payload ordering",
        "payloads": [],
    }
    payloads = result["tgm"]["payloads"]
    for name, decoder in (("LookupData", decode_lookup_data), ("LookupV2", decode_lookup_v2)):
        if name in sections:
            decoded = decoder(sections[name])
            payload = decoded.pop("payload")
            payloads.append({**decoded, **payload_summary(payload), "checksum_verified": False})
    if "PatchV1" in sections:
        assignments = [split_assignment(line) for line in sections["PatchV1"]]
        for stream in ("R", "D"):
            chunks = [value for key, value in assignments if key == stream]
            if chunks:
                payloads.append({"format": "PatchV1", "stream": stream,
                                 **payload_summary(decode_star85("".join(chunks)))})
    return result


def inventory(paths: list[Path], exclude: Path | None = None) -> dict:
    selected = set()
    for path in paths:
        path = path.resolve(strict=True)
        if path.is_dir():
            selected.update(p.resolve() for p in path.rglob("*") if p.is_file())
        else:
            selected.add(path)
    if exclude is not None:
        selected.discard(exclude.resolve())
    return {"schema_version": 1, "files": [inspect_file(p) for p in sorted(selected, key=str)]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=Path("tyres/output/reconstruction/inventory.json"))
    args = parser.parse_args()
    output = args.out.resolve()
    if any(path.resolve() == output for path in args.sources):
        parser.error("Output must not overwrite an inventoried source")
    result = inventory(args.sources, exclude=output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Inventoried {len(result['files'])} sources: {output}")


if __name__ == "__main__":
    main()
