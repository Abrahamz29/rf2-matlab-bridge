# Sport225 Case 1: matched controller trajectory through 5,000 steps (2026-12-01)

## Identity and method

The source Case-1 controller started from the independent 20,000-step
source Case-0 terminal checkpoint. Its Case-1 display counter was set to
the measured native entry value 22. At every 1,000th integration it performs
the native display update, followed by two force-only UI getter assemblies.
The matching native intermediate capture completed Case 0 after 20,000
steps, started Case 1 at display counter 22, and expanded the display profile
at Case-1 step 2,000 (23→24). It is
`tyres/output/reconstruction/sport225-case1-intermediate-display-20261201-run2/`
(manifest SHA-256
`82e2f7120c0480788a36a6dfe628ebd47e3b86eda1f044a1c86664bfda3bfd8a`).
Its capture validator passed four exit/scheduled pairs at steps 2,000,
3,000, 3,999 and 4,000. The separate 5,000-step native capture is
`tyres/output/reconstruction/sport225-case1-midpoints-20261130-2243/`
(manifest SHA-256
`cc14d9c8aaccfc41a13aeafdb4a457fd26fce207dcc27efc83ee6b3dcb66f507`);
it also completed Case 0 after 20,000 steps and passed its capture validator.

The source ran from entry in three new, provenance-bound segments. No old
counter-19 or provisional counter-20 Case-1 checkpoint was reused:

```powershell
python tyres/tools/solve_sport_case1_bounded.py --out tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-step2000.json --checkpoint-out tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-step2000.checkpoint --seconds 300 --max-steps 2000
python tyres/tools/solve_sport_case1_bounded.py --out tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-step4000.json --checkpoint-out tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-step4000.checkpoint --resume tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-step2000.checkpoint --seconds 300 --max-steps 4000
python tyres/tools/solve_sport_case1_bounded.py --out tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-step5000.json --checkpoint-out tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-step5000.checkpoint --resume tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-step4000.checkpoint --seconds 300 --max-steps 5000
```

Each runner invocation loaded the preceding checkpoint with source and
control provenance validation, then wrote and reread its new checkpoint.
The three checkpoint manifest SHA-256 values are respectively
`674b1b2a163959e744e779b51ad626e7a6b1e9951e08b5be2191223691f89d4c`,
`a7f84695d0b5de41787f5e683ca6b0de08edaeea599b5e9d586d1419848b950d`,
and `2d0c06c939dc2cfca6c8ca42184dc35e9ff48ddd602937ec781a60daf8fb9245`.

## Scheduled-state comparison

The source checkpoints are after the display update and two getter calls,
so each is compared with the native `scheduled` packet for the same number
of completed Case-1 steps. The field offsets and vector comparison are from
`tyres/tools/compare_sport_case1_earlysteps.py` (11,956 records each). The
reusable offline comparison runs with:

```powershell
python tyres/tools/compare_sport_case1_counter22_trajectory.py --out tyres/output/reconstruction/sport225-case1-counter22-getter5000-source-20261201-comparison.json
```

It checks native capture hashes/structure, source checkpoint hashes,
phase and controller identity, exact force/error/ramp/damping/history parity,
and the position/velocity rounding bounds. The resulting JSON report SHA-256
is `459bf094327a846084393f6df39f51738c24fd78b2b4c4d15e51c2ef29b24c30`.

| Completed steps | Source/native residual (N) | Stored-force triples equal | Active position and velocity triples equal | Remaining inactive display-only differences |
| ---: | ---: | ---: | ---: | --- |
| 2,000 | 6.328773023226305 | 11,956 / 11,956 | 98/98 position; 97/98 velocity (one row differs by 1.04e-17 m/s) | 98 position rows ≤5.55e-17 m; 216 velocity rows ≤1.11e-16 m/s |
| 4,000 | 1.6764992661350941 | 11,956 / 11,956 | 98 / 98 each | 98 position rows ≤5.55e-17 m; 214 velocity rows ≤1.11e-16 m/s |
| 5,000 | 0.9507955670732188 | 11,956 / 11,956 | 98 / 98 each | 98 position rows ≤5.55e-17 m; 214 velocity rows ≤1.11e-16 m/s |

At all three points ramp, damping and all five adaptive scheduler history
fields match native exactly. At step 5,000 the source/native damping is
0.9928980742570405 and the scheduler previous mean force is
0.3019375096478084 N. The source pre-display residuals at steps 2,000,
4,000 and 5,000 also match the native exit residuals exactly:
6.3347465695206076, 1.677466112136476 and 0.9513385174874471 N.

The tiny inactive position and velocity differences occur in the display
sector expansion's trigonometric projection; the active physical state and
all stored forces remain exact. This closes the tested Case-1 controller
trajectory through 5,000 steps for this Sport225 one-point test. It does not
yet establish Case-1 convergence, all later structural cases, matrix writing,
or the runtime tyre-force model. The earlier mismatch documented in
`sport225-case1-getter5000-source-trajectory-20261130.md` used the wrong
Case-1 display start counter (19); the provisional counter-20 run used
a counter value measured on an 18,000-step native branch and could not be
compared to the 20,000-step branch.

All cited artifacts are local project outputs; no external source was used.
