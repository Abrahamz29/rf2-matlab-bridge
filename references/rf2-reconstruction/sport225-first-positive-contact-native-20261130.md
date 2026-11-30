# Sport225: first positive contact in one native solver step

Observed 2026-11-30 from the bounded native capture at
`tyres/output/reconstruction/sport225-first-contact-20261130-56536`.
The source ModMode executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the prepared one-point Sport225 TGM SHA-256 is
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The manifest SHA-256 is
`fd1ca0fbfcc1f79f1cbd0fbb4d37e544697d3bc49e8b572c75041417e6ebdbc3`.
The run used `--max-steps 5000`, and automated execution was stopped after
capture. The earlier PID 50828 trial used a 100-step scan bound and
produced no successful packet; it is diagnostic only.

`audit_sport_first_contact_step.py` verified the manifest and SHA-256 of
each raw packet, allocation and thread consistency, all 11,956 node
records at each phase, and the captured trigger. The recorder selected
step 538 after scanning 539 force-exit states. The four retained phase
packets are `force_entry`, `post_bulk`, `force_exit`, and `step_exit`.
Earlier steps were scanned for a positive node `+0x90` scalar but their
full state packets were not retained, so the first-positive claim relies
on the recorder's bounded scan and native trigger logic.

At this step the common controls were 335425 Pa absolute, 353.15 K,
zero rotation, plane normal `(0, 1, 0)`, and plane height
`-0.3163563045299788 m`. The global scheduler counter decoded as
123338 in all four packets, consistent with the previous first-step
counter 122800 plus 538. Contact `+0x90` was positive on zero nodes at
`force_entry` and `post_bulk`, then one node at `force_exit` and
`step_exit`. That node was index 73: sector 0, outer layer 1, profile
node 24. Its penetration was `1.7575401063951723e-6 m` and its
profile plane stiffness was `54047.52132261694`. Their product equals
the native `+0x90` scalar `0.09499068637574752` bit for bit. The
native producer is the plane-contact loop in retained Ghidra
`0x1400b82e0.c`, which writes `+0x90` from positive penetration and
profile stiffness.

All 11,956 positions and velocities remained unchanged between
`force_entry`, `post_bulk`, and `force_exit`. All 11,956 node force
triples changed from entry to post-bulk (maximum component difference
118.61125937753974 N) and again from post-bulk to force-exit
(118.6157133875776 N). These are differences in internal node forces,
not an aggregate road force. At `step_exit`, all node velocities and
positions had changed relative to `force_exit` (largest component
differences 0.01998556079157532 m/s and 3.6176995846792792e-6 m),
while all node force triples and the contact scalar were unchanged.
Thus `force_exit` is before caller integration and `step_exit` is after
it, as also indicated by retained `0x1409a3cd0.c`.

Reproduce the audit without starting tTool:

```powershell
python tyres/tools/audit_sport_first_contact_step.py tyres/output/reconstruction/sport225-first-contact-20261130-56536 --out tyres/output/reconstruction/sport225-first-contact-20261130-56536/audit-fresh.json
```

The checked audit report is `audit.json` in that folder (SHA-256
`340eb707d5756afba728ae22a13b91619479b4294d23d03677a66c5296e0ef74`).
This single selected step establishes where contact first activates and
which state changes occur at the captured boundaries. It does not
reconstruct the preceding trajectory, the remaining convergence steps,
or the full force equation from source parameters.
