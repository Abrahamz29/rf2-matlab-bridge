# Sport225 Case-0 initial UI getter capture protocol (2026-12-01)

## Question and retained evidence

Two fresh tTool runs of the exact one-point `sp1.tgm` and installed ModMode
executable reached Case-0 success at 18,000 and 20,000 integrations. The
20,000-step run's retained getter log includes two UI getter calls at QSA
step `0xffffffff` before its first integration. The 18,000-step diagnostic
run retained **only** `before.json`: its old completion gate aborted before
the getter array was serialized. It therefore supplies no getter-call count.
The two calls cannot be assigned as the cause of the different convergence
trajectories. The validated packets are
`tyres/output/reconstruction/sport225-case1-intermediate-display-20261130-run1/`
and `tyres/output/reconstruction/sport225-case1-intermediate-display-20261201-run2/`.
The first-run and second-run observations identify the same executable/TGM
but different inherited Case-1 ramp, damping and scheduler values.

## Bounded recorder

`tyres/tools/capture_rf2_sport_case0_initial_getters.py` attaches to a
fresh **idle** tTool process after `sp1.tgm` is loaded. It verifies the
installed executable SHA-256, exact TGM, one-point axes, 49×2×122 state
allocation, 122×48 bulk-cell allocation, compact lookup prefix, controller
identity and function prologues. It never clicks or changes tTool settings.

The Frida script observes `0x1409917e0` setup return, each pre-step
`0x1407e7a50` UI getter, nested `0x1409a44c0` metric and
`0x1400b7280` axisymmetric force call, and first `0x1409a3cd0`
integration entry/return. The `99f260` decompilation assigns QSA case index
`+0x258` **after** `9917e0` returns; the setup hook therefore does not
require index zero until the subsequent getter or integration. A UI getter
may occur before setup returns;
the recorder preserves that order. Setup, getter and integration may run on
different threads; each nested getter call chain must stay on its own thread.
It detaches after that first integration. It
permits **zero or two** initial getter calls, at most four while monitoring,
and at most twelve phase packets. The UI run must only begin after the
recorder prints `ARMED`.

At setup, before/after each getter force call, before/after each getter,
and before/after the first integration it records the full 11,956×0xb0
node-state allocation, QSA header and scheduler globals. Each packet also
contains the full 0xbf8-byte cells from circumferential sections 0, 1 and
121 (48 cells each). Thus forces, positions, velocities, per-node contact
magnitudes, 144 selected bulk cells, ramp, damping and scheduler history are
available in one invocation. Packet size is bounded to 2,546,192 bytes.
The bridge and offline validator require ordered phases, matching
allocation identity after setup, per-call thread continuity and SHA-256 for
each packet. A rejected hook gate writes `failure.json` with the hook name,
thread and QSA/controller condition fields. The observation
reports force/contact/bulk changes between adjacent phases.

## Launch and interpretation

```powershell
python tyres/tools/capture_rf2_sport_case0_initial_getters.py <fresh-PID> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/<fresh-output> --timeout 600
```

Prepare two fresh, identical tTool instances if necessary until one run
captures each initial getter pattern. A run with zero or two getter calls
alone cannot prove why later convergence differs: compare the setup,
getter, and first-step packets **within and across** the two patterns,
including inherited control state and selected bulk cells. The recorder
does not sample all 5,856 bulk cells or the later trajectory. Do not mix
its packets with runs that use another Case-0 starting state.

All protocol anchors and evidence paths are local project artifacts; no
external source was used here.
