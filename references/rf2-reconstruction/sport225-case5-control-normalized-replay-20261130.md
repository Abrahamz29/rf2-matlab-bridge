# Sport225 Case 5: normalized cross-run controls through step 112

Date: 2026-11-30. One source replay used the retained current-format,
hash-bound step-32 checkpoint and the already validated native PID-28844
Case-5 packet series. No new tTool run or binary analysis was performed.
The executable and TGM SHA-256 are respectively
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.

The diagnostic `tyres/tools/audit_sport_case5_control_normalization.py`
loads checkpoint payload SHA-256
`26b7206c6134592040b25cb93e4dfd086eae2bdef18055f0afd63cee75b05f30`
under source digest
`ed42544c0510490ac6196659f0a7a01f374f13b6f08e35c0b3a712bfb3d94a7a`.
It changes only the replay's plane offset to the PID-28844 value
`-0.3163563536131832 m` and shifts the global adaptive counter epoch by
`-1000` before step 33. The other captured controls and dynamic state remain
those of the source checkpoint. The output JSON is
`tyres/output/reconstruction/sport225-case5-control-normalization-20261130.json`
(SHA-256 `f8fb1ee2a6ee5c9cf2210d75ec85cd8f12d03c80124e2a7ea977a6a912821202`).
The capture manifest SHA-256 is
`7fd90f4cecc54208a4a17f9c59d0d3ff9aed26fd20c816d0ad6528a26b4f6e0a`.
The retained capture was revalidated with the existing counter-127 packet
validator after the replay. To repeat the calculation with a fresh output
path, run:

```powershell
python -B tyres/tools/audit_sport_case5_control_normalization.py tyres/output/reconstruction/sport225-case5-counter127-native-20261130 tyres/output/reconstruction/sport225-case5-source-counter32-current-20261130 tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm tyres/output/reconstruction/native/rf2_bulk.dll tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --out tyres/output/reconstruction/<fresh-name>.json
```

At step 97 scheduled, source and native offset and global counter are now
**bit-identical**. Position, velocity and current force each agree at
**35,868/35,868 binary64 components**. At step 112 scheduled, both control
values still agree, yet all three fields have **0/35,868** exact components.
The maximum gaps are `2.802779675015188e-9 m`,
`0.00016219058781574702 m/s` and `0.00550010715575322 N` respectively.
Thus these two known cross-run control differences are **insufficient to
explain** the step-112 divergence in this source replay.

Across **every source step 33–112**, the minimum clearance above the native
contact plane is `0.0012322664583888643 m`; no source node contacts it.
The source patch force stays `(0,0)` and automatic width stays disabled.
The shifted counter samples the adaptive mean at steps 35,39,...,111.
This supports the source-path conclusion that the plane-offset difference
does not actuate the recorded interval. It does not prove the unrecorded
native intermediate states are contact-free or identify the first differing
operation. Native packets at steps 98–111 and same-step force/bulk boundaries
remain necessary.
