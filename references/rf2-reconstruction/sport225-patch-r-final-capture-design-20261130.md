# Sport225 final Case-0 PatchR capture

Local source: retained `tyres/output/reconstruction/modmode-runtime/0x14099f260.c`,
lines 1067–1221, inspected 2026-11-30. On successful contact test ID 14
(`param_2 % 10 == 9`), the automated caller copies test 0's first 16 doubles
to `QSA+0x3f8`, applies the center-X correction to entries 0, 6, 14 and 15,
then replaces entries 10–13 after the `FUN_140ab0270` cubic solve. The
function finishes the case's `D` vector before returning. This identifies the
successful `0x14099f260` return for ID 14 as a bounded observation point.

`tyres/tools/capture_rf2_sport_patch_r_final.py` arms a read-only hook there
for the exact one-point Sport225 TGM and executable. It checks the virgin
process, axes, original compact lookup and controller; the hook checks the
successful return, all ten completed native test records, and the expected
sample lengths. Its 2,000-byte packet contains the final 128-byte `R`, all ten
0xb8-byte test headers, and the four center-X doubles actually used for the
test-0/test-9 midpoint. The decoder reconstructs `R` from those *same-call*
native inputs and compares all 16 binary64 words bitwise. It reports the
solver status and separate hashes of `R` and the complete packet.
For the 49-node profile, both midpoint indices are node 24. At this
successful test-14 return the QSA byte at offset 0 is 0 while the automated
controller flag is 1; the recorder checks these values separately.

Example for a **fresh loaded, idle** tTool process after explicit run setup:

```powershell
python -B tyres/tools/capture_rf2_sport_patch_r_final.py <PID> <EXACT_ONE_POINT_TGM> --out tyres/output/reconstruction/sport225-patch-r-final-<RUN_ID>
```

The recorder has not yet been run on a native process. An older retained
packet does expose final `R[0]`, which the source reconstructs bitwise;
the other fifteen final doubles are still absent
([retained R[0] audit](sport225-retained-final-patch-r0-20261130.md)).
The recorder's offline test assembles a **synthetic** `R`
from retained native source headers, then checks packet decoding, one-bit
field mismatch detection and digest rejection. This tests the capture format,
not native output agreement or independent contact-test generation.
