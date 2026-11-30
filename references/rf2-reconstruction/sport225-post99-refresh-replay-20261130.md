# Sport225 post-99 force refresh replay

Observed 2026-11-30 from the native Case-5 capture
`tyres/output/reconstruction/sport225-case5-111-20261130-1827` and a
hash-bound source replay. The baseline comparator result is
`tyres/output/reconstruction/sport225-case5-111-comparison-20261130-1827.json`;
its first mismatch is `counter99_scheduled.current_force`. All selected fields
through `counter99_exit` match bitwise. The native interval from step-99 exit
to the next step entry changes only `current_force` on all 11,956 nodes.

The existing `refresh_observation` in
`tyres/reconstruction/qsa_relaxation_driver.py` models the optional native
`9a44c0(recompute=1)` path: assemble forces at the current positions and
velocities, without drift or rotation refresh. An opt-in comparator experiment
calls it once **after** the adaptive update for step 99, before comparing
`counter99_scheduled`; normal replay remains the default. The command is:

```powershell
python -B tyres/tools/compare_rf2_sport_case5_111.py tyres/output/reconstruction/sport225-case5-111-20261130-1827 tyres/output/reconstruction/sport225-case5-source-counter32-refresh-20261130-1827 tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm tyres/output/reconstruction/native/rf2_bulk.dll tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --out tyres/output/reconstruction/sport225-case5-111-refresh-comparison-20261130-1827.json --deadline-seconds 1800 --ui-refresh-after-counter 99
```

The separate result JSON reports `conditional_dynamic_exact_selected`, no
first mismatch and `target_reached` at step 112. At each of ten selected
exit/next-entry phases (97, 99, 103, 107, 112), positions, velocities,
current forces and previous forces match in all 35,868 binary64 components
per vector, and persisted cell rotations match in all 527,040 binary64
components. The replay took 219 s. The result preserves the measured
cross-run plane-offset difference of -4.908320438978819e-8 m and global
scheduler counter difference of -1000; it does not claim same-invocation
control identity or parity at unobserved intermediate steps.

Static native analysis identifies the tTool `Convergence Criteria` UI getter
(RVA `0x7e7a50`) as a likely caller of `9a44c0(recompute=1)` between the
100-step batches, while the structural step scheduler calls that routine
with `recompute=0`. See
`sport225-step99-ui-force-refresh-candidate-20261130.md`. The exact source
replay proves that the optional recompute operation explains the observed
force and downstream state values. It does not dynamically identify the
native caller. A bounded hook around the getter and force assembler can
settle that attribution.

Model implication: the QSA force assembly need not acquire a new physical
term to explain this divergence. A separate tTool block/UI observation event
can refresh forces and thereby alter the next integration's input. Keep that
event distinct from the tyre material and contact laws.
