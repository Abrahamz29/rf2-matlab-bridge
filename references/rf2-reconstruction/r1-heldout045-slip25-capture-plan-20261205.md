# Prospective R1 heldout: 45 mm, 25% slip, 16 steps

Frozen source prediction: `tyres/output/reconstruction/r1-heldout045-slip25-source-prediction-20261205-frozen-v2.json`, SHA-256 `fd8f8d23af95b3dcb91e9e71b451c3be4a86e281b1e0498d782e264c4edab230`. It precedes the native target run, uses the original R1 setup only for declared static reader inputs, records all **97** loaded local Python modules and their hashes, and binds `compare_r1_heldout16.py` by hash. No target native output has been read. The Source predicts contact and positive wear in steps 5–16 (12/16), with first force `(0, 2407.8184277713235, -264.3658837613719)` N and last `(-0.3913516319831312, 2178.0479802658147, -1967.7512685166048)` N under a prescribed straight hub. This is a new operating point; the earlier 0%-slip repaired recheck is post-capture analysis, not a heldout success.

Native protocol after Case7 releases its process: start a fresh owned idle tTool, load `pTool/sp1.tgm`, keep physics off, arm the existing signature-gated recorder with a **fresh output directory**:

```powershell
python tyres/tools/capture_r1_linked_16.py PID "C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm" "C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1.tgm" --out tyres/output/reconstruction/r1-heldout045-slip25-native16-20261205-run1 --timeout 600
```

Only after all five observers report ARMED, load `pTool/r1.tgm`. Set deflection `0.045000 m`, longitudinal velocity `20.00 m/s`, slip ratio `25.000%`, gauge pressure `150 kPa`, gas `25°C`, Free Rolling off, Thermodynamics/Wear/Rigid Ring on, and verify rotation `25.00 m/s` or `76.923... rad/s` from `20*(1+0.25)/0.325`. Run Physics. Recorder stops after exactly 16 complete steps regardless of wear and bounds scratch reads. Save UI readback with the capture; stop the owned process after terminal result. The tire input file must stay unchanged.

Then compare with the frozen source version (the comparator verifies all 97 source hashes, their aggregate digest, its own hash, initial setup manifest, TGM identity, the 16-step bound, and cache `dd2` in addition to forces, pool, thermal, gas and ring):

```powershell
python tyres/tools/compare_r1_heldout16.py tyres/output/reconstruction/r1-heldout045-slip25-source-prediction-20261205-frozen-v2.json tyres/output/reconstruction/r1-heldout045-slip25-native16-20261205-run1 --out tyres/output/reconstruction/r1-heldout045-slip25-source-vs-native16-20261205-run1.json
```

The current comparator uses observed native hub poses only as prescribed external motion in the comparison. The frozen report retains the independently calculated straight-hub prediction. Any mismatch must first be separated into external hub motion, initial fixture controls, collision/force state, and cache before changing the model.

## Native result, 2026-12-05

The fresh owned native run completed exactly 16 steps in `r1-heldout045-slip25-native16-20261205-run1`; the UI read back 45 mm, 20 m/s, 25% slip, 150 kPa, 25°C, and the intended physics flags. The hash-bound predeclared comparison report `r1-heldout045-slip25-source-vs-native16-20261205-run1.json` reports **16/16 physically exact steps**, including force, torque, contact pool and active list, cache payload/permutation/active count, left and right thermal regions, four gas scalars and ring state. The prediction file and its 97 loaded source modules remained frozen for this comparison.

The prerecorded straight-hub forces also agree numerically with the replay using the observed native hub poses: the largest absolute component difference over all 16 steps is `1.0459189070388675e-11 N` (step 13). This is a separate comparison of two prescribed motion inputs; bitwise native parity is claimed for the comparator replay with the observed hub boundary. The R1 initial fixture still contains declared retained reader values and administrative pointer/counter bindings, so the heldout validates runtime evolution from that fixture rather than a fully independent native-free TGM reader.

Before subsequent source changes, the 97 files, the comparator and the prediction were archived byte for byte as `tyres/output/reconstruction/r1-heldout045-slip25-frozen-v2-sources-20261205.zip` (SHA-256 `2433be0271be3226c92f5f883d7a94e505dc5038984fd7bd4413ff0aa74b3f7f`). The ZIP was read back and checked against the manifest. Later engine regressions have their own source manifests and do not replace this prospective record.
