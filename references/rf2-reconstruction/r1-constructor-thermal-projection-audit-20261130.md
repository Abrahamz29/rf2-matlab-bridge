# R1 constructor thermal projection audit

Audited 2026-11-30 against the retained local ModMode listings
`tyres/output/reconstruction/modmode-runtime/0x1409ae430.c`,
`0x14098d510.c`, and `0x1400b2380.c`. This is a source-level deduction;
no fresh native constructor packet was available.

The initializer writes one Kelvin value into all five depths of each of the
72 × 9 thermal cells (`9ae430:1727–1765`). It then builds eight ten-index
sector lists and calls `98d510` eight times with its timestep argument zero
(`9ae430:1928–1954`). Before each call it zeros the sector field consumed as
the heat input at `98d510:295,307–310` (`9ae430:1946–1951`).

Under finite prepared material coefficients, these constructor calls have
zero **temperature** increment in the retained source:

- The sector heat input is zero (`98d510:307–365`).
- The four depth differences inside `0b2380` are zero because all depths
  start at the same Kelvin value, including its fixed-interval sidewall
  calls (`98d510:405–449`).
- Cross-width and circumferential differences are multiplied by timestep
  zero (`98d510:451–582`).
- Gas/ambient convection coefficients and radiation share the same zero
  timestep factor (`98d510:584–705`).

Thus the pre-sector and post-constructor 648 × 5 **temperature projection**
should be identical, provided the actual constructor call uses the decompiled
zero timestep and its prepared intermediates stay finite. This does **not**
establish equality of the complete state. `98d510` updates sector
accumulators, resets 504 tread timers to the fixed interval, and can update
history when wear is enabled (`98d510:280–306,411–428`). The decompiler's
seven-argument signature also requires care: the retained callsite ASM
establishes zero for several floating arguments but not every formal argument.
The later R1 snapshot with 122 changed temperature vectors is therefore
consistent with one or more subsequent runtime updates; it cannot tell which
constructor side fields the first update inherited.

The highest-value native capture is now narrower than a thermal-only replay:
in one fresh R1 invocation retain the post-`9ae430` 648-cell temperatures,
504 tread timers/histories, eight sector records (`400+sector*60`), thermal
and wear flags, and gas state. Capture the first `9ac770` entry and every
nested `98d510` entry/exit in order, because collision preparation and a
zero/one/multiple-sector schedule can precede the first heat transition.
Compare the constructor temperature projection first; use the captured
post-constructor side state as the exact input for a source replay of the
first runtime step. A second linked step is still needed for wear history,
pressure and gas feedback. No existing retained packet spans these states
with one invocation identity.
