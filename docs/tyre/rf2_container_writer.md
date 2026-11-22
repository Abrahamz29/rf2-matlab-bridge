# Modern container serialization

`tyres/tools/tgm_container_writer.py` reconstructs the container-writing portion
of ModMode `0x1409a97b0` and its encoder `0x140997ae0`. Evidence was obtained
from the running tTool code, then statically decompiled. Original executable,
captured code and analysis artifact hashes are bound in
`references/rf2-reconstruction/modmode-runtime-capture.json`.
Local pseudocode and full evidence remain in the ignored
`tyres/output/reconstruction/modmode-runtime/` directory.

The writer accepts native little-endian payload bytes. Each uint32 is encoded
into five base85 digits with alphabet `*` through `~`, highest digit first;
25 words occupy each payload line. LookupV2 v1.103 contains
`P*T*R*(NumNodes+6)*32` bytes. Its checksum uses uint16 little-endian words,
initial accumulator0 and weight15249, with weight increment13.

PatchV1 v1.103 stores up to eleven named cases in native case order. Each
case contains 128 R bytes and `NumNodes*12*7*4` D bytes. The two C values are
returned by the encoder separately: initial accumulator531, weight7829,
increment17. In both algorithms the weight is masked by32767 after each
increment and, when below the increment, incremented again; the accumulator
wraps modulo2^32 and prints as signed int32.

The API validates shape, names and explicit deflection step. It emits section
text, without modifying an input TGM or the installation. It accepts stored
seven-sample patch data only: reducing runtime thirteen-sample arrays back to
seven samples is not inferred. Empty patch cases produce no section.

```powershell
python -m unittest discover -s tyres/tools -p test_tgm_container_writer.py
```

Four checks passed, including the actual 69-node R1 file: lookup payload and
checksum are byte-exact after encode/decode; every patch R/D/C line equals the
original text, including wrapping. Synthetic checks cover unequal grid counts,
word order, line lengths, case ordering and invalid shapes. This does not prove
that a newly computed tyre can be loaded or that a new lookup is physically
valid. No independent QSA result has yet replaced the original payload.
