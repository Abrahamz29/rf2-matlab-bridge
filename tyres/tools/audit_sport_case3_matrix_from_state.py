"""Audit Case-3 Fy/Fz compliance rows from a retained native solved state.

The solved nodes are native inputs; this does not replay the Fy trajectory.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tyres.reconstruction.qsa_native_crt_atan import load_atan_table
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.reconstruction.qsa_observers import observe_ring
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.capture_rf2_sport_case3_success import decode_case3


def audit(folder: Path, tgm: Path, pe: Path) -> dict:
    before = json.loads((folder / "before.json").read_bytes())
    manifest_raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    meta = json.loads((folder / "matrix-ranges.json").read_bytes())
    raw = (folder / "matrix.bin").read_bytes()
    model = load_tgm(tgm).require_valid()
    native = decode_case3(meta, raw, before)
    packet_sha = hashlib.sha256(raw).hexdigest()
    if (native["test_id"] != 3 or manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != model.sha256 or
            before["tgm_sha256"] != model.sha256 or
            native["packet_sha256"] != packet_sha or
            manifest["case3_packet_sha256"] != packet_sha):
        raise ValueError("Case-3 native packet/TGM identity differs")
    state_row = next(row for row in meta["ranges"] if row["label"] == "states")
    states = raw[state_row["offset"]:state_row["offset"] + state_row["size"]]
    count = before["nodes"] * before["layers"] * before["sections"]
    positions = tuple(struct.unpack_from("<3d", states, i * 0xb0 + 0x30)
                      for i in range(count))
    masses = tuple(struct.unpack_from("<d", states, i * 0xb0 + 0x48)[0]
                   for i in range(count))
    factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
    inner = tuple(tuple(row["inner"]) for row in before["profile"])
    outer = tuple(tuple(row["outer"][:2]) for row in before["profile"])
    table = load_atan_table(pe)
    with ExitStack() as stack:
        stack.enter_context(patch.object(math, "atan2", lambda y, x: atan2_observed(y, x, table)))
        stack.enter_context(patch.object(math, "sin", lambda a: sin_cos(a)[0]))
        stack.enter_context(patch.object(math, "cos", lambda a: sin_cos(a)[1]))
        ring = observe_ring(positions, masses, factors, inner, outer,
                            section_count=122, layer_count=2)
    scale = 1.0 / (native["mass_kg"] * 40.0)
    source = {
        7: scale * ring.center[1],
        8: scale * ring.center[2],
        10: scale * ring.rotation[1],
        11: scale * ring.rotation[2],
        13: -(scale * ring.center[2]),
        14: scale * ring.center[1],
        16: -(scale * ring.rotation[2]),
        17: scale * ring.rotation[1],
    }
    header_row = next(row for row in meta["ranges"] if row["label"] == "qsa_matrix_header")
    native_matrix = struct.unpack_from("<36d", raw, header_row["offset"] + 0x2b8)
    rows = {str(index): {"source": value, "native": native_matrix[index],
                         "exact": struct.pack("<d", value) ==
                                  struct.pack("<d", native_matrix[index]),
                         "abs_error": abs(value - native_matrix[index])}
            for index, value in source.items()}
    return {"native_packet_sha256": native["packet_sha256"],
            "native_manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
            "tgm_sha256": model.sha256, "pe_sha256": table.pe_sha256,
            "ring": {"center": ring.center, "rotation": ring.rotation},
            "tested_matrix_indices": list(source),
            "exact_fields": sum(row["exact"] for row in rows.values()),
            "total_fields": len(rows), "rows": rows,
            "scope": "Native solved Case-3 nodes are inputs; no source Fy trajectory."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("pe", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = audit(args.folder, args.tgm, args.pe)
    if args.out:
        if args.out.exists():
            parser.error("Fresh output required")
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    print(json.dumps({"exact_fields": result["exact_fields"],
                      "total_fields": result["total_fields"],
                      "max_abs_error": max(row["abs_error"] for row in result["rows"].values())}))


if __name__ == "__main__":
    main()
