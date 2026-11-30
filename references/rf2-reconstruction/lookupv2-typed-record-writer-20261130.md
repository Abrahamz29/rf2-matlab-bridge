# Typed LookupV2 record to TGM writer boundary

Reviewed 2026-11-30 from the retained local R1 TGM
`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`,
the existing `tyres/tools/tgm_container_writer.py` and
`tgm_lookup_extract.py`. No new native process or binary analysis was used.

`tyres/reconstruction/qsa_lookup_record_bytes.py` accepts 24 scalar header
doubles and a flat `4*N` profile sequence. It packs native little-endian
binary64 words in record order: header, then for each profile node
`X,Y,direction-X,direction-Y`. `lookup_payload` concatenates one record per
declared pressure/temperature/rotation-squared grid point; the caller supplies
the documented P-slowest/R-fastest order. The existing `lookup_section`
encodes that byte payload, checks the declared size and emits the checksum.

The focused real-fixture test decodes all **60** R1 LookupV2 records (69 profile
nodes, 300 doubles and 2,400 bytes each), passes typed header/profile values
through the packer and existing writer, and reproduces all **144,000 bytes**
and the stored checksum. It also rejects incomplete profile, grid and nonfinite
words. Run `python -B -m unittest tyres.tools.test_qsa_lookup_record_bytes -v`.

This closes a typed-value-to-container serialization boundary. The test
starts from stored R1 values; it does **not** independently generate those
values from TGM structure, solve QSA, validate PatchV1 or establish physical
tyre accuracy. The source-driven profile producer can feed its flat `4*N`
sequence into this packer once the complete 24-word header is available.

The retained Sport225 packets provide a narrower end-to-end record check.
The test binds both captures to the same tTool executable SHA-256, TGM
SHA-256, 49-node/2-layer/122-section model and pressure/temperature/rotation
condition. It verifies that the Case0 header words 0..8 and all 196 profile
words are bit-identical across the separate Case0 and Case4 runs before
combining evidence. The existing Case0 state audit computes eight baseline
header words. The source-hashed ModMode CRT atan table and CRT section trig
feed the previously validated ring observer, which computes header word 4
bitwise from the same native Case0 solved state. The solved-state profile
function computes the 196 profile words; inversion of the captured Case4
compliance matrix computes twelve inverse header words. Patch-derived words
9..11 remain **native stored inputs**. Thus 217 computed words plus three
explicitly supplied native words reproduce the full 220-double, 1,760-byte
Sport225 LookupV2 record.
This establishes exact record assembly from those bounded inputs. It does not
establish independent TGM-to-equilibrium QSA or Patch-volume generation.

Local capture sources: `tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568/early-0.bin`
and `tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/matrix.bin`,
with their adjacent range, provenance and manifest JSON files. No external
source informed this implementation. The ring observer reads the CRT atan
table from the installed source-hashed ModMode PE using
`tyres/reconstruction/qsa_native_crt_atan.py`; the bounded branch and its
Case0 parity are documented in `sport225-ring-crt-atan-matrix-parity-20261130.md`.
