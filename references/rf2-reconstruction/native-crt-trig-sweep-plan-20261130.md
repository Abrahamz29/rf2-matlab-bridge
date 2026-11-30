# Bounded native CRT sine/cosine sweep

Prepared and run 2026-11-30 in a previously used idle R1 ModMode instance.
This is a further validation of `tyres/reconstruction/qsa_native_crt_trig.py` beyond
the 210 R1 QSA section angles and 72 independent segment-table angles that
already match bitwise. The installed ModMode EXE identity is SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the R1 TGM identity is SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.

The retained unpacked ModMode PE has SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
Its exact 14-byte prologue at both sine RVA `0x55eed0` and cosine RVA
`0x55e720` is `4881ecf8000000660f57d2f20f11`; the opt-in recorder checks
these bytes **in live memory** before invoking either function. The decompiled
finite-angle branches of `0x14055eed0.c` and `0x14055e720.c` use local stack
state and arithmetic; their NaN/Inf and large-angle helper paths are excluded
by the input bound. Native return values in `XMM0` were already observed at
anchor callsites in `r1-fy-native-anchor-angle-parity-20261130.md`.

`tyres/tools/capture_rf2_crt_trig_sweep.py` first takes a read-only QSA
snapshot to gate the installed EXE, exact R1 TGM, 69×2×210 profile and idle
UI flags. It then attaches a separate Frida JavaScript context and calls the
two functions with `NativeFunction(..., 'double', ['double'], {abi:'win64'})`.
The fixed input list contains all 210 QSA angles, branch-neighbor angles
around π/4, π/2, π and 3π/2, plus 512 seeded random finite angles. It is
deduplicated and capped at 1,024 values, with each binary64 input and output
stored as eight little-endian bytes. The native script rechecks idle flags
before and after all calls. The offline validator compares each result
bitwise to the reconstructed CRT function and reports every mismatch. It
does not alter code, hooks, tyre state or files in the target process.

The invocation itself is **not a passive read**: Frida injects a runtime and
calls native functions on its own thread. For these finite inputs, the saved
decompilation exposes no target memory write beyond local stack storage, but
thread-local floating-point or error-state side effects cannot be ruled out
solely from pseudocode. Use an **idle disposable ModMode R1 instance**, not a
virgin instance reserved for a solver capture; stop if identity or prologue
gates fail. The test result is valid only for the exact EXE and observed input
set. A mismatch should be investigated against instruction order and MXCSR
before changing the tyre model.

```powershell
python tyres/tools/capture_rf2_crt_trig_sweep.py <idle-r1-pid> tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-native-crt-sweep-<run-id> --timeout 120
```

Frida's [JavaScript API](https://frida.re/docs/javascript-api/) documents
`NativeFunction` argument and return types, Windows x64 ABI and scheduling;
retrieved 2026-11-30 for this harness design. Local byte and schema gates are
tested by `python -m pytest tyres/tools/test_capture_rf2_crt_trig_sweep.py -q`.
The offline tests alone did not prove that a live call would succeed or that
the reconstructed CRT function is exact for untested input doubles.

## Observed bounded run

The exact source/profile/idle and live-prologue gates passed. The fixed,
deduplicated list contained **736 angles**, yielding 1,472 sine/cosine
binary64 results. The reconstructed CRT function matched **1,472/1,472**
native values bitwise; the mismatch list is empty. The raw `results.json`
SHA-256 is
`fd6bf17bc17af8818fe27a2e3309991e3b3e9070d9a1f4e708826e4b0c9f810a`;
the `comparison.json` SHA-256 is
`6d78f4f61b989039d0cede39aa53775a60255958e9f9ce736bf0a7d37840b2ec`;
the manifest SHA-256 is
`7e0b7111411ba8928df8d6cd93bb10ecb5ba3466a62a96516d917beb3a719293`.
All are retained locally under ignored
`tyres/output/reconstruction/r1-native-crt-sweep-20261130/`.
This substantially broadens tested finite-angle coverage, but does not prove
unobserved inputs, nonfinite/large-angle CRT branches or later tyre states.
