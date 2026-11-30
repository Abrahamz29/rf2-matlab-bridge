# Thermal and wear completion boundary (2026-11-30)

Scope: retained local ModMode decompilation and R1 comparisons. This is a
read-only evidence synthesis for the installed executable, not a new native
measurement or a claim of physical tyre accuracy. Source: local retained
`tyres/output/reconstruction/modmode-runtime/0x140989870.{c,asm}`,
`0x14098d510.{c,asm}`, `0x1400b2380.{c,asm}` and
`0x1400b2210.{c,asm}`; algorithm and capture provenance are in the linked
notes below.

## Boundary between QSA matrix and running tyre

The QSA structural lookup is indexed by pressure, carcass temperature and
squared angular speed. Its 6x6 compliance construction and inverse record are
static test outputs; heat history and wear are **not additional LookupV2 axes**.
At runtime, changing gas temperature/pressure selects structural lookup
weights, while the contact's five temperatures, remaining depth, history
coordinate and wear-grip factor change the friction/force calculation over
time. The relevant boundaries are
`docs/tyre/rf2_matrix_pipeline.md`,
`references/rf2-reconstruction/runtime-gas-pressure.md` and
`references/rf2-reconstruction/runtime-contact-friction-inputs.md`.

## Already reconstructed and checked

| Stage | Evidence and actual limit |
| --- | --- |
| TGM to prepared thermal/wear constants | Nine material groups, heat capacities and coupling fields match 462/462 compared native binary64 values after adding sector and abrasion/wear-table producers. This is source preparation for the R1 fixture, not dynamic state generation. `runtime-source-thermal.md`, `runtime-source-wear-sector.md`. |
| Sector update | `runtime_sector_thermal.py` implements ordered ten-cell exchange, convection, radiation and history update. One isolated native R1 step matched 450/450 temperatures across 90 states and its timers/thickness/couplings; a later source-constant overlay matched 285/285 compared temperatures. The initial 648-cell state was supplied from capture. `runtime-sector-thermal.md`, `runtime-source-wear-sector.md`. |
| Contact heat and removal | `runtime_thermal_contact.py` and `runtime_heat_wear.py` encode pre-bristle half-step depth transfer, surface exchange, post-bristle abrasion/depth removal, heat writes and wear-grip interpolation. A two-bristle comparison matched 44/44 contact state updates on the admitted unaffected-sector subset, with captured initial state and inputs. `docs/tyre/rf2_runtime_thermal_contact_order.md`, `r1-native-two-bristle-thermal-comparison.json`, `runtime-thermal-replay-inputs.md`. |
| Force feedback | The contact friction producer samples history from contact `+f0`, multiplies by wear grip at `+f8`, and mixes contact `+20` temperature with terrain temperature before coefficient curves and WLF/log-speed handling. Thus wear/heat can alter forces even at fixed structural lookup point. The full 54-contact force-phase replay is exact with source-produced thermal and wear constants, but dynamic temperatures, wear and contacts are captured. `runtime-contact-friction-inputs.md`, `runtime-source-wear-sector.md`, `tyres/reconstruction/runtime_force_phase.py`. |

The single-step and force-phase results prove arithmetic at stated boundaries.
They do not prove an independent thermal/wear trajectory from a cold TGM and
scenario. The `runtime_force_phase.py` result explicitly labels dynamic
thermal flags and state as captured. The phase-linked audit records measured
sector, gas and coupling deltas but lacks the full thermal grid and all
required input blocks: `linked-thermal-gas-audit.md`.

## Remaining proof for an independently generated runtime trajectory

1. Produce the initial 9x72x5 temperatures, contact depth states, remaining
   thickness, timers, history coordinates, gas state and flags from TGM plus
   declared scenario, including contact creation/reuse. The current
   initializer establishes layout and selected constants, not this full
   evolving state (`docs/tyre/rf2_thermal_initialization_findings.md`).
2. At a same-call native step, retain sector phase and selected ten-cell lists,
   all 648 thermal states, gas Cp interpolation and factor, contact states,
   force/friction inputs and post-step outputs. The known sector schedule and
   unaffected-contact admission rule are in `runtime-thermal-replay-inputs.md`.
3. Replay successive steps without substituting captured intermediate
   temperatures, wear, contacts or pressure. Compare temperature layers,
   thickness, wear grip, gas state and forces/moments, across at least one
   positive abrasion case and changed pressure/temperature condition. One
   exact step cannot establish this feedback loop.
4. For real-tyre validity, compare against independent measured temperature,
   pressure, wear and force/moment series. The local inventory has only tTool
   observations, not an independent tyre-rig dataset
   (`r1-measurement-validation-inventory.md`).

For the immediate **matrix construction** question, these thermal/wear gaps
do not alter the 6x6 inversion or create a slip/wear axis. For the broader
**complete rFactor 2 tyre model** goal, they are essential because they
change runtime contact coefficients, pressure and later forces.
