# Legacy LookupData checksum scope (2026-11-30)

The legacy `Bin` transport carries `192 + NumNodes*320` native bytes per grid
point. The installed reader retains the first 192 header bytes and the first
32 bytes of each 320-byte node slot, giving a compact stream of
`192 + NumNodes*32` bytes per point. For the two distinct local Sport TGM
fixtures below, the stored `LookupData Checksum` equals the existing LookupV2
weighted-uint16 checksum of that **compact stream**, not of the full `Bin`
stream. The transport words are byte-reversed before either calculation, as
the native `%8x` reader stores uint32 values in little-endian memory.

| Source TGM SHA-256 | Stored checksum | Full native `Bin` checksum | Compact checksum |
| --- | ---: | ---: | ---: |
| `c42149d61e127e35094898df763288ce356b01cde176ec2f43ec9be7629ef6b2` | 1100694750 | -221610550 | 1100694750 |
| `aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171` | 219091227 | -1498455309 | 219091227 |

Both files declare version 1.103, 49 nodes and a 5 × 3 × 4 QSA grid. Each
decoded full stream is 952,320 bytes and each compact stream is 105,600 bytes.
`tgm_container_schema.inspect` now computes and checks the legacy checksum
only when the declared dimensions allow unambiguous compaction. The two
version-1.103 matches support this scope; older versions and a native checksum
call trace remain unverified. A source without a stored `Checksum` yields an
unknown match status.

Local sources: the two `tyres/cache/tgm/BFGoodrich_g-ForceSport_*.tgm`
files identified by full SHA-256 above; checksum and compaction implementation
in `tyres/tools/tgm_container_schema.py`. No external source was used.
