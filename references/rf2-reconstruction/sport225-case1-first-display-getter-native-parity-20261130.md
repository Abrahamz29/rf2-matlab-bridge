# Sport225 Case-1 first display: native getter and source parity (2026-11-30)

## Native observation

The corrected read-only recorder ran on a fresh virgin tTool process with the
exact one-point `sp1.tgm` and detached after the bounded Case-1 window. Raw
packets and manifest validate in
`tyres/output/reconstruction/sport225-case1-first-display-getter-20261130-run2`.
The native manifest SHA-256 is
`18377062342e0846ab9d61cfe3ca76b372e9180c3ebeabb0a912631670fdee80`;
`observation.json` is
`b9db48418fc18222046b7d32300ad59aecd0804552985a4d8348b82149d0cd87`.
The capture contains 20,000 Case-0 steps, Case-1 completed steps 999, 1000,
and 1001, six full state phase packets, and six force brackets. The two panel
getter calls occur at QSA counter 999, getter indices 42 and 43, on the same
thread. Each nests one `0xb7280` axisymmetric force assembly with
`refresh_rotations=0`, caller RVA `0x9a4522`, outside the integration call.

The first getter's force bracket (`force-003.bin`, SHA-256
`7e51ec54a83b9b56928e2d4b81d5e4a4ad6ccf4688daa9714a47ad78470b7b35`)
changes 294 selected force triples: 98 active-section rows and 196 adjacent
rows. The second (`force-004.bin`, SHA-256
`9e3024608df9ef896ca14f6b7f5f3366652c9e8b49b65734eb9314adfc18f894`)
changes the 196 adjacent rows; its active 98 rows remain bitwise unchanged.
The first bracket begins at the native step-1000 exit force state, the two
brackets join bitwise, and the second ends at the scheduled-entry force state.
No position, velocity, or other captured node-state field changes across that
exit-to-scheduled interval. The reported force error changes from
14.727075733681735 N to 14.714405615580906 N. This directly identifies the
two UI getter assembler calls as the force writer at this boundary.

## Independent source replay

Starting from the saved source checkpoint at completed step 1000, two
`assemble_axisymmetric(..., refresh_rotations=False)` calls at fixed state
reproduce the native before/after of **each** getter bitwise for all 294
selected force triples. The first call matches native getter 42 and the
second matches getter 43. The second call also matches all 11,956 native
scheduled force triples bitwise; the native scheduled error is exactly
14.714405615580906 N. This is a fixed-state replay, not an additional
integration step or modeled display expansion.

The direct validation gate is
`tyres/tools/compare_sport_case1_getter_brackets.py`. Its report at
`tyres/output/reconstruction/sport225-case1-getter-brackets-source-20261130.json`
(SHA-256 `ea870dbf0a8817a9ebba9e0123046645056287411ae8b9f541942dd533b2c7ef`)
passes all six links: native exit to first getter before, first after to
second before, second after to native scheduled, source entry to first before,
source call 1 to first after, and source call 2 to second after. Any failed
link raises `ValueError`. Source checkpoint manifest SHA-256 is
`e11bb99c39473d1359b6bf4a36a710e08931456fd9d10ca4c8e7babbd2c23421`.

The source solver script hash at checkpoint capture was
`24b87c9048972a43bee92a33a0aa5508f8e09f49443f82b4b69629831e237300`;
its current hash is
`0c5ba10cbff75cbc764cf603198855eaea11d19256d460bf864dd3bebc9a1b98`.
The intervening edit added explicit UI getter refresh handling after the
modeled display update; the source checkpoint and `_source_start` assembly
inputs remain unchanged. The comparator records both hashes and checks the
other checkpoint provenance fields before replay.

Reproduce the bracket comparison with:

```powershell
python -B tyres/tools/compare_sport_case1_getter_brackets.py tyres/output/reconstruction/sport225-case1-first-display-getter-20261130-run2 tyres/output/reconstruction/sport225-case1-source-boundary1000-20261130 --out tyres/output/reconstruction/sport225-case1-getter-brackets-source-20261130.json
```

These observations establish the two-call force rewrite for this Sport225
condition and first periodic display boundary. They do not by themselves
establish every later display boundary or other tyre/pressure conditions.
