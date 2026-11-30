# Sport225 Case 5: contact-plane offset gate at steps 97–128

Date: 2026-11-30. This is a read-only check of the retained native Case-5
capture `tyres/output/reconstruction/sport225-case5-counter127-native-20261130`
and the source translation in `tyres/reconstruction/qsa_pressure.py` and
`qsa_feedback.py`. No new tTool run or binary analysis was used.

At the captured exit phases, the QSA plane normal is exactly `(0,1,0)` and
its offset is `-0.3163563536131832 m`. The native minus source-start offset
is `-4.908320438978819e-8 m`. All `49*2*122` native node positions
were scanned from each retained state packet (`0x2d0 + i*0xb0 + 0x30`, three
binary64 coordinates). The smallest Y and smallest clearance above the
*native* plane were:

| Step | Minimum node Y, m | Minimum clearance, m |
| ---: | ---: | ---: |
| 97 | -0.3150975677954468 | 0.0012587858177364 |
| 112 | -0.3151240871776807 | 0.0012322664355025 |
| 127 | -0.3151525261944389 | 0.0012038274187443 |
| 128 | -0.3151544881231320 | 0.0012018654900512 |

No node crosses either run's plane at these four sampled phases. The native
header also holds `target_x=target_z=patch_force_x=patch_force_z=0` and
`width_parameter=-1` in all four. Under the reconstructed `plane_penalty`,
the offset affects plane force only when penetration is positive. Under
`feedback_prepare`, an automatic width update that reads the offset requires
a nonzero prepared patch force; zero targets leave these forces at zero.
Thus the *known* source force and feedback paths cannot make the 49 nm
offset difference explain the observed node divergence **at these sampled
states**. It remains possible that an unrecorded intermediate step crosses
a condition or that an unmodeled consumer reads the offset. The absolute
global scheduler counter also differs by 1000 and was not ruled out here.

The existing counter-127 comparison first observes a node mismatch at step
112 after exact step 97, placing the first divergent integration in 98–111.
The prepared counter-111 native bracket is still the decisive next oracle.
This gate only removes an unsupported shortcut that would attribute the
divergence to the recorded plane-offset variance.
