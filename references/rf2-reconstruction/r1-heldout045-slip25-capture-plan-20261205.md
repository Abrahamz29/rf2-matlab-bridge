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
