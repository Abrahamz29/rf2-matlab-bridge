# Sport225 Patch first integration tail: prediction only (2026-11-30)

The native first-step capture `tyres/output/reconstruction/sport225-patch-step-20261130-41896/` ends at `FUN_1400b82e0` force return, **before** `FUN_1409a3cd0` updates velocity and position. Its four verified phase packets establish bitwise source/native parity for all 35,868 force components at post-bulk and force exit (`sport225-patch-first-force-parity-20261130.md`). The installed executable SHA-256 is `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`; the Sport225 one-point TGM SHA-256 is `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.

`tyres/tools/predict_sport_patch_first_drift.py` checks the native step-entry/force-entry force-history copy (`node+0x98`), unchanged positions/velocities across force assembly, the wrapped QSA step counter and force-exit ramp. It then calls the existing `qsa_relaxation.relaxation_step` with the **native force-exit force vector** and native entry positions, velocities, masses, step factor, time scale, ramp and damping. It applies `update_plane_load_control` from the native contact-load sum. This isolates integration arithmetic; it does not regenerate or infer the force vector in this script.

The source prediction is: `dt = 1.1119519548956042e-06 s`, ramp `0.9053999999999829`, damping `0.9994`, maximum node displacement `1.871776238156929e-07 m`, maximum node speed `0.16833247423895092 m/s`, plane `-0.3163563045299788 m`, contact-load sum `0 N`. Packed next position/velocity triples (573,888 bytes) have SHA-256 `6b06fe61a5487766bad7308662f27243a659da05d38c505bf884d308570c8ad1`. The output report `first-drift-prediction.json` in the capture directory has SHA-256 `d24b5ae850da85d58ed5f5c69262708474674db64e03dfd39dc66f1cca5efbcf`.

Reproduce with a fresh output path:

```powershell
python tyres/tools/predict_sport_patch_first_drift.py tyres/output/reconstruction/sport225-patch-step-20261130-41896 --out tyres/output/reconstruction/sport225-patch-step-20261130-41896/first-drift-prediction-repeat.json
```

The real-packet CLI succeeded; Python syntax and `git diff --check` passed. **There is no native `FUN_1409a3cd0` return/after-drift packet here, so no native integration parity is claimed.** The next numerical oracle needs all 11,956 post-drift positions/velocities, QSA ramp/damping/plane and step counter, node previous-force/contact-load fields, and same-call thread/test/allocation guards. A later first-positive-contact force call is separately needed to exercise the active plane-penalty branch; the captured first call has zero contact loads.
