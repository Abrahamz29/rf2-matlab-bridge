# Sport225 Case 1 source pilot from corrected Case 0

Checked 2026-11-30 with local ModMode `0x14099f260.c`, the corrected source
Case-0 completion checkpoint and the fresh combined native structural
capture `sport225-case0-firststeps-combined-20261130-pid46568/`. The bounded
pilot is `tyres/tools/pilot_sport_case1_from_case0.py`. It never uses the
native Case-1 return state as an iteration seed.

The native structural controller initializes every structural test through
`9917e0`; its temporary saved-position count is zero for tests 0–4. Thus
Case 1 starts from freshly prepared TGM geometry. It carries the process
adaptive history and the previous QSA ramp/damping, rather than the Case-0
node positions. The source Case-0 checkpoint has global scheduler counter
20,000, ramp `0.9035999999999831` and damping
`0.9994957649346183`; the native Case-0 return damping differs by about
`1.22e-12`. `structural_settings` sets Case-1 X force to
`40*total_mass = 452.45002889791925 N`, and the native Case-1 return
header contains this exact selected-force vector, zero selected torque,
335425 Pa absolute pressure and 353.15 K. The native Case-1 return occurs
at local step 48,000, global scheduler count 68,000.

The pilot validates the source Case-0 completed report and hash-bound
checkpoint, rebuilds fresh Case-1 source state and runs four relaxation
steps. With **two** pre-integration force recomputes as an explicit
diagnostic choice, the combined force error falls from
`182.0808957551621 N` at step 1 to `151.14129835673884 N` at step 4;
the global scheduler reaches 20,004. Its ignored report is
`tyres/output/reconstruction/sport225-case1-from-source-case0-pilot-v2-20261130.json`
(SHA-256 `883771172dcd545a1e61b41fd1d1e4d219e5bb8ae8e8e27c10e73aeaeb69e3b4`).
The source run is independent, bounded, and does **not** establish native
same-step parity.

The exact number of Case-1 pre-integration force recomputes is not observed.
The pilot exposes it as `--entry-recomputes 0..3`; even the first-step
force completion metric can agree across choices while the integrated
motion differs. A Case-1 call-entry packet is needed to choose that input
without fitting to the final output. For full 48,000-step convergence, a
separate resumable Case-1 runner must preserve the source scheduler and
Case-1 force/rotation state. No Case-1 lookup or matrix field is claimed
from this four-step pilot.

Reproduce:

```powershell
python -B tyres/tools/pilot_sport_case1_from_case0.py --entry-recomputes 2 --steps 4
```
