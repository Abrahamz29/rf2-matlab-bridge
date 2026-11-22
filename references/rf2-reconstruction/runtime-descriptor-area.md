# Source geometry to runtime material area

Source: authorized ModMode analysis hybrid, functions `140995230` and
`1409ae430`, retrieved 2026-11-22. Local C/ASM exports reside in
`tyres/output/reconstruction/modmode-runtime/`; evidence checkpoint 181 is
indexed by `modmode-evidence-index.json`. Original binary is unchanged.

`995230` computes segment lengths separately from source outer node coordinates
`(+0,+8)` and constructed inner coordinates `(+e8,+f0)`. Descriptor `+98`
is inner cross-section arc width; `+a0` is outer arc width. They are not lateral
endpoints. Both use the same two fractional node-index angular crossings.

For crossing indices `a=i+fa`, `b=j+fb`, initialize the middle width sum as
`fb*segment[j] - fa*segment[i]`, then add segments `i..j-1` in ascending
order. All seven tread descriptors receive this sum times binary64 `1/7`.
ASM `995896/99589e` explicitly uses MULSD, not division by seven. Left/right
sidewall descriptors receive their separate remaining arcs. The half-width
used subsequently only advances the material integration to its midpoint;
it does not halve stored widths.

Descriptor center node/fraction is selected by OUTER arc length. `9ae430`
interpolates inner radius from node `+f0`, outer radius from `+8`, each as
`(next-current)*fraction+current`, then multiplies by SizeMultiplier's second
component. For each radius, cell arc is `abs((radius*2pi)*(1/72))`.

Runtime material `+20` stores `(outerWidth-innerWidth)+innerWidth`;
`+48` stores `(outerArc-innerArc)+innerArc`; `+50` stores the reciprocal of
`material[+48]*material[+20]`. Preserve those subtraction/addition operations
when comparing native floating-point results. Seven tread material records
are runtime pointer `+1248` plus `(index+1)*1cf8`.

These widths and radii provide a source-only input to the proven per-area
spring/damper conversion. Capturing `+20/+48/+50` permits independent native
validation without treating captured constants as source defaults.
