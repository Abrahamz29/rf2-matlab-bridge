# Sport225 Case 2: independent success and early matrix response

Checked 2026-12-04. The independent Sport225 one-point Case-2 solver started
from the source-only, native-validated first integration step, resumed through
three bounded checkpoints and met the unchanged structural threshold at
exactly **30,000 local steps**. Its cumulative scheduler counter is **98,000**,
display counter **100**, and residual **0.00016560232559769636 N** against
threshold `0.00019311250722447982 N`. The source report and complete
checkpoint are respectively
`tyres/output/reconstruction/sport225-case2-source-bounded-seg03-20261204.json`
and the matching `.checkpoint/` directory. The earlier segments ended at
11,661 and 21,795 local steps, with residuals `0.06785060716909216 N` and
`0.0021855708815774325 N`. Every segment wrote and read back a hashed
checkpoint. The final result is a genuine converged source Case 2, not a
partial lookup cell.

The fresh same-process native success is
`tyres/output/reconstruction/sport225-case2-success-20261204-run2/`.
Its Case 0, Case 1 and Case 2 complete at 20,000, 48,000 and 30,000 local
steps. At Case-2 success, native and source **step, scheduler, display, ramp,
damping, all stored scheduler means and convergence residual are exact**.
The comparison report is
`tyres/output/reconstruction/sport225-case2-success-native-source-comparison-20261204.json`.
The reproducible combined terminal and matrix audit is
`tyres/tools/compare_sport_case2_success.py`; its fresh report is
`tyres/output/reconstruction/sport225-case2-success-combined-recheck-20261204.json`.
It revalidates the native capture, packet hashes, TGM/executable identities,
source report and checkpoint hashes, and the 30,000-step provenance before
comparing state fields. All **11,956 stored-force vectors** and masses and
plane-contact scalars are bitwise equal. All 98 active position and velocity
vectors are bitwise equal. Of the 11,858 inactive vectors, 95 velocities
and 98 positions differ in the last bits; their largest component differences
are `1.0842021724855044e-19 m/s` and `5.551115123125783e-17 m`.
All **54,000 decoded binary64 values** in 144 selected bulk cells match,
including historical rotations. This sample covers sections 0, 1 and 121;
it is not a full 5,856-cell assertion.

The Case-2 success packet ends at QSA header byte `0x2a0`, before the live
compliance matrix at `QSA+0x2b8`. A separate linked capture,
`tyres/output/reconstruction/sport225-case3-linked-firststep-20261204-run1/`,
reads that matrix in the **same Case-2 callback**. Its native entries are
`C[18] = 5.262657077345896e-08` and
`C[21] = 7.69027226818519e-06`.

The source ring observer was applied to the independently converged Case-0
and Case-2 checkpoint nodes, using the pinned TGM `RingAndRim` factors,
native snapshot profile geometry, and the already validated native CRT
atan/trigonometry helpers. Its matrix predictions are
`C[18] = 5.262657078439767e-08` and
`C[21] = 7.690272268183413e-06`, differing from the live native entries
by `1.0938709212295143e-17` and `-1.777075123339522e-18` respectively.
See `tyres/output/reconstruction/sport225-case2-source-ring-matrix-comparison-20261204.json`.
Applying that same observer to **native Case-0 and native Case-2 nodes**
from the linked capture yields both live matrix entries bitwise exactly; see
`tyres/output/reconstruction/sport225-case2-native-ring-isolation-20261204.json`.
Thus the observer/reduction is exact for native input nodes. The small
source-only matrix discrepancy is not localized between baseline and Case-2
node-state differences by this test.

At every 1,000-step boundary, the source solver applies the Case-1
display/getter policy. The native Case-2 first-display capture confirms that
policy at step 1,000, including two getter calls; the intermediate Case-2
boundaries were not individually captured. Matching final controller and
state fields support, but do not prove, each unobserved intermediate boundary.
The native packets are sequential reads of multiple allocations; full
thread-atomicity is not claimed. A complete structural matrix still requires
the independently converged full-3D Cases 3 and 4.

Local sources: pinned Sport225 TGM, independent source checkpoints, retained
ModMode packets and local observer/solver code. No external source was used.

Reproduce the combined audit from the repository root with a fresh output path:

```powershell
python -B tyres/tools/compare_sport_case2_success.py --out tyres/output/reconstruction/sport225-case2-success-combined-RECHECK.json
```

Two independent invocations of this CLI produced byte-identical reports.
