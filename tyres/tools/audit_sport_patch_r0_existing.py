"""Audit the one final Sport225 PatchR double present in the old native packet.

The 0x28-byte qsa_contact_controls slice ends at QSA+0x400, so its final
eight bytes contain R[0] at QSA+0x3f8. The other 15 R doubles were not saved.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import SOURCE_SHA, digest
from capture_rf2_sport_patch_case0 import NODES, SAMPLE_BYTES, decode_packet
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from tyres.reconstruction.qsa_volume import patch_r_from_test_records


CAPTURE = ROOT / "tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"


def audit(folder: Path = CAPTURE, tgm: Path = TGM) -> dict:
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    meta = json.loads((folder / "patch-ranges.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    observed = json.loads((folder / "observation.json").read_text(encoding="utf-8"))
    raw = (folder / "patch.bin").read_bytes()
    if (hashlib.sha256(tgm.read_bytes()).hexdigest() != PROBE_SHA or
            before.get("tgm_sha256") != PROBE_SHA or
            before.get("source_sha256") != SOURCE_SHA or
            manifest.get("source_sha256") != SOURCE_SHA or
            manifest.get("tgm_sha256") != PROBE_SHA or
            meta.get("thread", 0) <= 0):
        raise ValueError("Sport225 source or invocation identity")
    decoded = decode_packet(meta, raw, before)
    if observed != decoded or manifest.get("observation") != decoded:
        raise ValueError("Stored Patch observation/manifest differs")
    spans = {row["label"]: raw[row["offset"]:row["offset"] + row["size"]]
             for row in meta["ranges"]}
    rows = {row["label"]: row for row in meta["ranges"]}
    qsa = int(before["qsa"], 16)
    control = rows["qsa_contact_controls"]
    if (int(control["address"], 16) != qsa + 0x3d8 or
            control["size"] != 0x28 or
            control["offset"] + control["size"] > len(raw)):
        raise ValueError("QSA range does not cover native R[0]")
    record_begin = struct.unpack_from("<Q", spans["qsa_contact_controls"])[0]
    headers = []
    center_x = []
    lo = (NODES - 1) // 2
    hi = NODES // 2
    for index in range(10):
        h_name, s_name = f"record_header_{index}", f"record_samples_{index}"
        header, samples = spans[h_name], spans[s_name]
        if (int(rows[h_name]["address"], 16) != record_begin + index * 0xb8 or
                int(rows[s_name]["address"], 16) != struct.unpack_from("<Q", header, 0xa0)[0] or
                struct.unpack_from("<Q", header, 0xa8)[0] -
                struct.unpack_from("<Q", header, 0xa0)[0] != SAMPLE_BYTES):
            raise ValueError("Contact record pointer/length provenance")
        headers.append(header)
        if index in (0, 9):
            center_x.append(tuple(struct.unpack_from("<d", samples,
                                                     node * 0x1a0 + 0xc0)[0]
                                  for node in (lo, hi)))
    predicted = patch_r_from_test_records(
        struct.unpack_from("<16d", headers[0]),
        struct.unpack_from("<16d", headers[9]), center_x[0], center_x[1],
        [struct.unpack_from("<2d", h, 0x88) for h in headers])
    native = struct.unpack_from("<d", spans["qsa_contact_controls"], 0x20)[0]
    source = predicted["patch_r16"][0]
    if not math.isfinite(native) or not math.isfinite(source):
        raise ValueError("Nonfinite native/source PatchR[0]")
    return {
        "native_packet_sha256": digest(raw),
        "tgm_sha256": PROBE_SHA,
        "executable_sha256": SOURCE_SHA,
        "qsa": before["qsa"],
        "thread": meta["thread"],
        "native_r0": native,
        "source_r0": source,
        "r0_binary64_exact": struct.pack("<d", native) == struct.pack("<d", source),
        "native_r0_sha256": digest(struct.pack("<d", native)),
        "source_r16": predicted["patch_r16"],
        "center_indices": (lo, hi),
        "center_x": center_x,
        "solver_status": predicted["volume_fit"]["solve"].status,
        "observed_final_r_fields": 1,
        "total_final_r_fields": 16,
        "limit": "Only R[0] survived in the retained 0x28-byte QSA control slice; the other 15 final PatchR doubles require a new same-invocation capture.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, default=CAPTURE)
    parser.add_argument("--tgm", type=Path, default=TGM)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = audit(args.capture, args.tgm)
    if args.out is not None:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    print(json.dumps({key: result[key] for key in
                      ("native_r0", "source_r0", "r0_binary64_exact",
                       "center_indices")}, indent=2))


if __name__ == "__main__":
    main()
