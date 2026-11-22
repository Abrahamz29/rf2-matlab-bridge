# Native log-speed and WLF coordinate

`runtime_logspeed.py` reconstructs the mixed-precision upstream path in
ModMode140989870. Its64 float32 coefficient words are loaded from the retained
table at RVA0xf08b90; SHA256 is checked before use. Source and table hashes are
in `references/rf2-reconstruction/runtime-logspeed-table.json`. There is no
replacement with standard log/log10 or a fitted approximation.

The input speed squared is `(v0*v0+FLT_MIN)+v1*v1`, computed in binary64 and
then rounded to float32. Mantissa bits are combined with exponent127 to form
a float32 mantissa in[1,2). Its upper four fraction bits choose one of16 cubic
segments. The exponent follows the native signed32-bit subtraction and
arithmetic right shift. Cubic evaluation performs six separately rounded
float32 operations: multiply, add, multiply, add, multiply, add. It is not
fused. The resulting float32 polynomial and integer exponent are promoted to
binary64, added, and multiplied by0.34657359027997264.

Prepared temperature mixing uses
`T=(terrainT-contactT)*runtime7d8+contactT`.
Let delta=T-runtime800; add
`(delta*runtime808)/(delta+runtime810)` to the log-speed coordinate. These are
explicit prepared runtime fields; the API does not silently equate them to
raw TGM WLFParameters or another executable's object offsets. The result is
stored at contact+0x100 in the native kernel, not runtime+0x100.

The result exposes binary64/float32 speed squared, raw speed/mantissa words,
segment index, exponent, four coefficients, all six rounded operations,
temperature mixture, temperature delta, shift and final coordinate.
Zero velocity is handled by the native FLT_MIN regularizer, yielding exponent
-126 rather than negative infinity. Float32 overflow and a zero WLF denominator
are rejected as offline admission limits; native exceptional behavior is not
invented. Python's ordinary round-to-nearest float32 conversions model the
observed MULSS/ADDSS sequence; alternative native rounding environments and
live contact-state comparison remain unvalidated.

Four tests cover all16 segment boundaries and their immediately preceding
float32 values, powers of two, zero velocity, temperature shift and exceptional
inputs. Run `python -B -m unittest discover -s tyres/tools -p test_runtime_logspeed.py`.
This produces a prepared runtime coordinate, not grip or a complete contact law.
