# Linked sector/contact/gas phase audit

Read-only analysis2026-11-29 of `tyres/output/reconstruction/r1-native-linked-phases-20261129`. All14raw hashes, exact executable/TGM/runtime identity, named1173-byte layouts, single thread and nested phase sequence were checked using the existing capture validator. No new attach or raw-file changes occurred.

The same invocation establishes these boundaries:

| Transition | Observed persistent result |
|---|---|
| Sector enter-to-leave | GasT increases3.673221726785414e-10K. Sector3 weighted temperature changes1.8552270830696216e-9; its stored heat is cleared (delta-7.548490180511812e-12). |
| Sector leave-to-contact enter | All1173captured bytes identical. |
| Contact enter-to-leave | All1173captured bytes identical; patch/normal load diagnostics remain0. |
| Contact leave-to-gas enter | All1173captured bytes identical. |
| Gas enter-to-leave | Volume delta-2.3712629082517367e-13m³, temperature delta1.1661995813483372e-9K, absolute pressure delta3.7504942156374454e-6Pa. Molar amount unchanged. |
| Gas leave-to-coupling enter | All1173captured bytes identical. |
| Coupling enter-to-leave | Tiny sector58heat additions are observed; thus a final caller snapshot's sector heat must not be substituted for the earlier sector-exit value. |

Before.json records zero active contacts at its idle gate. The barrier ranges do not contain the active-list count or contact records. Unchanged force/diagnostic fields therefore do not independently prove that the actual contact loop had zero records, nor validate all internal contact updates.

## Replay admission

The source thermal couplings and wear producers remain available, but this capture cannot independently replay the sector update: neither the648thermal state grid nor selected ten-cell depths/thickness/transfer/timer/history inputs were collected. Thermal/wear flags13d0/13d1, phase3f8, explicit sector argument, Cp/factor1268, radius718, emissivity1250 and historyb58/b60 also lie outside these ranges. A changed sector record identifies an effect, not a replacement for the missing dynamic thermal inputs.

Gas entry/exit does contain V,n,T,P, stored carcass temperature and normal-load diagnostics. Caller-enter omega provides the old squared angular speed retained by9ac770 for gas/sector calculations; current gas-entry omega is not automatically the same argument. Independent numerical gas replay still needs thermal_enabled, prepared Cp axis/values/boundary policy, gas factor1268 and the admitted volume lookup. Source-generated equivalents can replace constants after their producer/identity checks, but the current barrier cannot verify those omitted prepared values. Actual call arguments, including dt, were not captured; controller dt is metadata.

Do not fill these gaps with old snapshots from another process/runtime or earlier state. A follow-up recorder could add named constant blocks plus selected thermal-state dependencies at sector entry and gas lookup metadata at gas entry. This note requests no new instrumentation; the current result is a validated phase-order/state-delta audit, not an additional source-model parity claim.

Reproduce: `python tyres/tools/audit_linked_thermal_gas.py CAPTURE_DIRECTORY --out NEW_REPORT.json`. Compact hashes, missing-input lists and exact deltas: `r1-linked-thermal-gas-audit.json`.
