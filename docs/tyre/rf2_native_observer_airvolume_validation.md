# Captured-state observer and air-volume checks

The read-only `compare_native_qsa_observers.py` audit used the idle-verified
R1 snapshot under `tyres/output/reconstruction/r1-native-qsa-idleverified-20261122/`.
It verifies the TGM hash and parses stored reference values through the strict
source parser. The original snapshot is unchanged. The portable result is
`references/rf2-reconstruction/r1_native_observers_20261122.json`.

All 28,980 captured state positions and masses feed the reconstructed observers.
Total mass8.409968908207121kg and ring mass5.695399915182885kg match both native
cached fields and the TGM exactly. All six total/ring diagonal inertia values
also match the stored TGM doubles exactly. Maximum captured velocity is zero.
This validates these reductions on the captured initialization state; it does
not validate mass generation, force evolution or structural equilibrium.

`qsa_air_volume.py` translates1409a5b20: integrate oriented triangles across
inner-layer quads, close both beads to the axial points defined by source inner
profile endpoint x, multiply the single-sector sum by section count only in
axisymmetric mode, then divide by six and subtract explicit RimVolume.
It preserves the component addition order, including bead closure terms.
Two analytical tests verify a closed triangular prism, axisymmetric agreement,
outer-layer exclusion and rim-volume subtraction. No tetrahedral mesh model
is substituted for the native quad/bead topology.

The native-state geometry yields gas volume **0.023803545615392437m³** after
subtracting RimVolume0.01572m³. Stored gas state fields are absolute pressure
251325Pa, temperature298.15K, and amount0.9729460679000248mol. These three
fields do not agree with that geometric volume: applying the ideal-gas relation
at251325Pa gives2.413280735405485mol. At the separately captured atmospheric
pressure101325Pa, however, the same volume gives0.9729460678999731mol, differing
from stored amount by about5.17e-14mol. Stored amount implies101325.0000000054Pa.
This strongly suggests initialization gas amount predates the displayed pressure
setting; it is an inference, not a traced assignment history. Do not claim the
snapshot's three gas fields form a synchronized thermodynamic state.

Evidence: local retained ModMode1409a5b20.c,1409a56b0.c,1409a5380.c,
1409a5860.c,1409a5a20.c,1400b6840.c and assembly. Snapshot/executable/TGM
hashes are embedded in the comparison report; observer source hashes reside
in qsa_observers_sources.json. Native module scope remains a captured-state
volume integral, not a complete QSA solver.
