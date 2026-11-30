# Sport225 one-point legacy lookup diagnostic

Local binary and TGM evidence, 2026-11-30. The source is
`tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm`
(SHA-256 `aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171`).
It has 49 nodes, two layers, 122 sections and a 5×3×4 QSA grid. Its
`[LookupData]` has 60 records of 15,872 bytes each. The installed ModMode
reader `0x1409a6550` consumes exactly that many legacy `Bin` words, then
copies the 192-byte header and first 32 bytes of each 320-byte node slot into
its compact runtime lookup. In this legacy branch it does not read or verify
the textual `Checksum=` entry; the modern `[LookupV2]` branch has a separate
checked checksum path.

`tyres/tools/build_sport225_onepoint_legacy.py` selects original record 28:
234,100 Pa gauge pressure, 353.15 K and zero squared rotation. It changes
only the QSA axes before `[LookupData]`, retains the selected 15,872 native
record bytes exactly (SHA-256
`d04e0f95987b7796d3b37a0b16c9c718b21064021014cc3ffa5f50e766d44068`),
and serializes them in the legacy `Bin=` hex-word format. The compact form
has SHA-256 `1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`.
It omits the original checksum line because that number belongs to the full
60-record source and no legacy checksum algorithm is claimed here.

The output
`tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm`
has SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
Its manifest pins the source, axes, selected record and output hashes.
`tgm_container_schema.inspect` finds one expected/actual legacy record, and
the targeted test decodes the output and compares that record byte-for-byte
against the source slice. The generator and test were run successfully.

## Native load control

The diagnostic output was copied byte-identically as installed `pTool/sp1.tgm`
and loaded in a fresh tTool process (PID 52016 for this run). The UI showed
the Sport cross-section with 49 profile nodes. A read-only idle snapshot at
`tyres/output/reconstruction/sport225-onepoint-native-load-20261130/qsa-snapshot.json`
(SHA-256 `7fa81707ddf328478326127b00248fdb29eae7e6d46a387e72c53dc5978cebdb`)
confirmed source and TGM hashes, 49 nodes, two layers, 122 sections, 11,956
state nodes, total mass 11.311250722447982 kg, step counter `0xffffffff`
and disabled physics/automated flags. This establishes native loading of the
one-point legacy file. The live QSA axis values, structural convergence, any
new matrix and physical validity require separate checks.
