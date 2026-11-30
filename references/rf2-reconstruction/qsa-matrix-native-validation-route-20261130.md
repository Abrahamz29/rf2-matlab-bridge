# Native QSA matrix validation route

Reviewed 2026-11-30 from local TGM sources, the R1 virgin Fy and late-run
packets, the retained `0x14099f260` case schedule, and the matrix recorder.
This is a capture route, not a claim of a newly completed native matrix.

## Corrected R1 capture gate

The R1 source
`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`
(SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`)
declares five gauge pressures, three carcass temperatures and four squared
rotation speeds. The native structural case index is
`5 * ((p*3+t)*4+r) + case`, with five cases per grid point. Its structural
index interval is therefore **0..299**. The older matrix recorder used 410
as this structural bound and required the live axis product times five to
equal 410. That gate would reject a valid R1 case-4 return because the axis
product is 300. It is now 300, with the source-axis count covered by a test.
The larger automation can also include patch tests; those must not be used
as a bound for structural matrix cases.

The recorder is otherwise a same-epoch gate at the successful case-4 return:
it copies the 36 native matrix doubles and corresponding LookupV2 header
plus the state and profile. `audit_native_qsa_matrix.py` then compares the
stored twelve inverse fields with the algebraic inversion. That audit does
not independently validate the five preceding structural equilibria.

## Next bounded native experiment

1. Use one fresh, source-hashed tTool instance and start the unmodified R1
   source at structural test zero. Arm the existing recorder only after an
   exact idle identity snapshot and before Run Automated. The run must
   observe all five completed cases at one operating point; a timer or
   intermediate force residual is not a substitute for a case-4 return.
2. Bound wall time and sample the native Fy convergence barriers. The prior
   R1 zero-gauge-pressure, 273.15 K, zero-rotation Fy case exceeded its
   0.0164099689 N completion threshold at eight consecutive sampled
   barriers between steps 722799 and 723499, including a large force
   excursion. Repeating an open-ended run of that point without diagnosing
   the early trajectory discrepancy has poor evidence value.
3. If that first point again stalls, try an **isolated diagnostic TGM copy**
   derived from a validated source with a single positive gauge-pressure,
   temperature and zero-rotation operating point. Preserve its exact source
   hash, parameter provenance and all unchanged construction records. A
   completed point from this modified source validates the algorithmic
   matrix chain only for that point; it does not validate the original R1
   grid or a production lookup. Adapt the recorder's source hash, dimensions,
   profile identity and structural limit to that specific copy, then rerun
   the same decoder/audit checks.

The lower-cost stock fallback is
`BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm`: 49 profiles,
122 sections, two layers = 11,956 state nodes, versus R1's 28,980. Its
strict source initialization was independently checked at 298.15 K, with
mass discrepancy below 2e-15 kg. It also contains a legacy LookupData
payload. This makes it a better-grounded source than the smaller generated
`model_full` file (31 profiles × 100 sections × two layers = 6,200 nodes),
which lacks a saved lookup and has no recorded native acceptance. A smaller
mesh reduces per-step work but does not guarantee convergence.

For any source, verify the exact native EXE/TGM hashes, the five completed
case IDs, native ring observations, the 36 matrix doubles, twelve stored
inverse entries and saved record byte range in one epoch. Compare the
reconstructed five observations and matrix entries separately before the
algebraic inverse check. One completed matrix point still does not prove all
LookupV2, PatchV1, runtime contact or physical force behavior.

Local sources: `docs/tyre/rf2_matrix_pipeline.md`,
`docs/tyre/rf2_sport_source_initialization_audit.md`,
`references/rf2-reconstruction/r1-qsa-fy-batch-progress-v3-findings.md`,
`references/rf2-reconstruction/qsa-native-completed-matrix-capture-plan.md`,
`tyres/tools/capture_rf2_qsa_matrix.py/.js`, and
`tyres/tools/audit_native_qsa_matrix.py`.
