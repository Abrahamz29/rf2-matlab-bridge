# Sport225 Case-1 first-entry source comparison

Prepared 2026-11-30. `tyres/tools/compare_sport_case1_entry_candidates.py`
compares the future read-only packet from
`capture_rf2_sport_case1_entry.py` with four independent source candidates
(`entry_recomputes=0..3`). It makes no live attachment and no native parity
claim before that packet exists. The native recorder's bounded `0b7280`
force-call list is the observed call count; the four source candidates are
diagnostics, not substitutes for that observation.

The comparator validates the capture chronology (same-invocation Case-0
success at 20,000 scheduler updates, first Case-1 integration entry), raw
packet SHA-256, installed executable/TGM/compact lookup identity, generated
Frida script hash, saved observation and manifest. `_source_start(0)` loads
the already computed, hash-bound Case-0 source checkpoint. It rebuilds fresh
Case-1 nodes from the exact Sport225 TGM and carries source Case-0 ramp,
damping and scheduler. `_recompute(prepared,count)` makes 0, 1, 2 or 3
pre-integration force passes without running 20,000 Case-0 steps again.

It compares all 11,956 node positions, velocities and masses; each candidate's
current force (+0x00) and plane-contact magnitude (+0x90); active first-98
subsets; and Case-1 header/scheduler controls. It reports exact binary64
word counts, maximum absolute errors and first differing fields. The native
previous-force (+0x98) field is retained in the raw packet but not assigned
an invented independent source value. All four source-start contact arrays
are zero in the current offline smoke check, so the force vectors are the
useful discriminator for the number of recomputes.

An additional one-step source sweep on 2026-11-30 used
`pilot(entry_recomputes=n, steps=1)` for `n=0..3` without a native packet.
All four choices produced the **same** first-step combined force error,
`182.0808957551621 N`; that scalar cannot select the entry history.
Node 0's first integrated position differs between choice 0 and choices
1–3, but is bitwise identical across 1–3. The full force-array SHA-256
differs for every choice (`2efb9869`, `30f6bdd9`, `10376ec9`, `27709b65`
as respective prefixes). Thus the already prepared *pre-integration*
packet's complete current-force field is the discriminating observation;
an endpoint residual or one post-step position would leave ambiguity.

The tool also checks the existing corrected Case-0 completion comparison
`sport225-case0-completed-crossrun-v3-20261130.json` against its source
report/checkpoint and old native packet hashes. That report has non-bitwise
active Case-0 state (maximum 7.638334409421077e-14 m position and
3.0368852321771556e-8 N force gap). The new Case-1 entry comes from a
different fresh process; its own field comparison is authoritative for that
run. A nonexact force candidate alone cannot prove the observed native call
count wrong, because carried damping/history and other unmeasured initial
details may account for differences.

After the first-entry recorder writes `manifest.json`, run:

```powershell
python -B tyres/tools/compare_sport_case1_entry_candidates.py tyres/output/reconstruction/sport225-case1-entry-<run-id> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case1-entry-comparison-<run-id>.json
```

Offline checks: Python compilation and CLI `--help` pass; `_source_start(0)`
loaded the 20,000-step checkpoint, and four recomputes yielded distinct force
digests. Two focused packet-field tests pass. No first-entry native result or
Case-1 trajectory parity is asserted by these checks.
