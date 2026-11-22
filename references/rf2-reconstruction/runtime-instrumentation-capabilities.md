# Runtime instrumentation capability inspection

Inspected2026-11-22; no process attach, injection, runtime installation or
target modification performed for this note.

Connected REA exposes instrument_with_frida(mode=attach,pid,source_kind,
source/path,duration_ms), plus persistent start/load/status/unload/close.
Frida17.23.2 is present at
C:/Users/Victor/.local/share/rea-tools/node_modules/frida/package.json;
the Frida CLI is not on PATH. Package presence does not prove attach works.

Local skill reference
C:/Users/Victor/.agents/skills/reverse-engineer-anything/references/runtime-observation.md
states that compatible installed bindings are required and the real verifier
covers Linux. Windows execution of this lane remains unverified. Its scripts
execute inside the target; this is instrumentation, not passive memory reading.
REA's GDB/Rizin persistent lanes are Linux-only, and observe_native_calls is
Mach-O/LLDB-only. A bounded Frida attach is the advertised candidate for native
stack temporaries here, subject to explicit task authorization and cleanup.

Prefer persistent material coefficient outputs for the next independent native
parity check: they avoid hooks entirely. A projected-point stack capture would
need scoped exact instruction observation around989870 after98b504, with
module identity/ASLR gates, target runtime/contact checks, bounded events and
verified detach. No such capture is claimed by current geometry checks.
