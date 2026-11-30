# R1 runtime terrain grid selector (2026-11-30)

Source: retained local rFactor 2 ModMode disassembly, `tyres/output/reconstruction/modmode-runtime/0x14098f150.asm`, and `aac590-objdump.txt`. No new binary extraction or network source was used. This note supports `tyres/reconstruction/runtime_terrain_grid_selector.py`.

The caller passes 49 XYZ vertices and 49 opaque surface pointers to `0x140aac590` at `0x14099068e..0x1409906b8`; that producer's surface lookup and vertex preparation are **outside** this selector. The caller processes six rows (`0x1409907c0`, `0x1409910dc..0x140991100`) and six columns per row (`0x140990a66..0x140990a7c`, `0x1409910b5..0x1409910d3`) in a row-major 7×7 array. For cell origin `j = 7*row + column`, `R14D=j`, `EBX=j+1`, `EDX=j+7`, and `R8D=j+8` at `0x140990ab3..0x140990aac`.

At `0x140990ab6..0x140990aca`, the pointer at `j+1` is compared directly with that at `j+7`. Equality (including two null pointers) selects the sum diagonal. Its threshold is `X[j+1]+Z[j+1]` (`0x140990ad6..0x140990b01`), with triangle index 0 `(j+1,j,j+7)` and index 1 `(j+1,j+7,j+8)`. Inequality selects the difference diagonal. Its threshold is `X[j]-Z[j]` (`0x140990b03..0x140990b27`), with triangle index 0 `(j,j+7,j+8)` and index 1 `(j,j+8,j+1)`. These triplets follow the base and other-vertex registers at `0x140990b31..0x140990bb2`.

After the rectangle check, `0x140990d82..0x140990dc4` applies inclusive half-cell gates. On the sum diagonal, triangle 0 accepts `x+z <= threshold` and triangle 1 accepts `x+z >= threshold`. On the difference diagonal, triangle 0 accepts `x-z >= threshold` and triangle 1 accepts `x-z <= threshold`. The shared diagonal belongs to both triangles. The native comparisons use `COMISD`; the Python helper intentionally accepts finite coordinates only, so unordered NaN behavior is outside its contract.

The pointer values themselves, the deformation of the vertices, and the semantics of the selected terrain primitive still depend on `0x140aac590` and later calls. This helper only reproduces the selection from already prepared arrays and coordinates; it is not an end-to-end terrain collision reconstruction.
