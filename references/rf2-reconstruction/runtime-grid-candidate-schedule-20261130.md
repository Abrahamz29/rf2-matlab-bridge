# Runtime height-grid candidate order

Source audit, 2026-11-30. Read-only source is the retained local
`tyres/output/reconstruction/modmode-runtime/0x14098f150.c`, especially
the first collision branch at lines 605–811, associated with the installed
ModMode PE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
No new native process, binary analysis or external source was used.

`tyres/reconstruction/runtime_grid_candidate_schedule.py` now connects the
existing six `aaac90` row-query buckets with all 36 prepared 7×7 grid
cells. For each row, it visits columns 0–5. An empty column bucket skips the
cell. Otherwise the equality of the northeast and southwest surface
pointers selects the diagonal; the two triangles are visited in source order,
and each triangle visits its bucket's segment indices in returned order. The
native `e08` inverse mapping converts each segment ID to its contact-pool ID.
The function emits *attempts*, not admitted contact events. It rejects a
bucket ID that was not in that row's broadphase return.

Synthetic source-order tests cover both diagonals, empty cells, row/column/
triangle/segment nesting, inverse mapping and malformed inputs. Run
`python -B -m unittest tyres.reconstruction.test_runtime_grid_candidate_schedule -v`.
These tests establish the loop schedule, not native parity of a force-bearing
call. No retained package contains the post-height grid, updated segment
tree and `e08` map, six ordered row results and final contact pool *from the
same invocation*. The produced attempts can feed the already translated
single-triangle geometry only after that linked input gate is met. The
remaining same-call requirements are in
`r1-contact-composition-provenance-gate-20261130.md`.
