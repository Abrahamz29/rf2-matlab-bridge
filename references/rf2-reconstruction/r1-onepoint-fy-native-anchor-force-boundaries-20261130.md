# R1 one-point Fy native anchor-force boundaries

Static inspection on 2026-11-30 used the retained unpacked ModMode PE
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
disassembled with the locally installed GNU Octave `objdump.exe`. This PE is
an analysis copy of the exact ModMode executable identified by SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The on-disk installed executable is packed, so its file offsets must not be
used as direct instruction offsets. Runtime hook addresses below are RVAs
relative to the loaded image base and require matching in-memory bytes.

`FUN_1400b82e0` finishes the preceding structural assembly at
`0x1400b8df6` (`jb 0x1400b8912`). The first instruction of the anchor setup
is `0x1400b8dfc` (`xorps xmm10,xmm10`); its first 14 bytes are
`450f57d2448bbe1c0100004533ed`. The anchor section loop starts at
`0x1400b8e30`. Its sine/cosine calls are `0x1400b8e55` and `0x1400b8e60`.
The profile stiffness at `+0xc8` (`pdVar16[0x19]`) gates the anchor path;
the force additions write the state vector at `+0`, `+8`, and `+0x10`
through `0x1400b8fbf`. Its last loop branch at `0x1400b900f` targets
`0x1400b8e30`; the fallthrough is `0x1400b9015`. The zero-section branch
from `0x1400b8e1d` also targets `0x1400b9015`. Its first 14 bytes are
`4d8bd54585ff0f8443010000498b`. The subsequent plane constraint
assembly starts after this boundary (`0x1400b9030`).

The offline-ready recorder `tyres/tools/capture_rf2_onepoint_anchor_force.py`
uses those two instruction boundaries to retain two whole native state vectors
in the **same first virgin Fy force call**. Its attach gates require the exact
source hash, the one-point R1 TGM SHA-256
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`,
matching 69×2×210 geometry, zero initial force/velocity/previous force,
first-case sequence, first Fy step, expected force return address, matching
thread, matching live instruction bytes, and unchanged state allocation. It
captures only when explicitly invoked. No live run was performed while adding
the recorder. The delta is a same-call anchor-stage force contribution, not
proof of convergence or a completed lookup matrix.
