# Sport225 Case 0: observed initial UI getter chain

Measured 2026-12-01 in fresh native ModMode process 57664 with the pinned
one-point Sport225 TGM and executable. Retained packets are in
`tyres/output/reconstruction/sport225-case0-initial-getters-20261201-run3/`.
The capture validator checked packet hashes, process and TGM identity,
phase order, allocations, thread continuity within calls and native call
sites. `compare_sport_case0_initial_getters.py` independently rebuilt the
Case-0 state from the TGM and compared each force call boundary; its report is
`tyres/output/reconstruction/sport225-case0-initial-getters-source-parity-20261201.json`.

The native sequence was: `9917e0` setup return with QSA case index still
`0xffffffff`; `99f260` then assigned index 0; two calls of UI convergence
getter `7e7a50`, each calling `9a44c0` and axisymmetric force assembler
`0b7280` at return RVA `9a4522` with rotation refresh 0; then first
`9a3cd0` integration. All calls were on thread 43048. The getter chains
changed 294 and 196 force rows respectively, while position, velocity,
per-node contact and selected bulk-cell bytes remained unchanged. This
directly identifies the pre-integration force writer that the previous
Case-0 parity analysis had inferred from the entry force pattern.

The source TGM-built state and source `assemble_axisymmetric` with two
no-refresh calls match native forces, positions and velocities bitwise at
setup, before/after each force call, and before/after first integration:
35,868/35,868 components in every vector field at all seven compared
boundaries. Mass and plane-contact fields match 11,956/11,956 rows.
The first-step entry and exit tracked fields also match the earlier
20,000-step native invocation, 11,956/11,956 rows per field. Whole state
packet hashes differ across processes because the state includes allocation
addresses at offsets `+0x50..+0x8f`.

This establishes the actual writer and source arithmetic for this two-getter
start. It does **not** show that getter count caused the observed 18,000 vs
20,000 Case-0 completion split. The 18,000-step diagnostic folder
`sport225-case1-entry-diagnostic-20261130-1912/` contains only `before.json`;
its recorder failed at the obsolete hardcoded Case-0 completion gate before
serializing the in-memory getter array. The earlier recorder admitted getter
events only while controller `+0x23a4` was running and QSA case index `+0x258`
was 0 or 1. Thus it cannot establish that the 18,000-step branch had zero
pre-step getter calls. A comparable zero-getter native start and its
scheduler/force history would be needed to test that causal explanation;
later convergence and display timing remain separate effects.

Sources used here are local retained native packets, the installed ModMode
decompilation in `tyres/output/reconstruction/modmode-runtime/`, the pinned
TGM, and the repository's QSA reconstruction. No external source was used.
