# Sport225 source LookupV2 precursor: 217 of 220 doubles

`tyres/tools/build_sport225_source_lookup_precursor.py` joins three
independently available source products into indexed JSON:

- Header 0–8: all 11,956 positions and masses from the converged source
  Case-0 checkpoint; TGM authoring geometry and `RimVolume`; source
  total/ring inertia, center/rotation and gas-volume observers.
- Header 12–23: the 12 packed inverse entries recomputed from the source
  6×6 compliance and checked against the source matrix report.
- Profile 24–219: 196 doubles from
  `lookup_profile_from_solved_state` on the same source Case-0 state and
  TGM authoring geometry.

The output is
`tyres/output/reconstruction/sport225-source-lookup-precursor217-20261205.json`.
It has 217 indexed values, their individual provenance and comparison
statistics. **Header indices 9, 10 and 11 are absent**; source PatchV1
volume over seven cases is still needed. The tool has no complete-record
writer and inserts no placeholder values. A fresh CLI run produced the
same JSON bytes (SHA256
`c0f18dd67780b1d959fafc8c0228e8ac9ecc7bfa7a6d23b0f63d73a97a57a956`).

The retained native one-point record is read only after the source values
are computed, as a comparison oracle. Against it, source header 0–8 has
0/9 exact doubles, with maximum absolute difference
`1.4652723479002816e-12`; the packed inverse has 8/12 exact, maximum
`8.298666216433048e-07`; the profile has 1/196 exact, maximum
`2.656347364293765e-12 m`. These are explicit source-versus-native
comparisons, not claims that the 217 values are native bit replicas.

The JSON binds the source Case-0 report/checkpoint, complete source matrix
report, matrix-builder and profile-observer code hashes, TGM and native
oracle packet. Case-0 integration is source-only but inherits the documented
native idle-snapshot initial condition. Header 9–11 and a complete TGM
LookupV2 record remain outside this artifact.

Sources: pinned local Sport225 TGM, source structural checkpoints and
matrix report, retained native one-point packet for comparison only.
