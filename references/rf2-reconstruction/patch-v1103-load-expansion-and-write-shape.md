# PatchV1 1.103: saved seven samples and current thirteen-sample working rows

Inspected 2026-11-29 against the retained ModMode image
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` (SHA256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
its decompilations `0x1409a6550.c` (SHA256
`6e27ddbf0fff4a94d4fe3efb54087492390ab8d8a2fbbc4cc35324c275f443a0`)
and `0x1409a97b0.c` (SHA256
`b5b935f9bc47f18dc8478908a61c606d2df359131f97e5cb498431d6a7132fba`),
plus the exact R1 TGM SHA256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
No live process was attached for this analysis.

## The direction of conversion

The R1 `[PatchV1]` version is 1.103. Each of its eleven `D` case payloads
has `69 × 12 × 7 = 5,796` float32 words. At `9a6550.c:1167–1269`, the
ModMode reader allocates `69 × 12 × 13 = 10,764` working float32 words per
case. If the decoded source has the seven-word shape, it walks the rows
backwards and expands each row of seven values `s0..s6` to thirteen:

```text
[2*s0-s1, 2*s0-s1, 2*s0-s1,
 s0, s1, s2, s3, s4, s5, s6,
 2*s6-s5, 2*s6-s5, 2*s6-s5]
```

The arithmetic and storage are float32. The reverse walk avoids overwriting
yet-unread seven-word rows. The reader then sets the vector end to the full
13-word shape. If input was already full-length, that expansion branch is
skipped. `tyres/reconstruction/patch_legacy_expand.py` reproduces the shape
and endpoint extrapolation for an offline source payload.

The ModMode writer at `9a97b0.c:380–395` emits `Version=1.103` and passes
the vector's **actual length** to `997ae0` for the `D` encoder. It does not
select seven interior values or compress thirteen back to seven. Thus a
ModMode-saved 1.103 file may contain 13 values per row, while the older R1
source contains 7. The version tag alone does not determine the `D` length.
The previously assumed 13→7 export mapping is not present in this writer.

## Origin of the thirteen-position test records

The current automated caller `99f260.c:633–1070` stores each completed patch
test in a 0xb8-byte record under QSA+0x3d8. The last hundred tests use ten
records per patch case. For every one of 69 profile nodes, it samples thirteen
adjacent circumferential sections (`section−6` through `section+6`) into
0x20-byte pairs. It reads current state coordinates at +0x30/+0x38/+0x40 and
node mass at +0x90, projects the coordinates against the test plane, and
later converts the mass channel to a contact-load density using local profile
area (`99f260.c:1069–1155`). Before D generation, the values at the node
record offsets +0 and +0x18 represent the interpolation coordinate and
processed load/depth channel, respectively. `99f260.c:1250–1517` consumes
the ten records to make the thirteen-position working `D` table.

Here thirteen is a **circumferential sample position**, not thirteen separate
TGM profile nodes or thirteen material types. The working layout per patch
case is `profile_node × depth(12) × section_sample(13)` float32 values. The
R1 stored legacy layout uses seven section samples per same node/depth pair.

The exact patch-table values from newly completed tests still need native
same-epoch record capture and comparison. The read expansion is statically
identified and analytically tested, but no new native 69×12×13 buffer was
captured for a bitwise check.
