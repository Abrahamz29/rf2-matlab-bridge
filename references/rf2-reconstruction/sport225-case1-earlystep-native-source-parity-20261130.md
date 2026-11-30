# Sport225 Case-1 early native/source state comparison (2026-11-30)

## Bound inputs

The fresh, idle native tTool PID 50872 loaded `pTool/sp1.tgm` with SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
Its 49-node, 122-section QSA had step `0xffffffff`, zero scheduler history,
and inactive physics/automatic flags before the recorder was armed. The
same-invocation bounded capture is
`tyres/output/reconstruction/sport225-case1-earlysteps-20261130-2308/`;
its ten raw packets each contain 2,104,976 bytes and pass the recorder's
identity, SHA-256, range and phase checks. `completion.json` confirms 100
Case-1 integrations and recorder detach. The UI automatic run was then stopped.
The native manifest SHA-256 is
`f04d688d75e8bb23eb836df0f5c229134f835ffa55ff9160d299140ea973a333`.

The independent source run is
`tyres/output/reconstruction/sport225-case1-source-earlysteps-20261130/`,
manifest SHA-256
`aa7a8de79e8a07be23c8b9f73b30b8660d6cec96bf1c2df5fa20d52e873965cd`.
It starts from the independently solved source Case 0 and the observed
zero-recompute Case-1 entry, and stops after 100 local integrations. Its eight
full-state checkpoints and accompanying vectors pass their manifest and
checkpoint-roundtrip validation. The two captures use the same installed
ModMode executable hash `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
See the separate native and source notes for their phase definitions and
limitations.

`tyres/tools/compare_sport_case1_earlysteps.py` validates both manifests and
compares each native `exit`/`scheduled` packet with the corresponding source
`exit`/`scheduled_model` checkpoint. It packs every source float64 triple as
little-endian bytes and compares all 11,956 stored-force, velocity and position
triples; it separately compares all 98 active previous-force triples. The
ignored report is
`tyres/output/reconstruction/sport225-case1-earlystep-comparison-20261130.json`.

## Measured result

| Completed Case-1 steps | Stored force triples | Velocity triples | Position triples | Active previous-force triples | Force error and damping |
| ---: | --- | --- | --- | --- | --- |
| 1 | 11,956/11,956 bitwise | 11,956/11,956 bitwise | 11,956/11,956 bitwise | 98/98 bitwise | exact |
| 2 | 11,956/11,956 bitwise | 11,956/11,956 bitwise | 11,956/11,956 bitwise | 98/98 bitwise | exact |
| 8 | 11,956/11,956 bitwise | 11,956/11,956 bitwise | 11,956/11,956 bitwise | 98/98 bitwise | exact |
| 100 | 11,954/11,956 bitwise | 11,953/11,956 bitwise | 11,956/11,956 bitwise | 98/98 bitwise | exact |

Both phase rows at each point have the same vector comparison result. All
early native exit-to-next-entry pairs have zero state-record changes and no
UI-getter calls; both native and modeled scheduler counters advance by one.
The force-error values at steps 1, 2, 8 and 100 are respectively
`182.0808957551621`, `151.6730003973403`, `132.7797199272031` and
`80.99231615501668 N` in both runs. Ramp and damping are also exactly equal
at all four points and both phases.

At step 100 the two differing stored-force triples are active nodes and differ
by at most `1.7763568394002505e-15 N` in one component. One active and two
inactive velocity triples differ by at most
`5.551115123125783e-17 m/s`; all positions remain bitwise equal. The first
changed force and velocity row is index 63. These tiny floating-point
differences are real bit differences, not a trajectory-level discrepancy.

The previously captured native Case-1 entry in the step-5,000 run and this
run have bit-identical numeric force, velocity, position and previous-force
triples in all 11,956 records; their whole-record hashes differ because of
process-local fields. This rules out a different starting numeric state as
the reason for the previously measured 5,000-step difference. At step 5,000
the source force error is `0.13069285613623946 N` versus native
`0.9513385174874471 N`; that later divergence remains unexplained. A useful
next bracket is the first periodic UI/display update, around 1,000 completed
Case-1 steps, with force-assembler and state packets on both sides. The
first-100-step result does not establish parity for the later solver,
generated lookup, or runtime tyre model.

Reproduce the offline comparison without a new native run:

```powershell
python -B tyres/tools/compare_sport_case1_earlysteps.py tyres/output/reconstruction/sport225-case1-earlysteps-20261130-2308 tyres/output/reconstruction/sport225-case1-source-earlysteps-20261130 --out tyres/output/reconstruction/sport225-case1-earlystep-comparison-20261130.json
```
