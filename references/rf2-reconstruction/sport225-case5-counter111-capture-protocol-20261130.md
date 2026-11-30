# Sport225 Case 5: steps 98–107 bracketing protocol

Prepared 2026-11-30 from the validated same-invocation Case-5 recording and
conditional source replay in
`sport225-case5-counter127-conditional-parity-20261130.md`. The source is
bitwise exact at step 97 and differs at selected step 112, including the
previous-force field. The pre-run hypothesis placed the first difference
in steps 98–111, conditional on the separately recorded cross-run plane-offset
and absolute scheduler-counter differences. The completed native run below
locates it after the step-99 integration, across the batch boundary.

Later offline control normalization ruled out those two known differences as
the cause, and the step-112 adaptive history contains a different mean from
step 107. Under the recorded four-step sample phase, the first divergent
sampled adaptive force-mean observation is now bounded to **99–107**; an
upstream difference may start at 98. See
`sport225-case5-history-step107-bound-20261130.md`. The recorder now samples
99, 103 and 107 within this interval; 112 verifies continuity. Its historical
`case5_111` filenames are retained for compatibility with the prepared
capture and comparator tools.

`tyres/tools/capture_rf2_sport_case5_111.py` and its adjacent JavaScript hook
and Node bridge record steps **97, 99, 103, 107, 112**. Each step has an
after-integration packet and a packet at the **next integration entry** with
the complete QSA header,
scheduler globals, 11,956 node states and all 5,856 cells' ten persisted
9-double rotations plus node pointers. The five selected steps make ten
state phases and 120 rotation chunks. The hook detaches before the step-113
integration; it does not start or stop tTool.

Preflight requires the exact Sport225 one-point TGM and installed ModMode
hash, a fresh idle controller, matching compact lookup, axes and dimensions.
The in-process hook checks function signatures, call site, test ID, thread,
counter sequence and stable state/profile/cell allocations. The bridge enforces
packet chronology and atomic SHA-256-labelled writes. Python validates all
ranges, packet hashes, 10×12 rotation chunks and same-invocation pointers.
Between exit and next entry, it permits changes only in current-force
vectors; all other node-state bytes and cell rotations must remain unchanged.
The historical `scheduled` label includes the entire intervening interval,
which at step 99 crosses the 100-step batch return and next invocation.

After loading byte-identical `pTool/sp1.tgm` into one fresh `+tTool +multiple
+trace=2` process and confirming 49 nodes with `Run Automated` off, arm:

```powershell
python -B tyres/tools/capture_rf2_sport_case5_111.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case5-111-<run-id> --timeout 7200
```

Wait for `ARMED Sport case-5 step-107 bracket recorder`, then start one automated
run in that same window. Once the recorder writes its manifest, stop the run.
The independent comparator uses the current-format, hash-bound TGM-built
counter-32 checkpoint, requires an exact step-97 numeric anchor and preserves
the known cross-run plane-offset and global-counter epoch differences:

```powershell
python -B tyres/tools/compare_rf2_sport_case5_111.py tyres/output/reconstruction/sport225-case5-111-<run-id> tyres/output/reconstruction/sport225-case5-source-counter32-refresh-20261130-1827 tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm tyres/output/reconstruction/native/rf2_bulk.dll tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --out tyres/output/reconstruction/sport225-case5-111-comparison-<run-id>.json --deadline-seconds 1800
```

The first differing selected step divides the unobserved dynamic interval
after 97 into a smaller interval. A divergent sampled mean by 107 does not
by itself prove that native node positions first differ by 107.
The first differing field at that boundary is observational; determine cause
only with same-step force/bulk input and output packets. Exact source/native
claims remain conditional on the two different cross-run control values until
they are explained or a same-invocation source seed is used.

Offline verification covers selected counter order, the step-113 stop,
retained native 97/112 packet decoding and one-bit rotation corruption.
This establishes recorder format, not successful future attachment.

The 2026-11-30 native run under
`tyres/output/reconstruction/sport225-case5-111-20261130-1827` captured all
ten state phases and 120 rotation chunks. Step 99 changes current force at
all 11,956 nodes between phases, with no other node-state or cell-rotation
change. See `sport225-case5-step99-scheduler-force-refresh-20261130.md` for
the batch-boundary attribution limit. The raw packets were finalized offline
after correcting the originally overstrict state-equality guard.
The older `sport225-case5-source-counter32-current-20261130` checkpoint has
an incompatible replay-source digest; the refreshed counter-32 checkpoint
above was rebuilt from the same hash-bound TGM and source before comparison.
