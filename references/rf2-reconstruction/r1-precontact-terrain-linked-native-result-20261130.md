# R1 linked precontact and terrain step, 2026-11-30

One fresh tTool process (PID 4556) loaded stock `r1.tgm` (SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).
With Run Physics and automated tests off, the recorder was armed before one
`Run Single Timestep` click. The installed ModMode executable matched the
recorder's pinned SHA-256. Raw packets are retained under
`tyres/output/reconstruction/r1-precontact-terrain-linked-20261130-1932/`;
the result is
`tyres/output/reconstruction/r1-precontact-terrain-linked-comparison-20261130-1932.json`.

The single caller/thread/runtime chain contains `9ac770` entry, `98f150`
collision entry, `aac590` terrain input/output, post-height grid and final
completion. Two triangles were returned and consumed in order. The runtime's
triangle vector began as `(0,0)` and was allocated inside `aac590`; the
previous validator incorrectly required storage at entry. The schema now
accepts this observed lazy allocation while checking the returned pointer,
byte count, primitive and vertex provenance. The native recorder completed
its packets but stopped before writing its manifest on that validator error;
the same hash-checked packets were validated and the manifest finalized
offline after the narrow schema correction. No second native step was run.

The independent precontact replay is exact for all 52 runtime lookup floats,
mean temperature, three cached inertia components, ring mass, and six
force/torque reset fields. The combined comparator checks the actual combined
script and static signature set before adapting only the in-memory manifest
fields required by the existing standalone arithmetic comparator. The
`aac590` output remains a captured native oracle: no source-generated
triangle parity is claimed. This default flat terrain produced zero nonnull
height-grid slots, zero material heights and zero corrected Y slots, so the
live capture does not exercise the height helper. The 49 unchanged grid slots
passed the post-height arithmetic check vacuously.

This establishes one complete precontact/terrain call chain and the exact
rigid-state prefix. Remaining work is source replay of BVH/triangle selection,
a nonflat/material-height case, and the downstream contact/force trajectory.
