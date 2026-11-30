# R1 post-`aac590` grid-height correction: source boundary and capture gate

Date: 2026-11-30. Evidence is the retained local
`tyres/output/reconstruction/modmode-runtime/0x14098f150.asm` and `.c`
for ModMode PE SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
This audit did not attach to a process or request new disassembly.

## Source-established outer loop

`1409906b8` calls `aac590`. The following loop at `1409906f0..140990763`
visits exactly 49 slots. Its pointer array begins at frame `rbp+0xf0` and
advances 8 bytes per slot. Its XYZ array begins at `rbp+0x410`; `rsi` points
at the Y coordinate (`rbp+0x418`) and advances 24 bytes per slot. A null
pointer leaves all three coordinates unchanged. For a nonnull pointer:

1. Read unsigned material ID from pointer byte `+0x13`. Load the global table
   base from `[0x141da12c8]` and select a 240-byte record by ID. This is a
   **different table** from the terrain `+0xb0` float material-height array
   already captured for `aac590`.
2. Load binary64 spatial frequency `f` from record `+0x40`; load binary32
   amplitude `a` from record `+0x38`. The first `14008f5b0` call receives
   `XMM1=f*x`, `XMM2=f*z` at `99071f`. The second receives
   `XMM1=(f*pi)*x`, `XMM2=(f*pi)*z` at `990737`, where the `pi` constant is
   loaded from `0x14100b148` at `9906d8` (the decompiler renders it as
   3.141592653589793). The native multiply order is `f*pi`, then multiply
   separately by x and z.
3. Let `n1` and `n2` be the **low binary32 lanes of the two returned XMM0
   registers**. At `99073c..990745`, compute `t = round32(n2 * k)`, then
   `t = round32(t + n1)`, then `t = round32(t * a)`. Constant `k` comes from
   binary32 at `0x14100a4b0` (decompiler: approximately 0.31830987).
   `99074c..990754` converts `t` exactly to binary64 and adds it to the
   original binary64 Y, storing the result in the same slot. X/Z and pointer
   are not changed by this loop.

The `14008f5b0` implementation is absent from the retained function files.
The assembly also does not assign XMM0 immediately before the first call;
the decompiler's first argument is a stale-looking `dVar32`. Therefore the
helper's actual input contract and its returned low-lane semantics cannot be
settled from this caller alone. Substituting a generic noise function or
assuming XMM0 is ignored would be an unverified model. The global table
values and exact constant bits are not included in current terrain packets.
This is a bounded outer-loop translation, **not native parity**.

## Smallest same-call evidence gate

The prepared `capture_r1_precontact_terrain` observation now includes the
first two packets below with the same runtime, thread, `rbp` frame,
terrain-owner, caller and code-signature guards. The remaining fields are
still a future same-call measurement:

- At `base+0x9906bd`, the recorder already retains 49 pointers and 49 XYZ
  slots directly after `aac590` in `terrain_grid_output` (1,568 bytes).
- At `base+0x990765`, the recorder reads those same two stack arrays again as
  `terrain_grid_corrected` (another 1,568 bytes). This gate is after the
  loop and before segment-BVH update. Its validator asserts identical pointer
  and X/Z bits, finite heights and unchanged Y for every null pointer.
- Read global pointer `[base+0x1da12c8]` and only the `+0x38` four-byte and
  `+0x40` eight-byte fields of records indexed by the 49 nonnull pointer
  IDs. Require every pointer to resolve to a captured terrain primitive
  allocation before dereferencing `+0x13`; otherwise reject the selected
  call. Capture the exact 8-byte `pi` and 4-byte `k` constants. At most 49
  unique record pairs are needed (588 bytes plus IDs and metadata).
- To check the outer arithmetic independently of the helper, retain the
  XMM0 low 32 bits at `base+0x990724` and `base+0x99073c`, in slot order.
  To recover the helper itself, also retain XMM0/XMM1/XMM2 at each callsite
  (`base+0x99071f` and `base+0x990737`), then obtain its body from an
  authorized local analysis. Validate exactly 0 or 2 helper calls per slot
  according to its pointer gate.

Compare the post packet's 49 Y values bitwise against the rounded outer
arithmetic using recorded helper returns. Then replace those returns with a
translated `14008f5b0` and repeat. At least one selected call needs a
nonnull grid pointer and a nonzero amplitude; an all-null or zero-amplitude
case checks only the bypass. No native corrected-grid packet has yet been
acquired. The prepared pair can measure the height change, but source parity
for that change additionally requires the helper returns and material
constants listed above.

Once this boundary matches, pass the 49 post-correction XYZ values to
`tyres/reconstruction/runtime_grid_row_broadphase.py`. Keep this boundary
separate from final contact or force parity: row queries, candidate order,
persistent contact state and force update remain additional stages.
