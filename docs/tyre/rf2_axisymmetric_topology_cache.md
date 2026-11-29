# Axisymmetric topology reuse (2026-11-29)

`tyres/reconstruction/qsa_bulk_topology.py` prepares the existing bulk-cell
index once per bounded block. It caches endpoint tuples and index locations,
not geometry, forces, material values or rotation records. Assembly retains
the native sector 0 then sector N-1 accumulation order. Every step checks group
dimensions and the identity of **every** immutable endpoint tuple, including
inactive sectors. Changed endpoints fail explicitly; mutable endpoint arrays
use the original path. Dynamic finite checks remain enabled.

`reuse_bulk_topology=True` is the default for the structural block and bounded
driver. The controller calls that default; no additional CLI switch is needed.
`reuse_bulk_topology=False` selects the original index-building path in both
the structural block and axisymmetric bounded driver. The callback dimensions
regression still passes: current assembly settings are read each step.

Validation: 18 targeted tests passed, including complete 1000-step block
equality with only the cache switch changed. An actual R1 Fx frame 58 state
also produced identical complete states and traces over 128 steps, including
four rotation refreshes. Two alternating timings were 5.343/5.104 seconds with
reuse versus 7.557/7.560 seconds without (about 29–32% less time). A preliminary
32-step timing was noisy and showed no benefit; the longer comparison is the
reported measurement, not a guaranteed speedup across systems.

Evidence/results:
- `references/rf2-reconstruction/qsa-axisymmetric-assembly.md`: traversal source.
- `references/rf2-reconstruction/r1-axisymmetric-topology-parity.json`: checkpoint
  identity, equality result, timings and profiler hashes.
- `references/rf2-reconstruction/r1-auto-frames51-58-compiled.json`: completed
  preceding batch and exact checkpoint hashes. Fx remains unconverged at 58.
- Local reproduction: `tyres/output/reconstruction/benchmark_axisymmetric_topology.py`.

The current profile still spends substantial time validating allocated dynamic
buffers. Those checks were preserved. This optimization does not establish
native multiframe trajectory parity or completion of the five structural cases.

