# Sport225 Case-1 source replay of first UI force refresh (2026-11-30)

This replay uses historical source display counter 19. A matching
20,000-step native capture subsequently measured Case-1 entry counter 22.
Both first display updates are non-expanding, so the force-only replay result
is unaffected; see
`sport225-case0-success-display-counter-source-fix-20261130.md`.

## Inputs and source path

The immutable native same-run first-display packet is
`tyres/output/reconstruction/sport225-case1-first-display-20261130-run1/`
(manifest SHA-256
`91820642254a3eea5b17edf70e2340d73372162ca39f6e7cc48ff09bc72fc44f`).
It records 1,000 completed Case-1 integrations with the 49-node, 122-section
Sport225 TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The native exit-to-scheduled interval has two new tTool Convergence Criteria
getter entries and changes exactly 294 active/adjacent stored-force triples,
with no position or velocity changes.

The independent source state immediately after step 1,000 and its modeled
scheduler is
`tyres/output/reconstruction/sport225-case1-source-boundary1000-20261130/`
(manifest SHA-256
`e11bb99c39473d1359b6bf4a36a710e08931456fd9d10ca4c8e7babbd2c23421`).
At this phase all 11,956 source positions and stored forces are bit-identical
to the native integration exit; three velocities differ by at most
`2.7755575615628914e-17 m/s`. The source's display update increments its
counter from 19 to 20 without expanding or changing state.

Installed-build static control flow in the local retained
`tyres/output/reconstruction/modmode-runtime/0x1407e7a50.c` and
`0x1409a44c0.asm` shows that the UI getter requests a force recalculation
through the axisymmetric assembler `0xb7280` with rotation refresh disabled.
The measured native recorder did not bracket that inter-call assembler, so
the exact native per-getter write remains to be captured. The diagnostic
`tyres/tools/replay_sport_case1_getter1000.py` reconstructs the prepared
static inputs from the TGM and binds the source checkpoint by hashes. It
calls the existing `assemble_axisymmetric` twice at fixed positions and
velocities, with `refresh_rotations=False`, carrying forces, contact
magnitudes, feedback and bulk records from one call to the next. No parameter
was fitted and no integration step was added.

## Result

| Source recomputes | Compared with native scheduled forces | Maximum absolute component error | Active force error |
| ---: | --- | ---: | ---: |
| 0 | 294 differing force triples | 1213.5311802510405 N | 14.727075733681735 N |
| 1 | 196 differing adjacent-sector triples; all 98 active triples bit-identical | 606.7655901255202 N | 14.714405615580906 N |
| 2 | **11,956/11,956 force triples bit-identical** | **0 N** | **14.714405615580906 N** |

The two-call source result matches the native scheduled packet's force
vector exactly, including all inactive rows. This independently explains the
force-only numeric transition without tuning. One call overwrites the active
sector and changes the adjacent sectors; the second call carries that result
through the same neighbor accumulation. The native getter chronology contains
two entries, consistent with this two-call replay. It is still an inference
that each getter made one of those two writes until a native call bracket
records both assembler invocations and their intermediate force vectors.

The ignored diagnostic report is
`tyres/output/reconstruction/sport225-case1-getter1000-source-replay-20261130.json`
(SHA-256
`c1877c11ed2b51f4adbb0f5b34319be2f958fe624ad7493a431cc63abf87dd78`).
The diagnostic passed Python syntax and full execution. It revalidates the
native and source manifests before comparison. This result proves the
step-1,000 force-refresh translation for this one condition; it does not
establish that every later getter behaves identically or that the full
Case-1 convergence trajectory matches.

Reproduce without a new native run:

```powershell
python -B tyres/tools/replay_sport_case1_getter1000.py tyres/output/reconstruction/sport225-case1-first-display-20261130-run1 tyres/output/reconstruction/sport225-case1-source-boundary1000-20261130 --out tyres/output/reconstruction/sport225-case1-getter1000-source-replay-20261130.json
```
