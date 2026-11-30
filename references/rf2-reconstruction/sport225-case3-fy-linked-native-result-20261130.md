# Sport225 one-point Case 3 successful Fy return

Captured 2026-11-30 from fresh tTool PID 57736 after loading `sp1.tgm` and
starting one automated run. The bounded recorder
`tyres/tools/capture_rf2_sport_case3_success.py` was armed before that run.
Its complete local output is
`tyres/output/reconstruction/sport225-case3-fy-linked-20261130-1955/`.
This is the installed ModMode executable SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and the one-point Sport225 TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The injected script SHA-256 is
`059f61e975df0c53ff0bc056fed77a7c29b43275c4472ab97ed4da7858f2bfc9`.

The selected native `99f260` return had test ID 3, grid index 0 and three
singleton axes. Its 2,142,320-byte packet SHA-256 is
`77be3386030a185e4bf9d02d3a65908336933b88e843d7b9bb8d665321e355b4`.
The ranges contain a 984-byte QSA/matrix header, mass, all 11,956
full-state nodes (2,104,256 bytes), the 35,280-byte profile, the 1,760-byte
lookup record and five scheduler fields. Range coverage and raw SHA were
reopened and checked separately after capture.

Case 3 completed after 12,400 local integration steps; its return recorded
global counter 109,400. The full-vector native-style force error is
0.017985685187355695 N, below the measured completion threshold
0.019311250722447982 N. The decoder rejects a timeout, wrong case,
source/hash/shape mismatch, non-boundary return or above-threshold error.
The observed success is therefore a solved Fy state, not an intermediate
progress snapshot.

This packet supplies the previously missing Case-3 node state for an
independent observer check of the Fy/Fz compliance rows. It does not derive
the Case-3 trajectory from the TGM and does not by itself establish the
complete QSA matrix or final lookup record independently. Reproduction of
the recorder protocol is in
`sport225-case3-fy-return-recorder-20261130.md`.
