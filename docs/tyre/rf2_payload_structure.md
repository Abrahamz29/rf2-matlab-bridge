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
