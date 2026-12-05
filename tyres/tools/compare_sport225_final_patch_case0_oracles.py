"""Compare final Case0 PatchR/D with a separate native processed run.

The saved R candidate has native processed inputs and is a formula oracle
comparison, not a fully source-generated Patch series.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[2]
FINAL = ROOT / "tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1"
OLD = ROOT / "tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130"
CANDIDATE = ROOT / "tyres/output/reconstruction/sport225-patch-r0-retained-audit-20261130.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(final: Path = FINAL, old: Path = OLD, candidate: Path = CANDIDATE) -> dict:
    report = json.loads((final / "report.json").read_text())
    manifest = json.loads((final / "manifest.json").read_text())
    old_meta = json.loads((old / "patch-ranges.json").read_text())
    old_manifest = json.loads((old / "manifest.json").read_text())
    source = json.loads(candidate.read_text())
    if (report["read_process_memory_only"] is not True or
            report["two_read_identity_and_payload_exact"] is not True or
            report["tgm_sha256"] != old_manifest["tgm_sha256"] or
            report["source_sha256"] != old_manifest["source_sha256"] or
            report["tgm_sha256"] != source["tgm_sha256"] or
            report["source_sha256"] != source["executable_sha256"]):
        raise ValueError("Final/old/candidate native identity differs")
    final_r, final_h, final_d = (final / name for name in
                                 ("patch_r11.bin", "patch_test_headers110.bin",
                                  "patch_d_case00.bin"))
    old_raw = (old / "patch.bin").read_bytes()
    if (sha(final_r) != report["patch_r11_sha256"] or
            sha(final_h) != report["patch_test_headers110_sha256"] or
            sha(final_d) != report["patch_d_cases"][0]["sha256"] or
            hashlib.sha256(old_raw).hexdigest() != old_meta["sha256"] or
            source["native_packet_sha256"] != old_meta["sha256"]):
        raise ValueError("Patch payload digest differs")
    old_d = next(row for row in old_meta["ranges"] if row["label"] == "patch_d")
    d_bytes = old_raw[old_d["offset"]:old_d["offset"] + old_d["size"]]
    if len(d_bytes) != 7644 * 4 or len(final_d.read_bytes()) != len(d_bytes):
        raise ValueError("Case0 PatchD shape differs")
    r = struct.unpack("<176d", final_r.read_bytes())
    candidate_r = source["source_r16"]
    if len(candidate_r) != 16 or len(final_h.read_bytes()) != 110 * 0xb8:
        raise ValueError("PatchR/header shape differs")
    r_exact = [struct.pack("<d", r[i]) == struct.pack("<d", candidate_r[i])
               for i in range(16)]
    headers = final_h.read_bytes()
    rows = []
    for test in range(10):
        row = next(item for item in old_meta["ranges"]
                   if item["label"] == f"record_header_{test}")
        original = old_raw[row["offset"]:row["offset"] + 0xb8]
        current = headers[test * 0xb8:(test + 1) * 0xb8]
        if len(original) != len(current) or len(current) != 0xb8:
            raise ValueError("Native test header shape differs")
        semantic_words = tuple(range(16)) + (17, 18, 19)
        equal = [original[i * 8:(i + 1) * 8] == current[i * 8:(i + 1) * 8]
                 for i in semantic_words]
        rows.append({"test": test, "semantic_words_equal": sum(equal),
                     "semantic_words_total": len(equal),
                     "completion_flag_equal": original[0x80] == current[0x80],
                     "full_header_equal_bytes": sum(a == b for a, b in
                                                    zip(original, current))})
    return {
        "producer_sha256": sha(Path(__file__)),
        "final_manifest_sha256": sha(final / "manifest.json"),
        "old_manifest_sha256": sha(old / "manifest.json"),
        "candidate_sha256": sha(candidate),
        "tgm_sha256": report["tgm_sha256"],
        "exe_sha256": report["source_sha256"],
        "case0_patch_r_candidate_exact": sum(r_exact),
        "case0_patch_r_candidate_total": 16,
        "case0_patch_r_native_final": r[:16],
        "candidate_input_scope": "Old native processed Case0 packet; not independently solved source contact",
        "case0_patch_d_exact_bytes": sum(a == b for a, b in
                                         zip(final_d.read_bytes(), d_bytes)),
        "case0_patch_d_total_bytes": len(d_bytes),
        "case0_patch_d_sha256": sha(final_d),
        "case0_test_headers": rows,
        "header_nonsemantic_differences": "Word16 includes uninitialized padding; words20..22 are process pointers",
        "scope": "Independent native runs agree on final Case0 R candidate, D payload and semantic test headers; no source end-to-end Patch claim",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", type=Path, default=FINAL)
    parser.add_argument("--old", type=Path, default=OLD)
    parser.add_argument("--candidate", type=Path, default=CANDIDATE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh report path required")
    result = compare(args.final, args.old, args.candidate)
    if (result["case0_patch_r_candidate_exact"] != result["case0_patch_r_candidate_total"] or
            result["case0_patch_d_exact_bytes"] != result["case0_patch_d_total_bytes"] or
            any(row["semantic_words_equal"] != row["semantic_words_total"] or
                not row["completion_flag_equal"] for row in result["case0_test_headers"])):
        raise ValueError("Final Case0 R/D or semantic test-header parity failed")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: result[key] for key in
                      ("case0_patch_r_candidate_exact", "case0_patch_d_exact_bytes",
                       "case0_patch_d_total_bytes")}))


if __name__ == "__main__":
    main()
