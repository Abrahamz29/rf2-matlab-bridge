# Initial segment BVH construction

2026-11-29. Static analysis of the retained ModMode image
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`)
and an offline check of the existing bounded R1 full-tree capture. Addresses
are preferred VAs. No new native execution or independent tree regeneration
was performed.

## Source and data layout

`9ae430` calls `aabd70` after creating the initial 504 segment records. The
container has node pointer at +0, node capacity at +8, segment count at +0xc,
48-byte segment pointer at +0x10, and the two uint16 maps at +0x18 and +0x20.
The recursive builder is `aa78b0`; its leaf store at `aa7e30..aa7e49` writes
both inverse maps. After construction `aac200..aac258` copies the segments into
the generated order and `aac26d` updates the node AABBs.

`aabd70` first reserves 32 bytes per potential node (`aabda1..aabdd0`) and
48 bytes per input segment for temporary split records (`aabedc..aabef6`).
At `aac070..aac173`, each temporary record receives binary32 minimum and
maximum coordinates of its two binary64 endpoints, binary32 center
`(float32(min)+float32(max))*0.5` on each axis, and its original uint32 source
ordinal. The endpoint-to-float conversion happens before the center addition.
A pointer array over these records is passed to `aa78b0` at `aac1a8`.

## Recursive partition

`aa78b0` emits a leaf when its range has at most three records
(`aa78f4..aa78f8`, `aa7e11`). Leaf records occupy consecutive slots and
the two uint16 maps associate their source ordinals with those slots. Larger
ranges are sorted by center on each candidate axis. The three comparators
at `aa7f30`, `aa7f70`, and `aa7fb0` compare center Z/Y/X at temporary-record
offsets +0x28/+0x24/+0x20, respectively, using strict floating-point `<`.
The sort dispatcher is `aa7fd0`.

For a sorted candidate, `aa794e..aa7d45` computes AABB unions of the two
near-median groups using float32 MINSS/MAXSS, then computes for each group
the product of its three extents with float32 SUBSS/MULSS. The two products
are added with ADDSS. A candidate replaces the previous best only when its
score is **strictly less** (`COMISS` followed by `JAE` at `aa7b7b`,
`aa7cdb`, `aa7d41`). For odd counts, both neighboring median positions are
considered (`aa7b27..aa7b98`). The selected sort axis is restored if the
last inspected axis differs (`aa7d6b..aa7d7b`). It then emits the first
child, stores a signed byte offset to the second child in the 32-byte parent,
emits the second child, and writes the leaf count or start index
(`aa7d8e..aa7e1b`).

The existing native R1 tree in
`tyres/output/reconstruction/r1-native-full-bvh-20261129/full_tree_input.bin`
has 495 nodes: 247 internal nodes and 248 leaves. Of the leaves, 240 hold
two segments and eight hold three; the leaf counts sum to 504. The root's
second-child byte offset is 7936 (=248 nodes). Traversing the stored offsets
recovers 504 records. Odd-range splits in that tree choose both orientations:
for example, eight ranges of seven split 3+4 and four split 4+3. A fixed
floor/ceil rule would therefore change this observed topology. These counts
are a structural check, not proof of bitwise AABB or permutation parity.

## Remaining evidence for a TGM-only builder

The saved full-tree input is from a later live step, after `aab9d0` refreshed
its AABBs and `98f150` replaced all 504 segment endpoints. The saved `e00`
map is likewise a prepared output of initial construction. Replaying
`aabd70` against those later endpoints would not test the original build.
The next oracle must capture, in the **same TGM load invocation**, the 504
initial 48-byte segments and both maps before `aabd70`, then the generated
nodes/maps and reordered segments on return. The hook belongs at entry/return
of `aabd70`, not in an already running physics step. Require container count
504 and pointer identities. Read at most 24,192 segment bytes, 2,016 map
bytes, and a 40-byte container on entry. At return, bound the node count by
1,007 (a binary tree with at most 504 leaves) and read at most 32,224 node
bytes, 24,192 reordered-segment bytes, 2,016 map bytes and the same container.
These are maximum phase budgets of 26,248 and 58,472 bytes. Require one
matching call, same thread/container, exact EXE/TGM hashes, signatures at
hook sites, unchanged allocation identities, explicit successful return,
fresh output files, raw SHA-256, and detach on failure/timeout. Do not arm or
reload a TGM while a QSA automation run is active. Only after that oracle
exists can a builder be compared bytewise, including float32 rounding, sort
ties, median choice, node bounds and the two permutations.

