# R1 first-Fy anchor-angle boundary parity

Measured 2026-11-30 in a third independently checked virgin R1 tTool run.
The installed ModMode EXE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The bounded raw capture is ignored locally at
`tyres/output/reconstruction/r1-native-fy-anchor-angles-20261130/`.
Its `manifest.json`, `observation.json`, and `trace.json` SHA-256 values are
`fa9d9e5c4aab51f06cdee448216252c8932731ca45ec0727fd47c130a7fca916`,
`5aff9b864abbe4b8b8d39bd9218ab164f9c2509a089e6d98cdca914422f6669d`,
and `74bf9c955190a7dcb1e9cf827debac13ca57f469754f422408559ea83b6ec670`.
The exact callsite and source gates are in
`r1-fy-native-anchor-angle-capture-plan-20261130.md`.

The recorder observed 840 register events in the first Fy force invocation:
420 at callsite 0 (210 sine/cosine pairs), zero at site 1, and 420 at site 2.
Only site 0 has the full ordered input sequence
`(section * 2π) / 210` for sections 0 through 209. Its 420 native output
doubles match Python `math.sin/cos` in **414/420** positions. The remaining
six are one binary64 ULP apart:

| Section | Function | Native | Python |
| ---: | --- | ---: | ---: |
| 25 | sine | 0.6801727377709195 | 0.6801727377709194 |
| 30 | cosine | 0.6234898018587337 | 0.6234898018587336 |
| 83 | sine | 0.6117242991150064 | 0.6117242991150063 |
| 95 | sine | 0.29475517441090415 | 0.2947551744109042 |
| 140 | sine | -0.8660254037844384 | -0.8660254037844385 |
| 175 | cosine | 0.4999999999999993 | 0.49999999999999933 |

Those six sections are exactly the sections of the 24 first-step anchor-force
differences. The reproducible diagnostic
`tyres/tools/audit_fy_native_anchor_angles.py` validates the raw trace hash,
saved observation, source/TGM identities, full 210-pair sequence and profile
identity before substituting the captured pairs **only** inside the first-Fy
post-bulk-to-final force replay. Against the independently recorded stage
capture (manifest SHA-256
`9fef65789a21b62e894e5464d3bbab440ca4ea7d0ba601bcde2495cff38ccda2`),
the unchanged Python trigonometry gives 86,916/86,940 exact final force
components and maximum `2.3592242825998255e-8 N`; the captured native pairs
give **86,940/86,940 binary64-equal components, maximum and RMS zero**.

Using that corrected first-step force and the separately established native
integrator order gives **86,940/86,940 bitwise equal force, velocity and
position components** against the independent virgin `after1` packet
(trajectory manifest SHA-256
`706d440d6b8fef6bca4a12bec9f11be9ec587bea0a16b3e5e5d6876b654c456f`).
The step duration is `9.495588921914063e-7 s`. This directly attributes the
first observed force seed to the six native/host trig roundings at the profile
anchors for this R1 source and executable.

Reproduce locally with:

```powershell
python tyres/tools/audit_fy_native_anchor_angles.py tyres/output/reconstruction/r1-native-fy-bulk-seed-20261130 tyres/output/reconstruction/r1-native-fy-anchor-angles-20261130 --virgin tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130
```

The captured 210 pairs are **measured inputs**, not an independently
implemented replacement for the native CRT sine/cosine functions. The native
site-2 sequence has not been attributed to a specific force term. This audit
proves one first-Fy-step boundary with captured state; it does not establish
later trajectory parity, Fy convergence, a completed compliance matrix, a
new runtime lookup or physical tyre-force accuracy.
