# R1 linked motion: source sector prephase

Checked 2026-12-05 against the retained same-process R1 capture
`tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1` (target TGM
SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).
No new native process was started. The implementation is
`tyres/tools/replay_r1_linked_motion_sector.py`; final isolated reports are
`tyres/output/reconstruction/r1-linked-motion-sector2-source-complete-20261205.json`
and `r1-linked-motion-sector4-source-complete-20261205.json` in that directory.

The runtime fixed-point phase advances 40960 per step at 1/2400 s. The
observed phases are 0, 40960, 81920, 122880 and 163840, selecting sectors
1 and 2 at steps 2 and 4. Source TGM preparation now supplies all 225
thermal and removed-mass material fields, including `0x98` weights and
`0x68/a0/a8/b0` thickness/mass/position constants, plus the temperature
normalizer, Cv axis/value samples and gas factor. The runtime packet
supplies the Cp boundary policy, old angular velocity, sector cells, heat,
mass, radiation and history controls. Native collision steps 1–4 do not
change the pool's first twelve doubles or `f0` history in any of 504 cells.

Before thermal update, `runtime_sector_mass.sector_removed_mass` uses the
carried 72×7 remaining-thickness grid, source-checked original thickness,
TGM-derived material mass/position constants and CRT angle pairs reconstructed
from pinned ModMode PE constants. It fills seven removed-mass/moment doubles
in the selected runtime sector header.

At each selected step, starting with the preceding native gas-leave thermal
regions, source `update_sector_thermal` reproduces all 6552 pool thermal and
history fields, all 864 left and 864 right thermal fields, the complete
ForceEntry pool and 5128-byte runtime header, fixed-point phase and pre-force
gas temperature bitwise.
The API also accepts caller-supplied pool/left/right, gas temperature,
complete collision pool, runtime-entry header and collision-leave header.
An injected source temperature change propagates to the output and causes
the expected native mismatch. An injected sector-heat value in the caller's
collision header also changes the output pool and header. Thus the API uses
the supplied source carry rather than silently reloading native state.

The isolated comparisons are native-seeded. The single-loop composer now
passes its generated contact pool, sides, gas and runtime/collision headers
directly through both sector calls, with generated force/gas/ring updates
between them; see `r1-linked-four-step-contact-thermal-gas-source-20261205.md`.
An omitted source argument still selects a native input explicitly, for
isolated phase comparison. Cp extrapolation controls and omitted runtime
controls retain their stated setup provenance.
