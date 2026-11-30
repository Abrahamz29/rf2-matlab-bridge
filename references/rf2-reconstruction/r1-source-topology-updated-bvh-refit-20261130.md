# R1 source segments and updated segment-BVH bounds

Checked 2026-11-30 with the exact stock R1 TGM (SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`),
retained ModMode analysis PE (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
the initial same-load packet
`tyres/output/reconstruction/r1-initial-bvh-20261130-55164/`, and the later
full-tree packet `tyres/output/reconstruction/r1-native-full-bvh-20261129/`.
The packets have matching installed executable and TGM hashes; they are **not
the same invocation**. No live process was used.

`runtime_segment_bvh_refit.py` computes binary32 bounds for each leaf's
ordered segment endpoints, then unions child bounds through the fixed tree.
`compare_r1_updated_bvh_refit.py` obtains initial 504 segments, 495-node
topology and 504 pool IDs from the TGM and executable constants through the
existing source builders. The source initial segment bytes match the initial
native builder entry. For the later packet it queries the TGM at the captured
pressure, carcass temperature and squared angular velocity, then generates
the 504 moving segments from those profile values, the source angle table,
the source `e00` map and the bracketing native rigid-ring frame. Those source
segments feed the new refit function. The later packet supplies **comparison
targets**, not the segment inputs to the refit.

Result: **495/495 topology words**, **504/504 pool IDs**, **3,024/3,024
moving-segment binary64 values** and **2,970/2,970 binary32 bound words**
exact. The complete 15,840-byte node array matches
bytewise; both tree SHA-256 digests are
`ce9ae24f570f73014bcb59c3ef947c3e48180b633a0cd6da0fc44b5303c3b670`.
The native later packet SHA-256 is
`298a6be15a67a5e1f8f9790322e3e96713d6f01cab51f70516d3cacd7e7f3dd4`.
Local report: `tyres/output/reconstruction/r1-source-segments-bvh-comparison-20261130.json`.

Reproduce from repository root:

```powershell
python -B tyres/tools/compare_r1_updated_bvh_refit.py tyres/output/reconstruction/r1-initial-bvh-20261130-55164 tyres/output/reconstruction/r1-native-full-bvh-20261129 tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/NEW-r1-bvh-refit-report.json
python -B -m unittest tyres.reconstruction.test_runtime_segment_bvh_refit
```

The exact result connects source-produced moving segments to the
fixed-topology **bounds refit** for this captured R1 tree. Its pressure,
temperature, angular velocity and rigid-ring frame come from a bracketing
native `before.json`; the frame is not independently advanced from an earlier
motion state. The initial topology and later tree were also captured in
different processes. Their static identities and topology match exactly, but
the evidence does not establish a generic frame-drift rule. This later packet
has no six `aaac90` row queries/returns; importing those from another run
would invent a call that was never captured. No same-call terrain broadphase,
ordered contact list or force trajectory is proved here. Other tyres and
signed-zero/degenerate endpoint cases are not covered by this R1 observation.
