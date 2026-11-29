# Minimal linked gas/coupling replay input extension

2026-11-29. Prepared, not live-executed by this agent. Existing source/profile
gated linked runner now accepts `--replay-inputs`. The default recorder remains
unchanged. Separate `capture_runtime_replay_inputs.js` is appended only for this
option; `rf2_linked_replay_schema.py` decodes and validates the additional bytes.

Five additional bounded snapshots occur at gas enter/leave, coupling enter/leave
and frame enter. They supplement the existing14 persistent barriers:

- Gas: runtime1268, thermal flag13d0, Cp axis descriptor1270 (16byte records and
  four float boundary policy), Cp value vector1298; volume axes1130/1158/1180,
  seven-node count11a8 and52float table pointer11b0. Counts/capacities are bounded
  to4096 and fullgrid at most4096; no whole heap or image dump. Gas state12b0..
  and caller-entry angular velocity already exist in the base barriers.
- Coupling: body pointer taken directly from native988a30 argument3 (R8), never
  guessed from a runtime offset. Null is explicit. Nonnull reads only body
  force/velocity/position, orientation, omega and torque. Runtime1050 supplies
  twelve floats,1370 supplies six stiffness and six damping doubles,1408 prior
  and resulting damping power. Ring state and eight sector58 are already present.
- Frame: external acceleration pointer from provenRBP+7f, exactly24bytes.
- Actual dt: nativeab3790 stack spill atab37fe, same thread/runtime+e10 and
  inside frame. Caller passes unchanged XMM11 to the involved integration calls.

The bridge checks extra snapshot ordering and identities and stores exclusive
atomic raw/range files; successful manifest includes their hashes and decoded
inputs. Gas prepared tables must be unchanged across gas entry/leave. Coupling
body identity and coefficients must stay unchanged; body state is allowed to
change. Actual dt must match the gated controller. Only exact named vectors are
followed. Max extra snapshot1MB (actualR1 volume table about12.5KB).

```
python tyres/tools/capture_runtime_linked_phases.py PID TYRE.tgm --out FRESH_DIRECTORY --timeout 60 --replay-inputs
```

Seven targeted schema/host/order tests pass, including changed prepared-table
and actual-dt rejection. This is a reviewable runner, not a native parity result.
General-angle CRT trig and gas power remain subject to existing module limits.
