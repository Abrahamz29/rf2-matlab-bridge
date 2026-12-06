# CPU acceleration for a single Sport225

The tests ran on 6 December 2026 on a Ryzen 7 5800X under Windows. The reference
is the archived eight-point build with four workers in the Patch phase and
one worker in structural cases 3 and 4. [Complete reference run](sport225-parallel-full-20261206.json)

The O3 worker study integrated 300 steps from each of three real Patch starts.
Each worker count ran three times in rotating order. The entire native state
at 300 steps had identical SHA-256 digests across worker counts.

| Patch ordinal | Four workers | Six workers | Eight workers |
|---:|---:|---:|---:|
| 5 | 0.4676 s | 0.4067 s | 0.4194 s |
| 23 | 0.4592 s | 0.4117 s | 0.4015 s |
| 71 | 0.4854 s | 0.4420 s | 0.4609 s |

With six workers, moving section wraparound calculations out of the sidewall
and pressure inner loops reduced the paired medians from 0.4137, 0.4608 and
0.4197 s to 0.3692, 0.3840 and 0.3948 s. The state digests remained identical.
The trial files are `tyres/output/laufzeitanalyse-20261206/patch-workers.json`
and `patch-variants.json` in the same directory.

MATLAB reproduced the 122,800 steps and all five observations of the first
structural point exactly. It used four workers through the first 17 steps of
case 4 and resumed that case with eight. The Patch resume verifier also
produced the same decompressed state and controls for a direct 100-step
advance with six workers and a 31+69 split with one and eight workers.

A timing using the 13.6 MB decompressed JSON of Patch ordinal 71 took a median
of 1.4385 s with streamed gzip level 9 and 0.4231 s with buffered level 3,
including JSON encoding in both measurements. The compressed size increased
from 5,740,672 to 5,836,576 bytes. Decompression returned identical JSON bytes.
This was an in-memory write and excludes checkpoint files and observation.

The production DLL and MEX were checked for OS-aware AVX2 dispatch. A complete
SSE2-only rebuild produced bitwise identical states on the AMD test system with
1, 2, 4, 6 and 8 workers. [Windows x64 CPU verification](sport225-win64-cpu-compatibility-20261206.md) · [AVX2 timing](sport225-avx2-patch-20261206.md) · [CUDA trial](sport225-cuda-coupled-20261206.json)

## Reuse of packed Patch coefficients

Binding the second of two compatible real Sport225 meshes took a median of
0.849 s with fresh packing and 0.052 s with shared read-only coefficient
arrays. Each of three paired bindings used independent mutable rotation
records. A 100-step probe compared the numerical state exactly. [Local experiment](../../tyres/output/laufzeitanalyse-20261206/probe_patch_pack.py)

The implementation was also checked through two successive tests in one
resident session. They shared the static input buffers and used separate
rotation buffers. The second test reproduced the cold-bound state after
100 steps. A real V6 checkpoint from commit `6bfd944` resumed from step 31
with six workers and produced the same decompressed state and controls at
step 100 as a new four-worker run. Changing a separate observer source
fingerprint failed the compatibility check.

## Reuse of completed Patch positions

Five paired Sport225 measurements timed the complete V6 write, digest checks
and preparation of the successor. The median time was 1.005 s with a disk
decode and 0.641 s with the writer's verified in-memory positions. The paired
median saving was 0.364 s. A new process reproduced all state and control
data after 101 native steps. [Paired measurement](../../tyres/output/perf-qsa-terminal-handoff/preferred-paired-five/results.json)

In the production MATLAB entry point, a run continued from the original
completed Patch case 107, solved cases 108 and 109, and exported the same
TGM and Runtime52 bytes as the complete CPU run. The two new cases supplied
their verified terminal positions directly. Two older cases were decoded
from disk. Earlier V6 checkpoints remained readable and a complete external
replacement of cached files with updated hashes was detected.
[MATLAB verification](../../tyres/output/laufzeitanalyse-20261206/terminal-handoff-last-two-verified.json) · [Replacement check](../../tyres/output/perf-qsa-terminal-handoff/preferred-fresh-final/checked.json)
