# QSA scheduler globals and reset boundary

Local static audit, 2026-11-30. Target: retained unpacked ModMode analysis PE
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`, SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
This is the analysis image corresponding to the installed packed executable
SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
GNU Octave 10.1.0 `objdump.exe -d` was streamed through `rg` for all five
process-global addresses across the image, then the owning instruction span
`0x1409a09b0..0x1409a0af8` was disassembled directly. The retained Ghidra
pseudocode is `tyres/output/reconstruction/modmode-runtime/0x14099f260.c`.

| Global address | Observed direct references | Role in `FUN_14099f260` |
|---|---|---|
| `0x144d1bfc8` | read `0x1409a09bc`, write `0x1409a09c4` | Increment global step/sample cadence; residual sampled when low two bits are zero. |
| `0x144d1bfb0` | read `0x1409a0a1f`, write `0x1409a0a49` | Previous residual observation. |
| `0x144d1bfb8` | read `0x1409a0a33`, write `0x1409a0a41` | Observation preceding the previous one. |
| `0x144d1bfc0` | read `0x1409a0a51`, write `0x1409a0af1` | Residual reference for stagnation comparison. |
| `0x144d1bfd0` | read `0x1409a0aa0`, writes `0x1409a0aa8`, `0x1409a0aea` | Stagnation count increment or zeroing after a changed ratio. |

Those are the only direct absolute/RIP-relative references printed by the
full `objdump -d` search for these exact five addresses. The zero write at
`0x1409a0aea` is *inside the every-fourth-step observation path*, taken when
the residual reference is nonpositive or the current/reference ratio is
outside the `(0.995,1.005)` interval. It is not a per-TGM or per-Run reset.
The previous observations are overwritten when a new sample is taken; the
cadence counter increments. The local QSA `step_counter` reset and fresh
structural-state construction near `FUN_1409917e0` do not reset these
process-global addresses. See `qsa-automated-transition-audit.md` for the
five-case transition path.

An independent native observation after a stopped R1 Fy run and same-TGM
reload in PID 37132 confirms cross-reload persistence: QSA step counter
returned to `0xffffffff` and UI run flags to zero, while these globals stayed
at previous means `0.1818491541259149`/`0.1822351517385337`, reference
`0.1822553125534938`, cadence `93600`, stagnation `4`. Thus a TGM reload in
this installed build does not make the adaptive scheduler virgin. The source
code and observation support using a fresh process or an explicit verified
reset for controlled QSA repeats.

This does **not** prove why the historical Sport225 source record 28 differs
from the fresh one-point native rerun. The original record lacks executable
identity and scheduler trace. A prior multi-grid run could carry different
cadence and residual history, but its effect on the final matrix has not been
measured. The disassembly search establishes direct references in decoded
instructions; it cannot exclude indirect aliasing, noncode data writes, or
unseen loader behavior. The native reload observation covers one reload, not
all possible UI reset sequences.
