# Bounded native Fy divergence capture

Prepared 2026-11-29 from the retained ModMode `0x1409a3cd0` step entry,
the successfully completed R1 native trajectory capture, and the same-state
comparison in `r1-native-fy-trajectory-parity.md`. This is an **offline
preparation**. No tTool process was attached or UI control used for it.

The existing native replay matches all 28,980 node forces within
`5.30e-8 N` through step 4 but differs by `0.3233 N` after step 32. The first
observed material divergence lies between those saved checkpoints. The new
recorder `tyres/tools/capture_rf2_fy_divergence.py` retains full step-entry
states at ordinals `0,1,4,5,8,16,24,32`: the start and states after steps
1, 4, 5, 8, 16, 24, and 32 of **one** native first-grid Fy test. A later
replay can locate the earliest divergent interval, then motivate a smaller
stage-level capture. These snapshots alone do not identify a force producer.

The host first takes the established idle tTool snapshot and admits only the
exact R1 TGM (SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`),
ModMode executable (SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`),
69 profile nodes, 2 layers and 210 sections. Run Physics, Run Automated and
Iterations Per Frame must all be off before arming. At each selected step
entry, the hook requires the same QSA/controller/thread/state/profile
allocations, nonaxisymmetric flag, fixed-pressure full-state mode, automated
flag on, test ID 3, native step counter and Fy load `40*TotalMass`. It checks
the exact step-function prologue before attaching. It detaches immediately
after the 33rd entry or on an error.

Each packet is capped at 5.3 MB and carries the 0x2a0-byte QSA header,
28,980 state records of 0xb0 bytes, total and ring mass, display counter and
five adaptive scheduler globals. The start packet additionally retains all
69 profile records. The bridge writes eight packets and metadata by temporary
file rename into a fresh directory. The decoder rechecks SHA-256, range
addresses and sizes, profile triples, step/load/control identity and finite
state. The eight raw packets together are about 41 MB. The capture's timing
is instrumented; it is an oracle for selected native states, not proof of an
unchanged uninstrumented runtime.

After the *currently running* QSA/matrix attempt has ended, prepare a fresh
R1-loaded idle tTool instance and use:

```powershell
python tyres/tools/capture_rf2_fy_divergence.py PID tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_DIRECTORY --timeout 7200
```

Wait for `ARMED bounded Fy divergence recorder`, then start Run Automated
through tTool. Never attach this to the current first-grid Fy case after it
has advanced: the missing early states cannot be recovered. The host writes
`observation.json` and `manifest.json` only after all eight packets complete.
If the target never reaches the expected first-grid Fy start, timeout leaves
an incomplete raw directory with no completed observation.

Replay the new start state and compare each captured endpoint in native
order. Once the first divergent interval is known, a separate bounded hook
should record force vectors at the `0ba210` bulk-assembly and `0b82e0`
force-completion barriers, plus adjacent profile edge link/bulk records. The
current recorder does **not** claim stage-force attribution, Fy equilibrium,
My completion or 6×6 matrix parity.
