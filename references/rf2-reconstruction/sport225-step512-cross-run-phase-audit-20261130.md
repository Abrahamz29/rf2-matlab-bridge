# Sport225 case 5: phase-aligned step-512 cross-run audit

Checked 2026-11-30 against the retained native PID-30684 rotation-refresh
capture (`sport225-step512-rotation-20261130-30684/`, manifest SHA-256
`3d4826095182f4eefa8333a6cce4b7d5ab59fc7f5119c8532ae029b7a9f2b91e`)
and the new PID-32156 midpoint capture
(`sport225-case5-midpoints-20261130-pid32156/`, manifest SHA-256
`a600c316c2f72b135e6583858bb6e836e74e69439f7e012ff6b60015ecd27d0a`).
Both captures are from the same installed executable and Sport225 one-point
TGM, but separate processes. Their packet hashes are checked by the capture
validators.

The older `pre.bin` is at entry to `FUN_1400ba210` during solver **step 512**,
after the old current force was copied to previous force and the new current
force was cleared. Its `post.bin` is at return from that *bulk-force* call,
before pressure, anchors, plane force and step-512 integration. Therefore
neither packet is a post-integration counter-512 state. The newer
`counter511_scheduled.bin` is the state entering step 512; the newer
`counter512_exit.bin` is after that step's full integration. The older packets
store the 0x2a0-byte header followed by 11,956 0xb0-byte node records;
the newer packets additionally store 0x30 scheduler bytes between header
and nodes. The node-record offsets used here are current force `+0x00`,
velocity `+0x18`, position `+0x30`, previous force `+0x98`.

| Phase-aligned comparison | Bitwise equal binary64 components |
| --- | ---: |
| Old `pre` position vs new `counter511_scheduled` position | 35,868/35,868 |
| Old `pre` velocity vs new `counter511_scheduled` velocity | 35,868/35,868 |
| Old `post` position and velocity vs new `counter511_scheduled` | 35,868/35,868 each |
| Old `pre` previous force vs new `counter511_scheduled` current force | 35,868/35,868 |
| Old `pre` previous force vs new `counter512_exit` previous force | 35,868/35,868 |

The two native runs thus have the same node position, velocity and carried
force at the step-512 entry, bit for bit. Comparing the old `pre` position
with new `counter512_exit` position instead yields a maximum difference of
`3.6113735351062104e-6` m; that is the movement over step 512, not a
cross-run trajectory difference. Old `post` current force is only the bulk
contribution, so its maximum `114.61161649515519` N difference from the
new full counter-512 exit force is not a force-operator discrepancy.

The original source-to-old-native counter-512 report compared the source
**post-integration** state with this native **pre-integration/post-bulk**
packet. Its `3.6171793462158597e-6` m position and
`0.02720325694020942` m/s velocity differences therefore conflate one
step of legitimate motion with source error. Its previous-force comparison
is aligned to the carried step-511 force, but is cross-run and does not
locate an operation. The new same-invocation midpoint comparison instead
matches every selected node vector and scheduler value through counter 64;
at counter 128 it first observes a mismatch, restricting the first source
divergence to steps 65–128. At counter 512 in that aligned comparison, the
maximum source/native position, velocity and current-force differences are
`7.102940194347873e-9` m, `0.00017095561220553668` m/s, and
`0.0041530687790318765` N. See
`sport225-case5-midpoint-native-comparison-20261130.md` for the selected
counter result. Neither comparison identifies the exact first divergent
step or its cause; the stored cell rotations between selected counters were
not captured.
