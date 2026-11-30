# R1 Fy force producers immediately before the anchor loop

Static boundary audit, 2026-11-30. Evidence is the retained unpacked ModMode
analysis PE at `tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`
(SHA-256 `f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
its `0x1400b82e0.c` decompilation, and fresh GNU objdump disassembly of
`0x1400b88c1..0x1400b8e1d`. The corresponding installed packed ModMode file
has SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
These addresses are preferred VAs in the analysis PE; subtract `0x140000000`
for an RVA in the loaded image. Runtime instrumentation must check the actual
in-memory instruction bytes.

`FUN_1400b82e0` builds the structural force vector in this order:

1. `FUN_1400ba210` dispatches the eight-color bulk-cell assembly, using
   `FUN_140998610` for optional rotation refresh and `FUN_140998380` for bulk
   forces. Existing first-Fy native packets measure force at entry and after
   this dispatcher; the source-rebuilt bulk force differs by at most
   `6.549826576191286e-14 N` at the same entry state
   (`r1-fy-first-step-bulk-parity-20261130.md`).
2. The inlined link loop ends at `0x1400b88bb`. For each non-null one of four
   neighbor pointers in state slots `+0x50..+0x68`, it forms the current
   center-to-center displacement from state positions `+0x30..+0x40`, its
   length `L`, unit direction `u`, and `L-L0`. Its piecewise elastic scalar
   uses the prepared link's compression/extension coefficients and QSA
   transition controls at `+0x130,+0x138,+0x140`. The projected relative
   velocity adds a damping scalar. Both scalars multiply `u`; force is added
   to the current state `+0,+8,+0x10` and subtracted from the neighbor.
   The exact branch formulas are retained in `0x1400b82e0.c`; this summary
   does not replace its piecewise law with a single Hooke coefficient.
3. After link-loop exit, `0x1400b88c1` begins setup of the **last pre-anchor
   force producer**, the inlined pressure-quad loop. Its section/body loop
   starts at `0x1400b8912`/`0x1400b8940`. The first boundary layer negates
   the incoming pressure scalar; the other takes QSA `+0x38`; each is
   multiplied by `1/12` at `0x1400b8957`. For quad state vertices
   `A,B,C,D` (neighbor pointers `+0x50,+0x58,+0x60`), it adds four oriented
   cross-product contributions in order: `(B-A)×(C-A)` to A/B/C,
   `(C-A)×(D-A)` to A/C/D, `(B-A)×(D-A)` to A/B/D, and `(C-B)×(D-B)` to B/C/D.
   The factor is signed pressure/12. The final component store before the
   anchor is `0x1400b8dae` (`movsd [rcx+0x10],xmm2`); `0x1400b8db3..0x1400b8df6`
   only advances/branches loop indices. The anchor setup begins at
   `0x1400b8dfc`. This matches the independent pressure transcription in
   `tyres/reconstruction/qsa_pressure.py` and
   `docs/tyre/rf2_qsa_pressure.md`.

Therefore the force at `0x1400b8dfc` is the sum of initial, bulk, link and
pressure terms. It is **not** an isolated bulk or pressure force. The existing
stage24 and first-Fy packets stop after bulk and after the full assembly; they
do not isolate this immediate pre-anchor vector. A stopped-state endpoint
partition in `r1-onepoint-fy-endpoint-force-partition-20261130.md` subtracts a
*calculated* tether from final force and is likewise not a native pressure
measurement.

The minimal discriminating native observation is one same-call force-vector
snapshot at `0x1400b88c1` (after links, before pressure) paired with the
already prepared pre-anchor hook at `0x1400b8dfc`. Their componentwise
difference is the actual native pressure-loop contribution for that step.
Require exact source/TGM hashes, matching thread, force-call count, state
allocation, positions and step number, and read complete state records; then
compare this delta with `pressure_quad` from the same native positions and
pressure controls. A pre/post-anchor pair alone tests the tether increment but
cannot assign the opposing pre-anchor force among bulk, links and pressure.
No new live measurement was made for this note. The pressure source's full
gas-state provenance, finite-state convergence and which earlier force term
drives the Fy residual remain unproven by this static audit.
