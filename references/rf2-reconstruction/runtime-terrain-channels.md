# Integer terrain-channel interpolation and capture bounds

Source: ModMode `989870` C/ASM and `991300`, inspected 2026-11-22.
Existing local exports under `tyres/output/reconstruction/modmode-runtime`.

Runtime dd0 is uint16 cache capacity, dd2 uint16 active count. Allocation is
capacity*0x62 bytes: dd8 points to a uint16 permutation of capacity entries;
de0 equals dd8+2*capacity and points to capacity records of stride0x60.
For bounded capture, validate count<=capacity, an explicit capacity ceiling,
permutation bounds/uniqueness, and contact uint16+62 membership in the active
prefix. Cache+0 must match contact+e8's terrain primitive pointer.
Native989870 explicitly handles a stale contact cache index: when the primitive
does not match, it searches the bounded active permutation for contact+e8,
retargets contact+62 if found, or initializes a new cache record otherwise.
The preceding collision refresh98f150 can update contact+e8 first. A read-only
snapshot may therefore reject a legitimate stale index. A bounded search for
a unique matching active record is permitted by this proven data relationship;
retain stored and resolved indices separately. If no match exists, reject use
of the old record rather than dropping the primitive-equality gate.
Contact+62 is a **cache index**, correcting earlier capture labels that called
it surface_index. The actual surface index is terrain descriptor signed int32
at +58. Its admitted range is 0..6: runtime9a0..a40 contains seven triplets
(21 doubles), and a48 begins an unrelated parameter. The cache allocator grows
capacity by four; a capture ceiling such as512 is an offline guard, not a
claimed native maximum.

Named cache fields: +8 terrain-descriptor pointer; +18/+20/+28 pointers to
three four-byte vertex channel records; +30/+38 double origin X/Z;
+40/+48/+50/+58 four double barycentric coefficients. Terrain descriptor
is stride0xf0; relevant float32 fields are 10,14,18,1c,20,28 and signed-int58.
Read only those named fields, not whole unrelated allocations.

Use geometry center sample2. The native point X/Z grouping is
`(Qcomponent+ringCenterComponent)+normalComponent*depth2`; ASM98ab25/53/5f/6f
overrides the decompiler's different association. Subtract cache origin to
obtain dx,dz. Set

```
u1 = clamp(dz*cache58 + dx*cache50, 0, 16843009)
u2 = clamp(dz*cache48 + dx*cache40, 0, 16843009)
w1 = CVTSD2SI(u1)
w2 = CVTSD2SI(u2)
w0 = uint32(16843009-w1-w2)
channel[k] = double(uint32(vertex1[k]*w1 + vertex0[k]*w0
                          + vertex2[k]*w2))*2.3283064370807974e-10
```

CVTSD2SI uses current MXCSR rounding. The two weights are clamped separately;
there is no sum clamp. Products and additions are 32-bit operations, then
zero-extended for conversion to double (ASM98acdc..acf5). Vertex bytes may
alias the native default global when the primitive lacks its channel flag.

The runtime degradation table at b68 comprises32 doubles ending c60; the next
independent table starts c68. The initializer copies four blocks of eight.
Runtime contact friction requires adjacent entries, so capture32 values and
validate the current contactf0 interpolation domain rather than reading beyond.
