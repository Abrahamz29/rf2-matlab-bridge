# Fresh Sport225 one-point matrix repeat

Prepared 2026-11-30 from local Sport225 TGM, native case-4 packet, scheduler
snapshot and exact installed ModMode executable. This protocol measures
repeatability of the **same diagnostic point** before attributing its
difference from historical source lookup record 28. The protocol was later
executed in a fresh process; the result is recorded in
`sport225-fresh-matrix-repeat-result-20261130.md`.

## Native start and gates

1. Use a newly started ModMode process from the installed Steam rFactor 2
   root, executable `Bin64/rFactor2 Mod Mode.exe` with `+tTool +multiple
   +trace=2`. Require installed executable SHA-256
   `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
   A TGM reload in an old process is insufficient: a native R1 reload left
   process-global adaptive scheduler values unchanged; see
   `qsa-scheduler-global-reset-xrefs-20261130.md`.
2. Load only installed `pTool/sp1.tgm`, byte-identical to
   `tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm`
   (SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`).
   Its only QSA axes are 234,100 Pa gauge, 353.15 K, and zero squared
   rotation; its selected legacy record is original Sport225 record 28.
3. Before running physics, use a read-only snapshot to require 49 nodes ×
   two layers × 122 sections, 11,956 states, total mass
   11.311250722447982 kg, `step_counter=0xffffffff`, zero UI run flags and
   stable zero adaptive history at both snapshot reads. The dedicated
   `capture_rf2_sport_qsa_matrix_probe.py` enforces these, the source/TGM
   hashes, exact compact loaded lookup bytes and one-point live axes before
   printing `ARMED`.
4. Arm that recorder against the verified fresh PID with a **new** ignored
   output directory, for example:

   ```powershell
   python tyres/tools/capture_rf2_sport_qsa_matrix_probe.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-onepoint-native-matrix-repeat-<run-id> --timeout 900
   ```

5. Start `Run Automated` in that exact tTool window only after `ARMED`.
   Require a completed native case-4 packet at grid index zero, pressure
   335,425 Pa absolute, 353.15 K and zero rotation; stop the automated UI
   after packet capture. A timeout, missing case or changed hash is an
   invalid repeat, not a force/matrix result.

## Comparison and interpretation

Run the existing inverse audit on the new packet, then compare exact inputs,
virgin before-snapshots, 36 compliance values, twelve saved inverse values,
24 lookup header doubles, 196 per-node lookup doubles and raw lookup record:

```powershell
python tyres/tools/audit_native_qsa_matrix.py tyres/output/reconstruction/sport225-onepoint-native-matrix-repeat-<run-id>
python tyres/tools/compare_native_qsa_captures.py tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130 tyres/output/reconstruction/sport225-onepoint-native-matrix-repeat-<run-id>
```

The comparator rejects mismatched executable/TGM/loaded compact record
hashes, grid condition, dimensions, nonvirgin scheduler snapshots and the
same PID. It reports exact-equality flags, changed counts and maximum
absolute differences for each output group. The first packet's raw SHA-256
is `b3166b7d90ebfd4e591bb083e549a3370543ce7a3c4af02dfad82f544a61e821`.

If all numeric outputs match bitwise across fresh processes, the current
one-point path is repeatable under these controls. The old source mismatch
then needs a separate original-grid run or historical executable comparison;
it cannot be assigned to random repeat noise. If they differ, quantify the
new run-to-run spread against the source-vs-rerun differences, especially
K[2] (63,003) and K[10] (3,763), before invoking any historical cause.
Equal matrices with different per-node values would isolate a later or
non-matrix path. None of these outcomes alone proves physical force accuracy
or identifies the source record's original solver history.

## Executed repeat

The second native case-4 packet was captured in fresh PID 29532 at
`tyres/output/reconstruction/sport225-onepoint-native-matrix-repeat-20261130/`.
The independent inverse audit succeeded and the comparator accepted virgin
snapshots from PIDs 52016 and 29532. All 36 matrix values, 12 inverse fields,
24 header values, 196 per-node values and the full compact record match
bitwise. The raw packet hashes differ because the packet also includes live
process state and addresses. See the result note for exact hashes and limits.
