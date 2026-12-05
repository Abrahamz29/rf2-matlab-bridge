# R1 linked ring and positive abrasion run, 2026-12-05

Native source: `tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1/`.
Root controlled a fresh ModMode instance, loaded the unchanged pinned R1 TGM
after the five observers armed, read back **Deflection 0.050000 m**, **Long Vel
20.00 m/s**, **Slip Ratio 50.000%**, **Rot Angular 92.31 rad/s** and
**FreeRolling off**. Thermodynamics, Wear and Rigid Ring were on; starting
pressure 150 kPa gauge and temperature 25 °C. The native recorder completed
four runtime steps on one runtime pointer/thread and stopped after a positive
wear step plus the following force/ring step. Root then stopped its process.

| Stage | Same-run result | Limit |
| --- | --- | --- |
| First collision/admission | Source late terrain/BVH and ordered admission generate **63 contacts** and **133,056/133,056** contact-pool bytes at force entry. | Flat two-triangle terrain branch; other terrain/grid branches remain open. |
| Material input | Before the first force, **240+240** bytes of terrain material descriptors and **4** RGBA bytes were captured. The descriptor extent/RGBA used by the first native cache equals these pre-force bytes. | Subsequent descriptor immutability is inferred from this static scene, not separately reread every step. |
| First force → second sector/gas | Source collision pool feeds source cache/force, then its own thermal pool feeds source sector and gas: **7,776/7,776**, **450/450**, **4/4** bitwise; source force/moment equals the post-gas ring input. | Ring and second collision still require their own state transition. |
| Coupling and ring frame | Source `988a30` coupling matches **56/56** captured fields per step; source frame matches **41/41** per step, **164/164** total, max error zero. The first source force/moment feeds coupling and frame directly. | Actual drift-dt spill was not recorded; preflight `1/SampleRate` is used. |
| Later force and wear | Source force for steps 2, 3, 4 gives zero F/M and contact-field errors, with 66/68/63 active contacts. First positive removal is step 3: **8/8** source thicknesses exact, maximum `2.4740040033104094e-08 m`. All eight source thicknesses persist bitwise to step-4 force entry. Step 4 removes thickness in **33/33** source cells, maximum `5.124955843906209e-08 m`. | Dynamic collision/sector entries from step 2 onward are native intermediate inputs, so this is not yet a source-only four-step trajectory. |

The entire force-leave pool equals gas-entry pool at each step. Gas-entry and
gas-leave pools are equal; force/torque and body states carry through gas,
coupling, frame and runtime boundaries. Native collision-leave pool differs
from force-entry pool at steps 2 and 4 because sectors intervene. Every
changed byte belongs to the first six 64-bit thermal values of a contact
cell (`+0x00..+0x2f`); no geometry/contact-identity bytes differ. In the
captured second step, source sector replay matches **450/450** temperatures,
70 timer/history fields, 90 thickness/reciprocal pairs and 90 coupling quads
bitwise. Runtime-entry angular speed is the correct epoch; sector-entry angular
speed matches only 352/450 temperatures. Source gas matches four fields
bitwise. Later sector calls are not separately captured in the motion stream.

The ring phase packet reads body offset `0x00..0x14f`; the final eight bytes
needed for the third principal inertia are taken from same-step gas-leave
runtime header and accepted only if equal to same-step runtime-leave. They
are equal in all four steps. Runtime-entry inertia differs before the first
collision, so that earlier epoch is not substituted. The native coupling
output's damping-power scalar at runtime `+0x1408` was not present in the
armed script; no direct scalar parity is claimed for it.

Reproduce the bounded comparisons:

```powershell
python tyres/tools/analyze_r1_linked_wear_motion.py tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1 --out tyres/output/reconstruction/NEW-r1-motion.json
python tyres/tools/compare_r1_linked_ring_frame.py tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1 --out tyres/output/reconstruction/NEW-r1-ring.json
python tyres/tools/compare_r1_linked_wear_force_steps.py tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1 --out tyres/output/reconstruction/NEW-r1-wear-force.json
python tyres/tools/compose_r1_linked_runtime.py tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1 --out tyres/output/reconstruction/NEW-r1-composed.json
```

Current minimal source-only trajectory gaps: carry the source ring leave into
the next runtime's lookup/geometry preparation, update all 504 segments and
terrain queries at the next collision, reproduce active-list persistence,
pruning and admission, then feed the source sector's temperature pool into
each later force phase. The first force → coupling → frame chain is already
directly composed and exact; later runtime preparation and collision are the
next producer boundary. The new capture supplies native intermediate states
for direct checks but does not by itself prove these upstream producers.

See also `references/rf2-reconstruction/r1-source-force-ring-composition-20261205.md`
for the direct coupling/frame source composition and its input perturbation
check.

Local sources: unchanged pinned R1 TGM; same-run raw packets and comparison
reports under `tyres/output/reconstruction/`; retained ModMode code and
`tyres/reconstruction/` modules. No external source used.
