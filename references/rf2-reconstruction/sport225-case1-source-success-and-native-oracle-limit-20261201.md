# Sport225 Case 1: matched source continuation and native oracle limit

Date: 2026-12-01. Local project evidence only.

The bounded source continuation started from the verified Case 1 checkpoint at
local step 5,000, following successful Case 0 at 20,000 steps and Case 1 entry
at controller display counter 22. Its final validated checkpoint is
`tyres/output/reconstruction/sport225-case1-counter22-to-success-20261201/segment-11-target-48000.checkpoint`.
The associated report is `segment-11-target-48000.json` in the same folder.
At local step 48,000 (global scheduler counter 68,000), the source convergence
residual was 0.00013241856621409685 N, below the 0.00019311250722447982 N
threshold, and the source declared completion. The final source display
counter was 69. The checkpoint manifest SHA-256 is
`caf32edf907b0ba3022a9a7cb183f3aca0de1d6f7c6efbd22125cac47d2732e9`.

The prior native 48,000-step packet at
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568/early-1.bin`
matches executable and TGM hashes and its Case 0 terminal node state matches
the display-20 native branch. It does not record controller display phase or
getter chronology at Case 1 entry. Therefore its full Case 1 terminal state
cannot be attributed to the display-22 branch; no final state equality claim
is made from that packet. The local identity-gate evidence is
`tyres/output/reconstruction/sport225-case1-counter22-to-success-20261201/oracle_identity.json`.

The read-only recorder `tyres/tools/capture_rf2_sport_case1_success.py`
captured a fresh native run under
`tyres/output/reconstruction/sport225-case1-success-display22-20261201-run1`.
The validator confirmed Case 0 at 20,000/display 20, Case 1 entry at display
22, and the same process, thread, QSA allocation and node allocation through
the Case 1 success return at local step 48,000/global counter 68,000. The
success display counter was 69 and the recorder observed 136 getter calls.
The validated success packet SHA-256 is
`c8b2a60fd81f1dba4983ba0c0bb535102f41a05a961d6040c3014df0c501b5d3`.
Its complete comparison report is `source-comparison.json` in that run folder;
`tyres/tools/compare_sport_case1_success.py` reproduces it offline.

At success, native/source residuals were 0.0001324181390840519 N and
0.00013241856621409685 N, respectively. Native minus source is
-0.00000000042713004495625005 N. Both pass the same completion test. Of
11,956 node rows, stored force is bitwise equal in 11,662, velocity in 0,
position in 116, mass in all 11,956, and plane contact in all 11,956. The
largest absolute component difference is 3.5520400842870004e-08 N among
active force rows, 1.1241063475608826e-06 N among inactive force rows,
5.1033919609644026e-11 m/s for velocity, and
3.747002708109903e-15 m for position. The inactive force rows do not
participate in the axisymmetric completion residual.

The scheduler counter 68,000 and stagnant sample count 0 match exactly.
Native/source previous mean differs by -3.921821603363948e-10 N; the
previous-previous mean differs by +3.741294792415986e-10 N. Ramp is 1.0
in both; native/source damping is 0.9994810743991389 versus
0.9994810743991545. Native controller memory records display 69 and the
running flag 1 at the success-return hook. The source checkpoint tracks
display and scheduler controls but does not serialize the native controller
object or 49 profile records. The new native profile packet differs bytewise
from the old unphased run's profile; those records include runtime addresses
and solver data, so this is not a source-profile mismatch claim.
The source checkpoint also does not retain the native per-node previous-force
and auxiliary slots, so their equality to the source cannot be tested here.

The old native success packet's entire 2,104,256-byte node-state array and
40-byte scheduler block are bitwise identical to the new phase-identified
success packet. Thus it recorded the same final node/scheduler state, despite
its missing entry-phase metadata. This equality does not reconstruct the old
run's getter chronology.
