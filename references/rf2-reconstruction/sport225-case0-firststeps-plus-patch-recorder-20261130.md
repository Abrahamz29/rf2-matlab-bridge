# Sport225 case-0 first steps in the combined native recorder

Prepared 2026-11-30, without native attachment or UI control. The new
`tyres/tools/capture_rf2_sport_combined_firststeps.py` combines the first
axisymmetric case-0 steps with the previously prepared successful structural
IDs 0–2, case-5 scheduler boundaries and case-5 successful full state in
**one** Frida session. Arm only this runner in a fresh idle Sport225 one-point
tTool instance; do not attach the older combined or standalone recorders
concurrently. It requires the exact TGM and executable hashes already gated
by `capture_rf2_sport_patch_combined_early.py`.

The retained ModMode disassembly
`tyres/output/reconstruction/modmode-runtime/0x14099f260.asm`
(analysis PE SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`)
shows at `0x1409a093f..0950` a 1,000-step block when `QSA+0x00` is nonzero.
At `0x1409a09b0..09bc`, the caller loads the mode byte as `EDX`, calls
`0x1409a3cd0`, then increments process-global counter
`0x144d1bfc8` at `0x1409a09bc..09c4`. A sample occurs only when the low
two counter bits are zero (`09ca..09cc`). The first virgin case-0 sample
therefore follows its fourth integration, counter 3.

The new recorder retains these five boundaries, all on one selected
`0x14099f260(QSA,0)` caller thread and one node/profile allocation:

| Phase | QSA step counter | Global scheduler counter | Epoch |
| --- | ---: | ---: | --- |
| `case0_start` | `UINT32_MAX` | 0 | Before first `9a3cd0` call |
| `case0_counter0_exit` | 0 | 0 | At first `9a3cd0` return, before global increment |
| `case0_counter0_scheduled` | 0 | 1 | On entry to next integration, after outer scheduler |
| `case0_counter3_exit` | 3 | 3 | At fourth `9a3cd0` return, before sample |
| `case0_counter3_scheduled` | 3 | 4 | On entry to next integration, after first sample |

Each packet has `qsa_header` (0x2a0 bytes), `scheduler_globals` (0x30
bytes) and all `49*2*122=11,956` node records at 0xb0 bytes each. The
axisymmetric force/integration path updates its active sector and copies
neighbor sections; retaining the **entire** vector permits a direct
comparison of those effects and confirms that the scheduler changes no
node records between exit and the next entry. The validator checks the
ordered phase list, counters, code and QSA identity, state/profile pointer
stability, packet SHA-256 and bytewise state identity across each
exit/scheduler pair. It also retains the earlier successful ID 0–2 and
case-5 packets. Case-0 step thread is tied to successful case-0 return;
the existing recorder reports the separate case-5 thread relation without
assuming equality.

Trigger, after loading the exact one-point Sport225 TGM and before clicking
`Run Automated`:

```powershell
python tyres/tools/capture_rf2_sport_combined_firststeps.py PID tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-firststeps-UNIQUE --timeout 7200
```

The runner prints an ARMED signal, then waits for the UI action. It detaches
after the successful case-5 packet or on error/timeout. No native parity is
claimed before that run. A source predictor for the same first four steps
is being prepared separately and must be compared only after the packet
identity checks pass.

Local sources used: the retained ASM, the existing Sport225 combined
recorder/validator, `tyres/reconstruction/qsa_axisymmetric.py`, and the
Sport225 one-point TGM fixture. No external source was used.
