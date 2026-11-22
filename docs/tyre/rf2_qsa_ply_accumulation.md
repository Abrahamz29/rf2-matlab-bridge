# Native ply accumulation

`tyres/reconstruction/qsa_ply.py` translates ModMode140997350 and the return
value of1409976f0, recovered from its assembly. It prepares eight mutable
LinkSlots per profile with explicitly supplied positive rest lengths. Slot
fields map to base+direction*0x38: rest0xf8, tension0x100, compression0x108,
transition flag0x110, reference volume sum0x120, current volume sum0x128.
Profile mass and reference volume correspond to0x2b8/0x2c0.

For thickness t, geometric weight g and rest length L, native order is
`volume=t*0.5*g*L`, `mass=volume*reference_density`,
`tension=(current_E*0.5*t*g)/L`,
`current_volume=mass/current_density`,
`compression=tension*current_material[3]`.
The two slot volume sums update before testing whether a profile neighbor
exists. Invalid end directions consequently retain volume increments while
skipping stiffness and mass updates. Directions0/4 assign whole mass/volume
to this profile;1/2/3 split equally with the next profile;5/6/7 split equally
with the previous profile. Each accepted update recomputes the native
near-equal-stiffness transition flag.

Geometric weight1409976f0 normalizes its first vector p2. Project p2-p3,
p2-p4, p5 and p6 perpendicular to that direction; sum their lengths in order
and multiply by0.25. A zero first vector returns zero. Assembly confirms the
return calculation missing from the decompiler's void pseudocode and constant
0x14100ad10=0.25.

Four targeted tests verify all six invalid end directions, all eight mass
split cases, analytic geometry projections and a multiplication-order case
where reassociation would overflow. Run
`python -B -m unittest discover -s tyres/tools -p test_qsa_ply.py`.

The initializer9917e0's angle/flags scheduling is not yet implemented. It
computes eight geometric weights and four angle boundaries, then chooses
two neighboring directions per enabled hemisphere bit. Its inlined versions
of the accumulator reorder some multiplications and use reciprocal density
in some branches. Calling997350 uniformly would reproduce the formula but
does not establish native last-bit equality for those branches. Angle boundary
atan2 ABI and the complete branch schedule must be recovered before integration
as a complete ply initializer. Source material samples and call order remain
explicit caller responsibilities; this is not a full mass/stiffness generator.

Sources: retained `tyres/output/reconstruction/modmode-runtime/0x140997350.c`,
`0x1409976f0.c`, `0x1409976f0.asm`, and `0x1409917e0.c`; SHA256 manifest is
`references/rf2-reconstruction/qsa_ply_sources.json`.
