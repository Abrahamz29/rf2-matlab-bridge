# tTool realtime target load and free rolling

Static investigation 2026-12-06; no process attachment, UI or native test run. The verified retained ModMode analysis PE and generated disassembly hashes are recorded in `manifest.json`. Retained decompilation is under `tyres/output/reconstruction/modmode-runtime/`.

## Actual realtime step order

`1407dc350.c` lines 418–489 and `controller_tail.asm` establish the following after `1409ac770` returns for a tyre timestep. Let C be the tTool controller, H=C+0xa0 the hub body, R=C+0x1f8 the tyre runtime, and dt=1/sample_rate.

When C+0x15ca (R+0x13d2, rigid-ring dynamics) is nonzero:

1. Copy the post-coupling **hub** force H+0x10..0x20 to C+0x1648..0x1658, and hub torque H+0x128..0x138 to C+0x1660..0x1670. These are the output diagnostics and controller reactions; raw road-contact force is a different quantity.
2. Clear all hub force and torque accumulators to positive zero.
3. If FreeRolling at C+0x9a is nonzero, read wheel axis `(ax,ay,az)` from the first orientation column C+0x130,+0x148,+0x160. Compute `q=(ay*Ty+ax*Tx)+az*Tz` in precisely this order, then add `(ax*q,ay*q,az*q)` to the cleared torque components. See `7dd07b..7dd0f0`.
4. If GoalLoad at C+0x60 is **strictly positive**, set hub Fy to `(measured_hub_Fy-goal)+0`. See `7dd0f8..7dd11c`. Nonpositive target leaves vertical applied force zero. There is no proportional/integral coefficient, height clamp or speed reset in this block.
5. After ring position-delta diagnostics, call hub `140ab3d40(H,dt)` at `7dd20c`, clear all hub force/torque accumulators again, then call `140ab3790(H,dt)` at `7dd239`.

`ab3d40` kicks velocity by `(dt*inverseMass)*force`, kicks angular momentum by `dt*torque`, and updates angular velocity. `ab3790` performs the already reconstructed higher-order orientation integration, periodic repair and position drift with the updated velocity. With upward-positive native y, force below target accelerates the hub downward. Free rolling integrates axle torque; it does not force nominal slip to zero. Disabling either control does not cancel an already accumulated hub velocity or spin.

When rigid-ring dynamics is disabled, the other branch copies ring-body diagnostics and advances that body; the goal/free-rolling projection block is bypassed. The new helper rejects this unsupported combination.

Result getter proof is also retained in `result_getters.asm` and UI registrations in `1407e36e0.c`: Vertical Force is +C1650 (hub Fy), Long Force is -C1658 (hub Fz), Lat Force is +C1648 (hub Fx), Aligning Torque is +C1668 (hub Ty), Overturning Torque is -C1670 (hub Tz), and Roll Resist Torque is +C1660 (hub Tx). Thus a native CSV comparison with rigid ring enabled must compare post-coupling hub reactions in these signs, not the current source contact-resultant output.

## Constructor and setters are separate

`1407e6fd0.c` and `hub_constructor.asm` set hub mass 11.5 kg, stored inverse mass 0.08695652173913043, and principal inertias `(0.45,0.35,0.35)` through `ab4180`. These are tTool hub constants, not tyre ring mass/inertias. Hub repair counter H+0xd8 receives the return from `14054ce08` inside `ab4260` (`ab42a6..ab42cc`); its exact initial phase is not a TGM-derived constant. Source initialization must explicitly choose a phase, and native bitwise comparison must match the captured phase.

Goal UI callback `7e9350` routes to `7e2050`; getter `7e9370` reads C+0x60. The setter first stores the target, then follows either a fast pressure-related refresh or full tyre initialization path depending on the existing reinitialize/temperature/pressure state. It is not the per-timestep control law. Full UI setter equivalence is not part of the new helper.

FreeRolling callback `7e8d60` stores C+0x9a. Turning it off reapplies the current axle-projected angular speed through `7e27f0`; enabling it only sets the flag. Thus dynamic mode changes also have setter-specific behavior beyond the timestep selection rule.

QSA is distinct: `patch-solver-static-control-flow-20261130.md` documents QSA+0x90 target and QSA+0x88 plane adjustments using factors 3e-09/3e-07. None of those gains or plane shifts occur in this realtime hub block.

## New helper and verification scope

`tyres/reconstruction/runtime_ttool_hub_controller.py` admits the rigid-ring-enabled 2400 Hz path, native hub constants and finite goal -1..20000 N. The goal range is a source-helper admission bound, not an observed native cap. Its initialization requires explicit `rotation_counter`.

The experimental MATLAB mode follows this order. It initializes `hub_state`,
passes `coupled_hub_input(hub_state)` to the current tyre step and carries the
state returned by `advance_hub_controller` into the next step. That update
receives the actual `coupled.body.force/torque`. The output exposes the hub
reactions separately from the contact resultant.

`test_ttool_hub_controller.py` passes five tests covering positive/negative force error, kick-before-drift, nonpositive target activation, retained velocity, axle torque projection and arithmetic order, independent spin versus zero-slip constraint, finite inputs and domain rejection.

`verify_ttool_hub_controller.py` optionally reads the existing cold16 fixture. It reconstructs the hub mass/inertia from source constants and initial pose/repair phase from the first captured hub, then carries all hub fields through 15 transitions. All fields are bitwise equal at each following coupling entry. Captured hub mass is 11.5; initial repair phase is 25252. The recorder includes only 0x150 hub bytes, so the final principal inertia is explicitly source-supplied as 0.35. Report: `tyres/output/reconstruction/ttool-hub-controller-native-drift-20261206.json`.

That fixture has target/free controls disabled. Three active cases with a
2,000 N target and/or free rolling were compared to native CSV means. The
largest mean normal-force difference is 0.000142 N using physical steps
2–481. The CSV has no internal trajectory data. Controller/UI mode switching,
other timesteps and rigid-ring-disabled control have no validation here.
[Active controls comparison](../r1-hub-controls-aligned-20261206.json)

## CustomRealtime sampling indices and mean denominator

Additional static check 2026-12-06: the counter is zero-based but its value is checked **after** the physical step. Retained `1407dc350.c` lines 489–544, 744–754 and 832–843, plus `0x1407dc350.asm`, show:

1. Selecting a custom case stores the 64-bit value 15000 at C+0x1c (`7ddbd2`). Its low dword initializes LastStep=15000 and its high dword resets current step C+0x20=0. INI FirstStep/LastStep later overwrite only their individual dwords (`7ddf41`, `7ddf71`). The per-field sum is cleared at `7ddc0c`.
2. The loop performs `9ac770`, diagnostic extraction and hub kick/drift before comparing current step to FirstStep. At `7dd248..7dd24e`, it samples if current >= FirstStep.
3. Each selected UI getter is requested as text, parsed by `546550`, and added to that field's running sum (`7dd2e3..7dd322`). It does not average a separate continuous force buffer. Any text formatting effects are separate from index alignment.
4. Only after accumulation, current is compared with LastStep (`7dd38e..7dd394`). If current < LastStep it increments current at `7de85d..7de85f`. Otherwise it writes the result, so LastStep is included.
5. The denominator is exactly `LastStep - FirstStep + 1`, computed as an integer, converted to double by `CVTSI2SD`, then reciprocated at `7dd8f8..7dd920`. Output is `sum * reciprocal` at `7dd935..7dd955`, formatted `%.10f`.

Consequently FirstStep=1, LastStep=480 selects physical solver steps **2 through 481**, exactly 480 samples. A source comparison must run 481 solves and take zero-based slice `[1:481]`. The mathematical difference from mean(solves 1..480) is `(value_481-value_1)/480`, before textual getter rounding. This is derived from the native counter/control flow, not an empirical force normalization. FirstStep=0 would include physical solve 1. No additional division by 479 or 481 is justified for the 1..480 case.
