# Scoped force-phase capture

`tyres/tools/capture_runtime_force_phase.py PID SOURCE.tgm --out NEWDIR --timeout 45` records a single989870 entry/exit epoch pair. Python Frida is absent; the bridge uses the already installed Node Frida17.23.2 binding at `C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js`, without installation. Import and syntax checks passed.

Before attaching it invokes the existing capture() executable-SHA256,69-node source-profile and idle gates. It hooks only the proven executable RVA989870 and accepts only the verified runtime pointer. The first matching call disarms entry capture; exit detaches the interceptor. The Python-admitted timeout is limited to60seconds; the Node bridge enforces it and unloads/detaches the script/session in finally. No target functions are called and no physics fields are written; interceptor instrumentation itself changes target code/timing.

Each callback copies at most1MB: runtime1408bytes, exactly504contact records, the active pointer array, nine prepared material records, the bounded terrain-cache allocation/permutation (offline ceiling512), active terrain descriptors and referenced four-byte vertex colours. No address-space scanning occurs. The callback captures its executing-thread boundary, not an atomic suspension of every target thread.

The gated before.json is saved before attach. Node saves raw buffers and address-range manifests immediately upon each callback, before offline decoding; failed/partial attempts remain inspectable. Existing named-field readers decode patches, friction and thermal inputs. The leave envelope exposes the final active list separately and retains every entry contact record, including records removed during the call. Untouched inactive pool bytes remain in the raw buffer without interpreting their possible uninitialized values.

Files: before.json,989870_enter/leave.bin, matching-ranges.json and decoded.json names (`989870_enter.json`, `989870_leave.json`), plus provenance manifest.json after successful decoding. A decoding failure retains raw evidence and the gated before snapshot. Tests exercise bounded range decoding, malformed budgets and the one-runtime/no-native-call script contract. Native execution is recorded below.

# First native boundary measurement, 2026-11-23

The scoped capture ran successfully against the exact analyzed executable and
R1 source profile. Both raw epochs were persisted; the Node bridge completed
script unload and session detach before returning exit code 0. The Python Frida
module was absent, so the installed Node binding was used without installation.

`r1-native-force-phase-comparison.json` records the raw hashes and compact result.
All 54 entry contacts were replayed. The three accumulated force components,
packed bristle states, anchors, history velocities, float32 microhistory, five
temperatures, thickness, reciprocal thickness, four heat-transfer coefficients,
remaining heat timer and wear grip matched exactly. This validates a complete
prepared contact-force phase, not source-generated collision/thermal inputs or
the whole tyre trajectory. Exit torque also matches exactly after the separately
proven axial normal-torque correction. The complete active list and all indices
match after correcting native inter-contact scratch-state carry: j0 removal reads
the preceding processed contact's j1 local, not current packed j1. Pool493's
j1=1 therefore prevents the former false removal of pool10.

Reproduce offline with `python tyres/tools/compare_native_force_phase.py SOURCE
CAPTURE_DIRECTORY SSE_DLL --out NEW_REPORT.json`. The CLI verifies executable,
TGM and raw-buffer hashes, decodes both raw epochs afresh, and rejects missing
entry records, duplicate records and truncated comparison vectors.


Native successful invocation now validates54 contacts: complete active list/indices, all force and torque components, packed states, anchors, tangent/microhistory, temperatures, thickness, transfer coefficients, timers and wear-grip all exactly match. The original topology discrepancy was a replay bug: j0 removal reads the preceding contact j1 scratch slot, not the current packed j1 bits. Unknown initial scratch is rejected only if read before being established. See r1-native-force-phase-comparison.json and its v4 report hash.
