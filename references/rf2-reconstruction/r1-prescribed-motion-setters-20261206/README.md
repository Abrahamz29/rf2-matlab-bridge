# R1 prescribed-hub sign and unit evidence

Retrieved 2026-12-06 from the local immutable ModMode analysis PE listed with its SHA-256 in `manifest.json`. The workspace retains the raw REA evidence and independent static disassembly of the setter and matrix paths.

- `0x1407e2ad0` writes the lateral input directly to body world velocity x; the established longitudinal setter stores forward travel as negative world z.
- `0x1407e1ab0` applies camber as Euler z rotation using `(degrees * pi) * (1/180)`, then restores the scalar wheel spin. The constants and their addresses are in the manifest.
- `0x140094760` makes zero-x/zero-y Euler input into `Rz(+gamma)`: the wheel x-axis becomes `(cos(gamma), sin(gamma), 0)`.
- `0x1407e27f0` negates the user angular-speed scalar and multiplies the current wheel first matrix column to set world angular velocity.
- Existing `tyres/output/reconstruction/modmode-runtime/0x1407dc350.c` routes `LongVel`, `LatVel`, `Camber` and percent `SlipRatio` INI controls to these setters. `0x1407e36e0.c` labels lateral speed in m/s, camber in degrees and slip ratio in percent.

Used to implement `runtime_r1_prescribed_motion.py`: fixed-height translation, `Rz(camber)*Rx(spin*t)`, nominal fractional slip `spin=-V*(1+slip)/radius`. This is a prescribed-hub source reconstruction. Native integrator trig rounding and native solver-output parity require separate tests; setter evidence alone establishes neither.

Existing lateral direction corroboration: `docs/tyre/rf2_r1_lateral_velocity_20261122.md` records positive native slip-angle for positive LatVel and opposing lateral force. Its load-controlled/free-rolling scene is different from the new fixed-height cases and is not a numerical parity reference.
