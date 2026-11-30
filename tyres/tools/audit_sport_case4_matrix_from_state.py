"""Audit Case-4 My compliance rows from a retained native solved state.

The Case-3 Fy solved state is unavailable in this packet. This audit therefore
does not claim independent reconstruction of the entire 6x6 matrix.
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
from tyres.tools.capture_rf2_qsa_matrix import decode_packet


def audit(folder: Path, tgm: Path, pe: Path) -> dict:
    before = json.loads((folder / "before.json").read_bytes())
    manifest_raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    meta = json.loads((folder / "matrix-ranges.json").read_bytes())
    raw = (folder / "matrix.bin").read_bytes()
    model = load_tgm(tgm).require_valid()
    native = decode_packet(meta, raw, before)
    packet_sha = hashlib.sha256(raw).hexdigest()
    if (native["test_id"] != 4 or manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != model.sha256 or
            before["tgm_sha256"] != model.sha256 or
            native["raw_sha256"] != packet_sha or
            manifest["observation"]["raw_sha256"] != packet_sha):
        raise ValueError("Case-4 native packet/TGM identity differs")
    state_row = next(row for row in meta["ranges"] if row["label"] == "states")
    states = raw[state_row["offset"]:state_row["offset"] + state_row["size"]]
    count = native["nodes"]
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
    scale = 1.0 / (native["mass_kg"] * 12.5)
    source = {
        25: scale * ring.center[1],
        26: scale * ring.center[2],
        28: scale * ring.rotation[1],
        29: scale * ring.rotation[2],
        31: -(scale * ring.center[2]),
        32: scale * ring.center[1],
        34: -(scale * ring.rotation[2]),
        35: scale * ring.rotation[1],
    }
    native_matrix = native["matrix_row_major"]
    rows = {str(index): {"source": value, "native": native_matrix[index],
                         "exact": struct.pack("<d", value) ==
                                  struct.pack("<d", native_matrix[index]),
                         "abs_error": abs(value - native_matrix[index])}
            for index, value in source.items()}
    return {"native_packet_sha256": native["raw_sha256"],
            "native_manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
            "tgm_sha256": model.sha256, "pe_sha256": table.pe_sha256,
            "ring": {"center": ring.center, "rotation": ring.rotation},
            "tested_matrix_indices": list(source),
            "exact_fields": sum(row["exact"] for row in rows.values()),
            "total_fields": len(rows), "rows": rows,
            "scope": "Native solved Case-4 nodes are inputs; Case-3 Fy solved nodes absent."}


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
