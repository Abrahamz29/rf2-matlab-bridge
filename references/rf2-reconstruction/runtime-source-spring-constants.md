# Source spring constants

Local evidence inspected 2026-11-22: `tyres/output/reconstruction/modmode-runtime/0x1409a6550.c` (source reader), `0x1409ae430.c` (initialization); assembly grouping supplied by binary research for 9b2db5..9b2de3 and 9b0c9c..9b0cb0.

`tyres/reconstruction/runtime_source_constants.py` converts resolved source fields into the existing `prepare_spring_damping` inputs. Runtime f90/fb0/fe0/1000 correspond to BeltSpringX/BeltSpringZ/TreadSpringXPerUnitArea/TreadSpringZPerUnitArea. Each intercept subtracts `((Tref*slopeT + Pref*slopeP) + Rref*slopeR)` using SpringConditions. fd0/fd8 are reciprocals of TemporaryBeltDamper components. Material 1d8 is 2 divided by area when reader flag100 is set, otherwise 2. Material 1e0/1e8 are 2 divided by the first/third source damper value and optionally area (flag101).

Legacy TemporaryBristleSpring aliases the first and third tread-spring intercepts; TemporaryBristleDamper aliases the three source damper values. These legacy names do not set the area flags. BaseSpringPerUnitArea or either TreadSpring*PerUnitArea sets flag100; BaseDamperPerUnitArea sets flag101.

The numerical stage requires explicit resolved source tuples and flags. `resolve_source_constants` applies verified constructor 1400b2580 defaults (see `runtime-source-defaults.json`) and source assignments in order, preserving alias overwrites and sticky flags. It records source hash and exact assignment lines. The descriptor area helper exposes all intermediate radii/arcs/width; its lerp operation order is confirmed at 9b0b88..9b0bcf. No whole-runtime parity is claimed.

Adhesion rates use the **first** StaticDiffusiveAdhesion/SlidingDiffusiveAdhesion entry: `ln(2)/max(1e-9, first)`, producing runtime748/750. The third value is not the time parameter in this instruction sequence. Native constant bits are `3fe62e42fefa39ef` and `3e112e0be826d695`, respectively (14100aec0 and 14100a3a8).

When both area flags are false, `material_area=None` explicitly represents the unused area. Either enabled flag requires a finite area.

Verification: `python -m unittest tyres.tools.test_runtime_source_constants` (seven tests: reference-condition reconstruction, downstream spring evaluation, area flags, rate floor/first-entry selection, admission checks, descriptor trace, constructor defaults and alias ordering, absent unused area).
