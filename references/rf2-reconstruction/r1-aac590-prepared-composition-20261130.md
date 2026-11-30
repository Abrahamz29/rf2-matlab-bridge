# R1 prepared terrain composition (2026-11-30)

Local source evidence: `tyres/reconstruction/runtime_terrain_bvh.py` and
`runtime_terrain_grid_replay.py`, each based on the retained local ModMode
`aac590-objdump.txt`. The new `runtime_terrain_prepared.py` passes the ordered
special-grid primitive visits from the BVH traversal directly to the 7×7
height replay, while retaining the regular-triangle output. One synthetic
mixed-primitive leaf verifies visit and output order.

The retained `r1-native-full-bvh-20261129` fixture has a different BVH and
prepared segment pool, not the terrain-owner primitive and 49-grid arrays
needed by `aac590`. A search of retained reconstruction packets found no
same-call `terrain_input.bin` or `terrain_grid_output.bin`. Therefore this
composition has **no native parity claim**. The prepared combined R1 recorder
in `r1-precontact-terrain-combined-recorder-20261130.md` is the next oracle.
The source still needs the BVH arrays, pre-call positions, query, material
heights and machine `rcpss` callback from a single owner call.
