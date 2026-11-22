# Strict numerical source admission

`tyres.reconstruction.tgm_input.load_tgm(path)` returns a typed `TgmInput`.
Use `require_valid()` before passing its numeric fields into a solver.
CLI: `python -B -m tyres.reconstruction.tgm_input path/to/file.tgm`.
Invalid inputs produce structured line-specific issues and exit status 1.

The existing database parser supplies raw assignments and exact line numbers.
Its heuristic decimal-comma repair is deliberately ignored. Shared tuple-width
definitions are reused; the database browsing/parser behaviour is unchanged.

Sections preserve occurrence order, header line and raw lines, including
encoded sections. Nodes are identified by section occurrence, not optional
comment labels; duplicate labels cannot merge nodes. Geometry, BulkMaterial,
TreadMaterial, PlyMaterial, PlyParams, RingAndRim and InnerGeometryOverride
receive numeric tuple fields with source line provenance. Repeated material
temperature entries and ply entries retain their original order.

Admission requires exactly one QSA section, one positive integer NumNodes
matching observed Node sections, exactly one Geometry per node and finite,
dot-decimal numeric tokens with exact tuple arity. QSA pressure, temperature
and rotation-squared axes must be nonempty and strictly increasing. Missing
physical construction fields beyond this minimal contract are not invented.

GaugePressure is the declared pressure axis in Pa, CarcassTemperature in K,
RotationSquared the declared squared angular-speed axis. Geometry values are
stored in source order; no radial/lateral coordinate convention is assigned.
The parser does not infer units for unnamed material tuple components,
associate ply records into a fabricated constitutive law or validate physical
plausibility. It does not reconstruct arbitrary QSA/Realtime numeric keys yet.

Malformed decimal commas that change arity are rejected without repair.
If incorrect punctuation happens to produce the expected number of valid
numeric fields, syntax alone cannot detect the intended alternative values.
UTF-8 decoding is strict, preventing silently dropped source bytes.

Local checks: BFGoodrich R1 and Sport admitted; GY f668b0a5ab53 rejected with
75 malformed Geometry tuples (and additional malformed construction fields).
Admission is not solver validation. External references for field conventions
remain the project TGM source notes and local native-format evidence; the
numerical admission policy itself is an explicit implementation choice.
