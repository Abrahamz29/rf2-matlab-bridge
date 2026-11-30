# tTool launch context, 2026-11-22

Starting Mod Mode from the restricted execution context produced a second Steam
process and the dialog `The Steam registry path is currently not writable`.
The regular user's Steam client was already running. This dialog did not prove
that the user's Steam registry permissions needed repair.

Launching the existing executable in the regular user context succeeded:

```powershell
Start-Process -FilePath 'C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/Bin64/rFactor2 Mod Mode.exe' -ArgumentList '+tTool','+multiple','+trace=2' -WorkingDirectory 'C:/Program Files (x86)/Steam/steamapps/common/rFactor 2' -WindowStyle Hidden
```

The computer-use capture confirmed the tTool Realtime Test Parameters panel.
No registry values, ACLs, security settings or Steam installation files were
changed. The extra Steam process created by the failed launch was identified
by PID, creation time and command line, then terminated. The pre-existing Steam
client and successful tTool process remained running. PIDs are ephemeral and
must not be reused from these notes.

Use the authorized regular user execution context for future simulator runs.
An available UI alone does not establish the identity or validity of the loaded
tyre; verify its source hash and loading result separately before recording tests.

On 2026-11-30, `Get-Process` in the default restricted shell returned no
Mod Mode processes while an authorized read in the regular user context found
nine live Mod Mode processes, including the newly launched test instance. An
empty restricted process listing is therefore not evidence that a native run
exited. Recheck the process in the same execution context used to start or
attach to it, and use the exact PID plus window identity before interacting.

On 2026-11-30, a fresh launch with `pTool` as the process working directory
exited with code 53 and no useful new trace. The same executable and arguments
started normally when the working directory was the rFactor 2 game root shown
in the command above. Keep that root as the working directory for each fresh
native test process. A read-only check found the Steam registry ACL intact;
the restricted launch context was the source of the earlier Steam warning.

## Recheck on 2026-11-29

The existing Mod Mode executable started again in the regular user context
with `+tTool +multiple +trace=2`; Windows exposed a window titled `rF2 TTool`.
No Steam registry repair was needed. A read-only QSA/runtime snapshot of that
process rejected `Unexpected QSA dimensions`, so this newly started instance
did not yet contain the R1 tyre expected by the capture workflow. Its Direct3D
window did not yield a usable tTool panel in the available computer-use capture.
No linked native phase capture was attempted and no new tyre result is claimed.

Later the same day, maximizing that window exposed the tTool panel. The R1
source was copied byte-for-byte in `pTool` to `r1.tgm` for reliable keyboard
entry; both files have SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The I/O Load File action changed the displayed cross-section to 69 nodes.
Run Physics was enabled for a visual check, then disabled because the bounded
capture gate requires an idle controller. A single realtime step was triggered
after the source/profile gate and Frida hook were armed. The recorder wrote 14
same-thread phase barriers with source/TGM hashes in
`tyres/output/reconstruction/r1-native-linked-phases-20261129`; its bounded
manifest records collision, sector, contact, gas, coupling and frame order.
The extra `r1.tgm` is a local working copy in the installed `pTool`, not a new
model or generated lookup.

## Later contact-capture restart

The first R1 tTool process exited after the bounded contact-topology captures;
a later read-only snapshot failed with WinError 299, and process enumeration
confirmed no running Mod Mode instance. No cause of that exit is established.
The same documented regular-user `Start-Process` command launched a fresh
`+tTool +multiple +trace=2` instance. The operator reloaded the byte-identical
`r1.tgm`, read back Realtime Deflection=0.03000 m, and performed bounded
single steps with Run Physics off. A source/TGM-gated same-invocation capture
then recorded Runtime52 and material thickness at contacts enter, active
contact topology at entry/exit, and the normal phase barriers under
`tyres/output/reconstruction/r1-native-linked-contact-gate-epoch-restart-20261129`.
Its compact result is in
`references/rf2-reconstruction/r1-native-contact-gate-current-epoch.json`.
The process ID is ephemeral; never reuse it as an identity gate.

## Fresh-start access violation, 2026-11-30

A regular-user launch with the game root as working directory and
`+tTool +multiple +trace=2` opened a transient window but exited during
startup. A second launch kept its process handle open: PID 35932 exited after
about 17.5 seconds with code `0xC0000005` (access violation). Its trace
`ModDev/UserData/log/trace_2026_11_30_22_31_01-65.txt` stops immediately
after the Java framework starts and before `Game::Setup`; it contains no
fatal or exit line. The same trace cutoff occurred in earlier short launches.
The line `No device, not reading keyboard` also occurs in successful traces
and does not establish a keyboard fault.

The game-owned `ModDev/UserData/rFMini.dmp`, modified at 22:31:14, records a
read from address `0x8` on CEF/COM worker thread 54152. The fault instruction
is in `Bin64/libcef.dll` at RVA `0x28FF2C5`; its bytes decode to
`mov rcx, [rdi+8]` with `rdi=0`. The dump SHA-256 at inspection was
`2f4d9de86b3ba44b3720e2698a66b6b397064da2a38fb0333c1f38405978e3fd`.
The game may overwrite this dump on another crash. The observation identifies
the failing module and null read, not the underlying cause. In particular,
concurrent instances or shared CEF state remain unproven hypotheses.

At inspection, 11 existing Mod Mode processes used 22.467 GiB total private
commit and 2.012 GiB resident working set. The host had 33.765 GiB free RAM,
9.032 GiB free virtual/commit capacity, and 7,537 MiB free RTX 3060 VRAM.
No matching Windows crash or resource-exhaustion event was found in the
22:30-22:32 interval. These figures do not support simple RAM or VRAM
exhaustion as the immediate explanation.

For bounded single-step measurements, an already running idle tTool instance
can be used after verifying its exact TGM source hash and runtime state. A
fresh QSA Case1 capture still requires a virgin process so that Case0 and
Case1 occur in one uninterrupted native run. Do not treat the current startup
crash as repaired.

A bounded follow-up changed the live-instance count before launch: after the
UI closed already measured PID 8848, ten Mod Mode processes remained. With
the same game-root working directory and arguments, a held-handle launch at
22:39:14 created PID 54712 and window handle 19335224. The new process was
still live after more than 35 seconds, with 2280.9 MiB private memory. This
contrasts with the earlier access violation when eleven processes were already
open before launch. The A/B observation suggests a count-sensitive startup
condition but does not identify a causal resource, CEF profile conflict, or
safe maximum instance count. Confirm the new process state and loaded tyre
separately before using it as a native measurement source.
