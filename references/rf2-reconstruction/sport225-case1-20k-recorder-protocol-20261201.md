# Sport225 Case-1 20,000-step native checkpoint protocol

Prepared 2026-12-01; no new native run has been made with this plan. The
existing 4,000-step native capture is
`tyres/output/reconstruction/sport225-case1-intermediate-display-20261201-run2/`.
It establishes the matched branch's Case-0 success after 20,000 steps, 40
getter calls and display counter 20; the Case-1 entry follows two more
Case-0 getter calls and has display counter 22. Its scheduled 2,000- and
4,000-step packets have the getter/display counts used to check this plan.

`tyres/tools/capture_rf2_sport_case1_20k.py` uses the pinned Sport225 TGM and
installed ModMode executable identity. It reuses the bounded intermediate
Frida hook/bridge with a second explicit counter plan: exit and following
scheduled packets at local Case-1 counters 1,999, 3,999, 9,999, 17,999,
19,998 and 19,999. Each packet includes all 11,956 node states, QSA header,
controller display counter, getter count and scheduler globals. Case-0 success
and Case-1 entry packets keep allocation and thread provenance. It detaches
before integration 20,001. It rejects a run that does not take the matched
20,000-step Case-0 and counter-22 Case-1 branch; raw rejected packets must
not be treated as a 20k oracle.

Launch only on a fresh idle tTool instance after loading `sp1.tgm`:

```powershell
python tyres/tools/capture_rf2_sport_case1_20k.py <fresh-PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/<fresh-output> --timeout 7200
```

Wait for `ARMED Sport Case-1 intermediate recorder`, then start one automated
run. After the recorder exits successfully, stop Run Automated and close only
that owned tTool process. The validator checks packet hashes, phase order,
thread and allocation identity, the 20k Case-0 branch, two post-success
getters, displayed tick phase, 82 cumulative getter calls, scheduler counters,
and the three selected display expansions at local steps 2,000, 10,000 and
18,000. The resulting 20k packet must then be compared with the source
checkpoint; successful capture alone does not establish parity.

This protocol uses local retained native packets, source code and installed
binary identity only. No external source was used.
