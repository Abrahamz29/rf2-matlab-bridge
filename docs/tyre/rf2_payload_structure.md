# Raw payload structure investigation

Observed 2026-11-22. All counts below concern local decoded bytes, not a proven
physical layout. External sources were not used. Reproduce with
`python tyres/tools/analyze_tgm_payload_structure.py <TGM paths...> --out <report.json>`.
Tool records input SHA-256, stream SHA-256, raw word offsets, float interpretations,
selected lag equality statistics, and exact changed word indices for pairwise diffs.

## Sources and observations

| Local source | SHA-256 | Lookup words | Patch R words | Patch D words |
|---|---|---:|---:|---:|
| `tyres/input/tgm/G_9.2-20.0-13x10_Soft_Slick_1975.tgm` | f668b0a5ab53669901c858c9e0ac989e11a25af2fd3905bbbd91ea3296d1f75f | 43680 | 352 | 145860 |
| `tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm` | df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1 | 36000 | 352 | 63756 |
| `tyres/cache/tgm/BFGoodrich_g-ForceSport_195-55-R15x7__c42149d61e12.tgm` | c42149d61e127e35094898df763288ce356b01cde176ec2f43ec9be7629ef6b2 | 238080 (legacy) | absent | absent |

The legacy payload has 212040 zero words. Modern LookupV2 streams above have
no zero words. Raw word count alone cannot identify logical record sizes.

## Strong float64 hypothesis

For LookupV2 and Patch R, interpret each pair of decoded words as an IEEE-754
float64 with **low 32-bit word first**, keeping big-endian bytes inside each word:
`struct.unpack('>d', payload[i+4:i+8] + payload[i:i+4])`.

For both modern reference LookupV2 streams this yields zero nonfinite values,
zero nonzero values below 1e-100, and zero magnitudes above 1e100. Direct float32
interpretation instead yields 69/70 nonfinite words and 5174/4290 magnitudes
above 1e20. This is strong evidence for double precision, not proof of each
field's type or meaning.

GY Lookup candidate prefix: 0.4995359463320689, 0.3198716650870443,
0.3198716409109839, 2.3024567498773147e-16, 2.444881621672912e-13,
0.42197101558153055. Do not assign physical names from plausible magnitudes.

Patch R candidate values at byte offsets 16/24/32:

- GY: 137895.0, 353.15, 21225.199999999997.
- R1: 210000.0, 348.15, 31733.35.

These resemble pressure, temperature and squared rotation coordinates; confirm
against input axes and deserializer before assigning semantics. R has 176
candidate doubles in both files, despite different D lengths.

Patch D instead contains entirely finite, non-subnormal BE float32 values with
no magnitude above 1e20, in both references. Little-endian float32 creates
568/265 nonfinite values. Treat D's float32 interpretation as a separate
hypothesis; applying the R/Lookup double interpretation indiscriminately is wrong.

## Existing variants do not supply solver perturbations

Both `tyres/input/legacy/inputG_9,2-20-13x10_Soft_Slick_1975.tgm`
(SHA f78ae0b77c5f25b3be26789c640a0c2dfe5ccd79ed84c2d44ca9b0715c74e749)
and `tyres/input/legacy/tgm builderG_9,2-20-13x10_Soft_Slick_1975.tgm`
(SHA 6029f6db5f9dbbf39e3a83765e957e11aba488cb318d2f5e480a45c0bfa81f82)
have byte-identical decoded LookupV2, R and D payloads to the primary GY file.
Their text differs, but they cannot demonstrate a structural parameter's causal
influence on generated data. Reusing existing lookup blocks after editing inputs
is one possible explanation; actual generation history remains unknown.

## Next falsifiable checks

1. Identify 64-bit loads and conversion/word-swapping in the native deserializer.
2. Verify the Patch R coordinate candidates against file axes and native consumers.
3. Establish real array dimensions and storage stride from native allocation/indexing.
4. Generate controlled solver perturbations with an independently recorded baseline.

Neither selected lag correlations nor divisibility by the QSA grid establishes
record boundaries. No header or universal per-condition width has been proved.

## Native reader corroboration and container decoder

`tyres/tools/tgm_container_schema.py` implements the now-observed transport and
container rules from Dedicated executable SHA-256
`694a10e444e20a51f10c125c3cdd744c0c68426b1746ba992a013590e6099b66`,
Ghidra 12.1.4. Local evidence bundle:
`tyres/output/reconstruction/dedicated-reader-evidence.json`.
Reader `0x1404f6300` evidence
`ev_e8aff4379c7a8f013682e54dcce3f56aebb6e342914da83ec3db5ca539f42638`;
radix decoder `0x1404f93a0`; checksum `0x1400943f0`.

- Native decoding stores each radix85 integer as little-endian uint32. The old
  extractor's big-endian word bytes are a transport representation. Reverse bytes
  within each word before interpreting native doubles/floats.
- Reader binds `NumNodes` to object offset `+0xb28`.
- LookupV2 expected length is `grid_points * (NumNodes + 6) * 32` bytes.
- Each compact record has 192 leading bytes and 32 bytes per node. The decoder
  exposes these as 24 candidate doubles and 4 candidate doubles/node, keeping
  physical meanings and axis ordering unresolved.
- Legacy source records use `192 + NumNodes*320` bytes. Reader copies the first
  192 bytes and the first 32 bytes of each 320-byte node slot into compact data.
  For versions before 1.102, compact header offsets 72..95 are set to zero.
- For two distinct version-1.103 legacy Sport files, the stored LookupData
  checksum matches this compact stream, not the full `Bin` stream. The reader
  reports a match only when dimensions permit compaction. See
  `../../references/rf2-reconstruction/legacy-lookup-compact-checksum-20261130.md`.
- Patch has 11 named cases, each R exactly 128 bytes. D runtime storage holds
  `NumNodes*12*13` float words. Version 1.103 accepts seven rather than thirteen
  values per row and expands them; decoder reports source/runtime sizes separately.
- Lookup checksum sums native little-endian uint16 words with initial weight
  0x3b91, increasing weight by 13 modulo 0x8000 and skipping weights below13.
  Accumulator wraps uint32; result is signed int32. This reproduces R1 -539184238
  and GY -576177383. Patch C checksums use an unresolved algorithm and are not
  treated as verified by this function.

**Primary GY input is internally inconsistent:** declared NumNodes75 gives
155520 expected LookupV2 bytes, but actual length174720 corresponds to85 nodes.
Its D cases contain13260 words, likewise85*12*13. Lookup checksum nevertheless
matches: integrity of stored bytes does not validate their compatibility with
edited inputs. The decoder rejects semantic record splitting for this mismatch.
R1 Lookup length and checksum agree; its 1.103 D cases correctly contain5796
words =69*12*7. Prefer R1 for the initial executable reference baseline.

The offline radix85 decoder rejects uint32 overflow instead of reproducing the
native wrapping behavior on malformed data. This stricter validation is deliberate.


### Follow-up consumer confirmation

`0x140501be0` now confirms double reads and conversion to runtime float32.
The 192-byte header is24 doubles; each32-byte node slot is4 doubles, rather than
merely a plausible numeric interpretation. `0x1404f4520` confirms axis order:
pressure slowest, temperature middle, squared rotation fastest. Earlier
hypothesis wording above describes the discovery stage, superseded by these
consumer observations. Individual physical field meanings remain incomplete.


Legacy byte-order check: the reader uses `sscanf(..., "%8x", uint32_destination)`
for each eight hexadecimal characters, advancing destination by four bytes.
Thus `Bin=12345678abcdef01` becomes native bytes `7856341201efcdab` on x86-64;
it is not a direct hex-byte buffer. A dedicated regression covers this rule.
Local R1 and legacy Sport regression tests verify record lengths, checksums where
implemented, all11 patch cases, and source/compact strides. Missing ignored cache
files produce explicit test skips instead of silently choosing a different tyre.

### Patch-C checksum resolved from ModMode writer

A subsequent ModMode observation (functions0x140997ae0 and0x1409a97b0)
resolves the previously unknown Patch checksum: over native little-endian uint16
values, accumulator starts at0x213 and weight at0x1e95. Add word*weight modulo2^32;
then weight=(weight+0x11)&0x7fff, adding0x11 again when weight<0x11. Return signed
int32. Writer emits `C=(R_checksum,D_checksum)` for each named case.

`tgm_container_schema.patch_checksum` implements this separately from the Lookup
checksum. All44 individual stream checksums across11 R1 cases and11 GY cases
match their stored C pairs exactly. `inspect` now records each stored/computed
pair and match status. The GY dimension inconsistency remains unchanged: matching
checksums do not prove consistency with the edited node declarations.
