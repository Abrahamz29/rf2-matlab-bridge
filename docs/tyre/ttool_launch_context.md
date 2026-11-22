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
