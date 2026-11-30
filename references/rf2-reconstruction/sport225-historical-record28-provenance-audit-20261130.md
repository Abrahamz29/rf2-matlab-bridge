# Sport225 historical record 28: generator provenance audit

Local evidence inspected 2026-11-30. Sources: cached
`tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm`
(SHA-256 `aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171`),
the installed `pTool/BFGoodrich_g-ForceSport_225-50-R16x7.tgm`, installed
`Bin64/rFactor2 Mod Mode.exe`, Steam `appmanifest_365960.acf`, and the local
native comparison in `sport225-full-grid-record28-route-20261130.md`.
No external source was used. This audit did not run the simulator.

## What the local files establish

- The installed stock pTool TGM and cached source are byte-identical by SHA-256.
  The cached file's creation time is 2026-05-23 12:24:36 and modified time is
  2026-05-19 18:03:04; the installed pTool copy was created 2026-05-21
  22:38:00 and has the same modified time. These are local distribution/copy
  timestamps, not a recorded QSA generation time.
- The Sport225 prefix says `//[[gMa1.002f (c)2014]]`; `[LookupData]` says
  `Version=1.103` and `Checksum=219091227`. The checksum checks encoded
  payload integrity, not whether that payload was produced from the currently
  adjacent input declarations. The 2014 copyright marker and 1.103 container
  version do not identify a generator executable. The Sport R1 sources carry
  a 2016 marker while also using `Version=1.103`, demonstrating that the latter
  is shared across assets with different copyright markers.
- The installed ModMode PE reports product/file version `1.1.3.4`, SHA-256
  `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
  modified 2026-05-19 18:03:03. Steam's local appmanifest says build ID
  `15305357`. These identify the current rerun environment; neither is
  embedded as provenance in the historical Sport225 lookup.
- The original 60-point grid, source TGM and fresh current PE produced a
  target record different from historical record 28: 12/12 packed inverse
  fields, 21/24 header fields and 196/196 node fields differ. Thus restoring
  the full grid alone is insufficient under this current executable and state.
  The historical file stores no raw 6×6 compliance matrix or solver trace.

## Interpretation and lowest-cost discriminator

There is no verifiable generating-version clue in the inspected source. A
different historical executable, a lookup carried forward after edits to the
TGM declarations, or an unrecorded solver mode/state remain open. The file
timestamps and copyright marker must not be used to choose between them.
The full-grid difference also does not distinguish these hypotheses.

If a separately sourced, legally available earlier ModMode binary is found,
first hash and record its PE version and run only the exact Sport225 *one-point*
condition (234,100 Pa gauge, 353.15 K, zero rotation), with a virgin process
and the identical source record as input. Compare the compact 1,760-byte
output, especially K[2] and K[10]: these two fields stayed bitwise constant
across the current one-point, two-pressure and 60-point contexts, yet differ
from historical values (`1963656.2638354788` vs `2026659.3415856913`, and
`47245.44024137475` vs `43481.98887553117`). A candidate matching the
historical pair would justify a full-grid confirmation; a pair mismatch
rejects that candidate's virgin one-point run only. A full 60-point match is
required before attributing the source lookup to that binary. No candidate
binary has yet been located or tested in this audit.

Separately, obtaining an independently archived Sport225 TGM with a trusted
creation history would allow bytewise comparison of the pre-lookup declarations
and record 28. If the declarations differ while lookup bytes match, that would
prove a carried-forward lookup across source edits. Equal files would leave
the original generating version and state unresolved.
