# Bounded full-BVH triangle oracle

Prepared 2026-11-29 for the already identified Mod Mode executable and the
R1 TGM. This is a separate opt-in recorder; existing `capture_late_triangle.*`,
segment-producer and QSA files were not changed. Static traversal semantics
and the evidence gap are in [aab010-bvh-traversal.md](aab010-bvh-traversal.md).

## Capture boundary

`capture_full_triangle_bvh.py` applies the existing read-only source/profile
capture, EXE and TGM SHA-256 checks, idle-controller gate and a fresh output
directory before attaching. The injected JS verifies loaded signatures at
`98f150`, `99117c`, `991181` and `aab010`. It selects one matching `98f150`
caller and one triangle by runtime pointer, owner thread, caller frame,
ordinal, primitive identity and vertex-address derivation. At `99117c`,
immediately before `aab010`, it records exactly:

| Input | Maximum bytes |
|---|---:|
| runtime+de8 container | 40 |
| root node array, at most 2048×32 | 65,536 |
| 504 prepared df8 segments ×48 | 24,192 |
| e08 uint16 segment-to-pool map ×504 | 1,008 |
| three selected triangle vertices ×24 | 72 |
| **Total** | **90,848** |

At `991181`, after `aab010` and before caller admission, it checks the
container and triangle identity again and records the candidate-vector
header, pool count and at most 504×64 output bytes (maximum 32,276 bytes).
The first complete nonempty triangle wins. A fully observed all-empty
triangle list or an explicit empty list is a separate successful observation;
missing hooks, incomplete pairs or timeouts are failures. The bridge writes
raw payloads and range metadata to fresh files, hashes the payloads, enforces
phase order and finally unloads/detaches. Partial failures cannot yield a
validated `observation.json`.

`rf2_full_triangle_bvh_schema.py` freshly checks the raw hashes, exact
container-derived lengths and addresses, bounded node and segment allocation,
vertex derivation, finite triangle and the native candidate-vector layout.
Only the small observation summary is duplicated in the manifest; the full
tree/segments remain in the raw input file. `compare_native_full_triangle_bvh.py`
reopens that raw file, validates the saved observation and source/TGM hashes,
then runs `runtime_triangle_bvh.candidates_from_bvh` and compares the complete
ordered candidate set: pool ID plus seven binary64 fields per row, bitwise
including signed zero. Count differences and the first field divergence are
explicit report outcomes. This comparison is designed to detect omitted as
well as incorrectly selected candidates, unlike accepted-leaf replay.

After an independently confirmed idle R1 tTool setup, the two commands are:

```powershell
python tyres/tools/capture_full_triangle_bvh.py PID tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_CAPTURE --timeout 60
python tyres/tools/compare_native_full_triangle_bvh.py FRESH_CAPTURE --tgm tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_REPORT.json
```

The subsequent gated R1 capture under ignored
`tyres/output/reconstruction/r1-native-full-bvh-20261129` and fresh
[comparison](r1-native-full-bvh-comparison.json) matched all 16 ordered
candidates and 128 ID/double fields bitwise. The offline traversal visited
73 nodes, 23 leaves and 46 segment tests. The raw manifest SHA-256 is
`e0e54599c0f6a98efda6c79eb8341757a7d3035bb3a71fc5a770dce440249e75`.
This establishes one **prepared** BVH/segment epoch and first triangle,
not independent generation of df8 from TGM or multi-step contact persistence.
The input payload cap excludes the triangle-list and primitive-index source
bytes: their addresses, indices and selected-pointer relationship are checked
at the hook and persisted as metadata, while the 72 vertex bytes used for
replay are in the hashed raw payload. This distinction is deliberate so the
input payload remains at the documented 90,848-byte ceiling.

Verification: five new synthetic oracle tests exercise full-directory
decoding, complete two-candidate replay, tampering/provenance rejection,
signed-zero mismatch and both sides of the byte ceiling. Together with the
seven BVH and five leaf-kernel tests, 17 Python tests passed. Python compilation and Node
syntax checks passed for all new recorder/decoder/comparator files.
