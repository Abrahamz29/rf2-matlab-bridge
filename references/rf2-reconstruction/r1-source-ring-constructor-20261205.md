# R1 ring damping and mass from the source TGM

Checked 2026-12-05 against constructor-leave packet `thermal/016` in
`tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1`.
The packet hash, runtime, thread and source TGM are checked by
`tyres/tools/compare_r1_initial_ring_constants.py`.

The constructor's current Runtime52 is reproduced in all 52 float32 values
from the R1 TGM at the declared scene pressure `150000 Pa` gauge,
temperature `298.15 K` and **zero rotation squared**. Using the then-stored
ring angular velocity instead reproduces only one of 52 fields. Start
lookup and later running lookup therefore have distinct input epochs.

The TGM supplies `RingMass`, `RingInertiaStandard` and six
`TemporaryRingDamper` ratios. With unit mass/inertia multipliers and the
default six unit spring multipliers, all 16 observed mass, principal
inertia, spring and damping scalars match bitwise. Native constructor
`9b2f52..9b3067` computes damping from initial diagonal stiffness:

- Translation: `ratio[i] * ((sqrt(mass) * 2) * sqrt(Kdiag[i]))`.
- Rotation: `ratio[i+3] * (sqrt(Krot_diag[i] * inertia[i]) * 2)`.

The selected Runtime52 stiffness indices are `12,14,14` for translation and
`19,22,22` for rotation, using zero-based indices. Multiplication and
square-root order are preserved by `runtime_ring_damping.py`. Constructor
`0b2580` sets the spring multipliers to one; the R1 file does not override
them. This is the initial damping preparation, not a recalculation from
each subsequent running lookup. The comparison rejects non-unit R1 mass/
inertia multipliers rather than assuming unvalidated scaling behavior.

Report:
`tyres/output/reconstruction/r1-source-initial-ring-constants-20261205-run1.json`.
The four-step ring composer passes these generated spring/damper values
directly into coupling and also obtains base ring mass from the TGM in the
prefix. All four steps remain exact:
`tyres/output/reconstruction/r1-linked-four-source-ring-damping-steps-20261205-run1.json`.

Initial scene pressure/temperature and incoming motion remain explicit inputs.
The later contact/thermal pool loop and sector mass moments are separate
producers. Sources: pinned local R1 TGM, local ModMode constructor/default
disassembly and retained linked native packets; no external source used.
