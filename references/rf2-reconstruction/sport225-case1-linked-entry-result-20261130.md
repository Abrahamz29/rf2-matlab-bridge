# Sport225 Case-0 return and Case-1 first entry

Observed 2026-11-30 in one fresh installed tTool process (ephemeral PID
24888), with exact `pTool/sp1.tgm` (SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`)
and ModMode executable (SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`).
The read-only recorder was armed before `Run Automated`, captured the
successful Case-0 return and the first Case-1 integration entry in the same
invocation, then detached before that integration changed the node state.
The operator stopped the automated run after recorder completion.

The two SHA-256-labelled 2,104,976-byte packets in
`tyres/output/reconstruction/sport225-case1-entry-linked-20261130-1916`
each contain the 0x2a0-byte QSA header, 0x30-byte scheduler globals, and all
11,956 node states (0xb0 bytes each). The manifest binds source, TGM,
compact lookup, generated hook, packet hashes and force-call count. Native
Case 0 completed at local step 19,999, i.e. **20,000 integrations**. The
captured active first-sector forces give a combined convergence error
`0.00014597656711589103 N`, below the
`0.00019311250722447982 N` native-style threshold; the measured return was
successful. Case 1 entered with the carried global scheduler count 20,000,
ramp `0.9035999999999831` and damping `0.9994957649333958`.

The bounded `Convergence Criteria` UI-getter trace has 40 calls by the
Case-0 successful-return packet and 42 by the Case-1 entry. The last two
still see test ID 0 and local step 19,999. There are **zero** observed
axisymmetric `0b7280` force-assembly calls satisfying the recorder's
Case-1 pre-step gate (test ID 1, sentinel step `0xffffffff`, matching QSA
pointer) before its first integration. A call before that sentinel or by
another entrypoint is outside this count. Thus the observed UI getter
activity belongs to the completed Case-0 state; it does not establish a
Case-1 entry force recomputation. The Case-1 first-entry packet itself,
including every current-force component, is the oracle for source candidate
comparison.

Two earlier fresh attempts are retained only as failed diagnostics. The
first (`sport225-case1-entry-20261130-1907`) stopped at a hardcoded
20,000-step gate. The second
(`sport225-case1-entry-diagnostic-20261130-1912`) showed a *successful*
Case-0 return already at local step 17,999, or 18,000 integrations, and
then stopped at the same obsolete gate. Both contain only preflight snapshots,
no Case-1 entry oracle. The revised gate accepts a bounded, measured
successful-return step count and requires exact scheduler carry. The
18,000/20,000 difference is a convergence and invocation-history result;
its cause is not isolated by these packets. A source Case-0 checkpoint from
20,000 steps may only be compared directly with the 20,000-step linked run,
not with the earlier 18,000-step diagnostic.

Sources: local `before.json`, `case0-success.bin/json`,
`case1-entry.bin/-ranges.json`, `observation.json`, and `manifest.json` in
the linked output directory; recorder and decoder
`tyres/tools/capture_rf2_sport_case1_entry.{js,py}`. No external source
was used.
