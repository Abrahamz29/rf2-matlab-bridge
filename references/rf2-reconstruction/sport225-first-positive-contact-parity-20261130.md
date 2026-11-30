# Sport225 first positive Patch contact: same-step replay (2026-11-30)

Native packet: ignored `tyres/output/reconstruction/sport225-first-contact-20261130-56536/`, automated contact test ID 5, integration step 538, 49 profile nodes × 2 layers × 122 sections = 11,956 state nodes. Its manifest SHA-256 is `fd1ca0fbfcc1f79f1cbd0fbb4d37e544697d3bc49e8b572c75041417e6ebdbc3`; source ModMode SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`; source TGM SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`. The four native phases are force entry, after eight-color bulk, force return and integration-step return in the same guarded thread/allocation.

`tyres/tools/compare_sport_first_contact_step.py` verifies all packet/manifest hashes, saved observations, identity, source TGM, matching native phase allocation and no position/velocity drift during force assembly. It feeds native current state/profile values to the existing force primitives; source bulk references/material are regenerated from the TGM. The first force call had exact end-to-end force parity but no active contact (`sport225-patch-first-force-parity-20261130.md`). This later call is the first with a positive plane penalty.

| Calculation | Exact native equality | Error / status |
|---|---:|---|
| Plane penalty `node+0x90`, computed from native current positions, plane and profile `+0x2c8` | **11,956/11,956 float64 values** | 0 N; only node 73 (sector 0, outer layer, profile 24) is positive: `0.09499068637574752 N` |
| Full source force assembly with **initial** cell rotations at step 538, after bulk | 0/35,868 force components | Maximum vector error `19.432700900081777 N`, RMS `5.748151139626344 N`; diagnostic only |
| Source link/pressure/anchor/plane tail seeded with **native post-bulk forces** | **35,868/35,868 force components** | 0 N |
| Integration from **native force-return forces**: position | **35,868/35,868 float64 components** | 0 m |
| Integration from **native force-return forces**: velocity | **35,868/35,868 float64 components** | 0 m/s |
| Integration controls | ramp, damping and plane match | ramp `1.0`; damping `0.9964465327394585`; plane `-0.3163563045299788 m`; `dt=1.2281333718750003e-06 s` |

The complete late-step source assembly diverges at the **first observed post-bulk boundary**. Step 538 does not refresh bulk rotations (`538 & 31 != 0`), and the packet does not retain the current native per-cell rotation records. The diagnostic uses their TGM-initialized versions. Earlier integration also changes the current state; native current positions/velocities are supplied here. Thus the size of the post-bulk difference must **not** be attributed solely to a faulty bulk force law or solely to missing rotations without a native pre-bulk/rotation packet. The exact downstream replay from the native post-bulk vector shows that link, pressure, anchor and active plane-contact arithmetic do not introduce an error at this same state. The exact drift replay shows the existing integrator/plane controller matches this observed step **when the native current force vector is supplied**.

Report: `tyres/output/reconstruction/sport225-first-contact-20261130-56536/comparison-final.json`, SHA-256 `e26280c5b2fbf7efcec0cb76fd37bd9ffabcc96d75d57cb87541ee61c7600930`. Reproduce offline with a fresh output path:

```powershell
python tyres/tools/compare_sport_first_contact_step.py tyres/output/reconstruction/sport225-first-contact-20261130-56536 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-first-contact-20261130-56536/comparison-repeat.json
```

The real packet comparison, Python syntax and `git diff --check` passed. The next discriminating measurement is the same late-step pre-bulk initialized-force vector and a small set of native prepared-cell rotation/material records (or a verified replay of rotations from the last refresh). The full 538-step source trajectory and completed Patch equilibrium remain unproven.
