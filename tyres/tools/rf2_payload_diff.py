"""Compare decoded TGM payload bytes without assuming physical field semantics."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from tgm_lookup_extract import (parse_sections, split_assignment, decode_lookup_data,
                                decode_lookup_v2, decode_star85)


def read_payloads(path: Path) -> tuple[dict, dict[str, bytes]]:
    data = path.read_bytes()
    sections = parse_sections(data.decode("utf-8", errors="replace"))
    streams = {}
    for name, decoder in (("LookupData", decode_lookup_data), ("LookupV2", decode_lookup_v2)):
        if name in sections:
            streams[name] = decoder(sections[name])["payload"]
    if "PatchV1" in sections:
        assignments = [split_assignment(line) for line in sections["PatchV1"]]
        for name in ("R", "D"):
            chunks = [value for key, value in assignments if key == name]
            if chunks:
                streams[f"PatchV1.{name}"] = decode_star85("".join(chunks))
    return {"path": str(path.resolve()), "sha256": hashlib.sha256(data).hexdigest()}, streams


def describe(payload: bytes | None) -> dict | None:
    if payload is None:
        return None
    return {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}


def compare_stream(before: bytes | None, after: bytes | None) -> dict:
    changes = []
    left, right = before or b"", after or b""
    for offset in range(0, max(len(left), len(right)), 4):
        a, b = left[offset:offset + 4], right[offset:offset + 4]
        if a != b:
            changes.append({"byte_offset": offset, "word_index": offset // 4,
                            "before_hex": a.hex() if a else None,
                            "after_hex": b.hex() if b else None,
                            "before_bytes": len(a), "after_bytes": len(b)})
    status = "added" if before is None else "removed" if after is None else "identical" if before == after else "changed"
    return {"status": status, "before": describe(before), "after": describe(after),
            "length_changed": before is not None and after is not None and len(before) != len(after),
            "changed_word_count": len(changes), "changes": changes}


def compare_files(before: Path, after: Path) -> dict:
    left_info, left = read_payloads(before)
    right_info, right = read_payloads(after)
    return {"schema_version": 1, "before": left_info, "after": right_info,
            "interpretation": "raw decoded bytes; no QSA ordering or field semantics inferred",
            "streams": {name: compare_stream(left.get(name), right.get(name))
                        for name in sorted(left.keys() | right.keys())}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    output = args.out.resolve()
    if output in (args.before.resolve(), args.after.resolve()):
        parser.error("Output must not overwrite an input")
    result = compare_files(args.before, args.after)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Compared {len(result['streams'])} streams: {output}")


if __name__ == "__main__":
    main()
