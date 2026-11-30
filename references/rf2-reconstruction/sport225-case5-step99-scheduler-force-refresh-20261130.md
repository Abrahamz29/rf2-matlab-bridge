# Sport225 Case 5: force change across the step-99 batch boundary

Observed 2026-11-30 in one native tTool invocation (PID 54060, ephemeral),
with byte-identical `pTool/sp1.tgm` and the bounded recorder under
`tyres/output/reconstruction/sport225-case5-111-20261130-1827`.
The bridge received all ten selected phases and 120 rotation chunks through
step 112. The original Python finalizer rejected the packets because it
assumed that node-state bytes remain unchanged between a step's `exit` and
`scheduled` packets. The automated run was stopped after that error. The
historical `scheduled` label denotes the **next step's entry**, after the
prior `99f260` invocation returns; it is not an isolated scheduler hook.

Direct packet comparison showed that step 99 changed **only** the three
`current_force` doubles at offsets `0x00..0x17` of each node state:
11,956 of 11,956 nodes and 229,948 bytes changed. The largest absolute
component change was 1.3121023725776695. All state bytes outside the
force vector were identical; the global scheduler counter advanced
121899→121900 and `previous_mean` changed
17.845231909048763→17.47795828793704. Selected steps 97, 103, 107 and
112 had no node-state change across their corresponding phase interval.

Step 99 is the last of the 100 full, non-axisymmetric integration steps in
one `99f260` invocation (steps 0–99). The next-entry packet crosses both
the four-step adaptive sample and the end-of-batch completion/outer UI
boundary. The local `0x14099f260.asm` shows the global counter increment at
`0x1409a09bc` and the sampled `0x1409a44c0` call at `0x1409a0a04` with
`R8D=0`; `0x1409a44c0.c` only invokes force assembly when that third
argument is nonzero. The subsequent `0x1409a46b0.c` completion check also
passes zero. Thus the force rewrite **cannot be attributed to the adaptive
sample from these packets**. The responsible operation inside the wider
exit-to-next-entry interval remains unidentified.

The validator now permits a force-only inter-phase change and records its
node count, byte count and maximum component delta. This preserves both
native phases and still rejects a position, velocity or other state change.
The result establishes a force rewrite across the step-99 batch boundary;
it does not locate the first source/native force divergence or the producer
of that rewrite. A future bounded hook should observe `99f260` return,
`0x1409a44c0` entry/exit and its assembly callees, and the next `99f260`
entry before the step-100 `0x1409a3cd0` entry to locate the first writer.

## Conditional source replay comparison

The offline comparator completed steps 33–112 from a fresh current-source
counter-32 checkpoint. Its result is
`tyres/output/reconstruction/sport225-case5-111-comparison-20261130-1827.json`;
the refreshed checkpoint is
`tyres/output/reconstruction/sport225-case5-source-counter32-refresh-20261130-1827`.
All selected state-vector components and 527,040 stored rotation components
are bitwise equal at 97 exit, 97 next-entry and 99 exit. At 99 next-entry,
the 35,868 current-force components all differ (maximum absolute component
difference 1.3121023725776695 N); position, velocity, previous force and
stored rotations remain exact. The replay uses the same source state for
each step's exit and next-entry comparison, so its 99 next-entry force equals
the native 99 exit force exactly. The native force rewrite across that interval
is therefore the first observed source/native dynamic-state difference.

At 103 exit, position, velocity and current/previous force differ, with
maximum component differences of 9.37e-10 m, 2.02e-4 m/s, 0.00407 N and
0.00867 N respectively. Stored rotations remain bitwise equal through 112.
This sequence is consistent with the missing 99 interval force refresh
feeding later integrations; it does not by itself establish the writer or
exclude other effects between sampled steps. The comparator excludes the
known cross-run contact-plane offset difference (-4.9083e-8 m) and absolute
global counter epoch difference (-1000) from its dynamic exactness verdict.
Those controls and the different native invocations remain causal limits.

Sources: local raw `counter99_exit.bin`, `counter99_scheduled.bin`, their
`-ranges.json` metadata, and the other four phase pairs in the output
directory above; `tyres/tools/capture_rf2_sport_case5_111.py` for the
validated field layout and hashes; local Ghidra/ASM extracts
`tyres/output/reconstruction/modmode-runtime/0x14099f260.asm`,
`0x14099f260.c`, `0x1409a44c0.c` and `0x1409a46b0.c` for call order.
