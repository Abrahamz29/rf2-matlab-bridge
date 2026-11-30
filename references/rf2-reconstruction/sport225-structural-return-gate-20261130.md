# Sport225: structural return gate for cases 0–2

Local evidence inspected 2026-11-30: installed ModMode hybrid disassembly/decompilation at
`tyres/output/reconstruction/modmode-runtime/0x14099f260.asm`,
`0x14099f260.c`, `0x1409a46b0.c`, `0x1409a44c0.c`, and caller
`0x1407dc350.c`; native packets in
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568/`.
No simulator run was made for this audit.

## Return condition

For an already initialized structural test, `0x1409a09b7` calls the QSA step;
`0x1409a0af9–0x1409a0afc` repeats until the fixed batch is finished (1000
steps in the axisymmetric cases 0–2). At `0x1409a0b17`, the scheduler calls
`0x1409a46b0`; `0x1409a0b1c–0x1409a0b24` branches to the zero-return path
at `0x1409a3be2` when progress is below 100. The completed-record path ends
with `AL=1` at `0x1409a3bde`. There is no total-step cap in this structural
return path. The return step counts are batch boundaries, not evidence of a
20k/48k/30k forced advance.

The caller (`0x1407dc350.c`, source lines 107–110 and 339) branches away when
the QSA function returns zero and increments its requested test index only
after a nonzero return. This connects the numerical return gate to automatic
case advancement.

`0x1409a46b0` reports exactly 100 when

`E = max_i ||F_i|| + (sections × Σ_active ||F_i||)/N_full ≤ (TotalMass + 8) × 10⁻⁵`

for axisymmetry. Otherwise it reports `100 × sqrt(threshold/E)`. The force
accumulation in `0x1409a44c0` uses the current `state+0x00..+0x10` force
vectors; completion calls it with recomputation disabled. Here the active
sector has 49 nodes × 2 layers = 98 states, the full allocation has
98 × 122 = 11,956 states, and TotalMass is 11.311250722447982 kg.

| Case | Returned step | Global counter | Max force (N) | Mean force (N) | E (N) | Threshold (N) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 19,999 | 20,000 | 0.00010022895164620596 | 0.00004574761546968507 | 0.00014597656711589103 | 0.00019311250722447982 |
| 1 | 47,999 | 68,000 | 0.00008530685826133513 | 0.00004711128082271677 | 0.0001324181390840519 | 0.00019311250722447982 |
| 2 | 29,999 | 98,000 | 0.00010683209957912286 | 0.00005877022601857350 | 0.00016560232559769636 | 0.00019311250722447982 |

The values were recomputed from `early-0.bin`, `early-1.bin`, and
`early-2.bin` at each packet's `states` range using `qsa_convergence.py`.
Each packet records `return_value=1`, and all three have `E < threshold`.
The step field is zero-based, explaining 19,999 alongside 20,000 completed
iterations for case 0. A prior crossing within the final batch cannot be
located from these packets; the caller checks only after the batch.

This establishes convergence under ModMode's **stored-force numerical test**
for these three returns. It does not independently establish a physically
accurate tyre or a zero residual after reassembling forces at the newly
integrated positions. Documentation should therefore say the automation
advances after its numerical test passes at a batch boundary, while keeping
physical-model validation separate.
