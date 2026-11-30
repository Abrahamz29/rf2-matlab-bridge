# Sport225 Case 5: counter-127 native bracket and conditional source replay

Date: 2026-11-30. The fresh `+tTool +multiple +trace=2` invocation with PID
28844 loaded byte-identical `pTool/sp1.tgm` (TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`).
The read-only recorder was armed before `Run Automated`, and the automation
was stopped after the counter-128 scheduled packet. Its validated folder is
`tyres/output/reconstruction/sport225-case5-counter127-native-20261130`;
manifest SHA-256 is
`7fd90f4cecc54208a4a17f9c59d0d3ff9aed26fd20c816d0ad6528a26b4f6e0a`.
The ephemeral PID and addresses are not reusable.

The independent replay is
`tyres/output/reconstruction/sport225-case5-counter127-conditional-comparison-20261130.json`
(SHA-256
`0ef3665d68643f5834216cb6a18d9edf1b93606f39918a52c3e96e820535747a`).
It resumes the existing hash-bound TGM-built source checkpoint at step 32,
requires the step-97 numeric anchor, then checks exit and scheduled packets at
steps 97, 112, 127 and 128. The source-start control and this fresh native
invocation differ in plane offset by `-4.908320438978819e-8 m` and in
absolute global scheduler counter by `-1000`. Those differences are retained
in every comparison row. The counter difference is a multiple of four, so the
adaptive sampling phase and relative counter increments match. Numeric parity
below is conditional on these cross-run control variances; it is not a claim
that the complete QSA controls match bitwise.

At **step 97 exit and scheduled**, position, velocity, current force and
previous force each match **35,868/35,868 binary64 components**, and persisted
cell rotations match **527,040/527,040**. Ramp, damping, all checked adaptive
mean/history values and the relative global counter also match. Independent
native-to-native comparison of this run with the earlier PID-61028 run found
the same complete vector and rotation agreement at steps 97 **and 128**;
their absolute offset and global-counter epoch still differ.

At **step 112 exit**, all four node-vector fields differ in every component;
the largest absolute differences are `2.802779675015188e-9 m` position,
`0.00016219058781574702 m/s` velocity, `0.00550010715575322 N` current
force and `0.0028583832862167924 N` previous force. The prior-force field
means divergence is already present before the step-112 integration; the
first divergent integration is bounded to **steps 98–111**, conditional on
the cross-run controls. All **527,040/527,040** persisted rotation words
remain exact at step 112 and step 127, both exit and scheduled. Step 128 has
only **14/527,040** exact rotation words, so its rotation difference occurs
after the node-state divergence. The first observation of a position mismatch
does not establish the causing operation.

This is a software-parity diagnostic, not a physical tyre accuracy test. The
position gap is nanometres and the force gap is millinewtons, yet exact binary
replay needs the first differing operation identified before its effect
propagates through damping and the adaptive scheduler. The next native oracle
should bracket steps 97–112 more tightly, then capture force/bulk inputs and
outputs at the first differing step. It should also capture a same-invocation
source seed or explicitly test the small plane-offset variance. No cause is
inferred from the endpoint alone.
