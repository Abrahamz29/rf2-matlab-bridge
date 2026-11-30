# Sport225 native tTool load

Local native observation, 2026-11-30. A byte-identical copy of
`tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm`
was placed in the installed `pTool` as `sp225.tgm` (SHA-256
`aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171`).
The already running separate ModMode tTool process (PID 55912 for this run)
loaded `sp225.tgm` via its File Name and Load File controls. The UI changed
from the default 31-node cross-section to 49 nodes with the Sport profile.

The read-only idle snapshot is under ignored
`tyres/output/reconstruction/sport225-native-load-20261130.json/qsa-snapshot.json`
(SHA-256 `c422f1f8ae36b65f407cf1bcbb58b5f46dba2d7a6c7c226cb7017f848351cc15`).
It verified analyzed ModMode EXE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and loaded TGM SHA-256 matching the Sport source above. Native QSA contained
49 profile nodes, two layers, 122 sections and 11,956 state nodes; total mass
was 11.311250722447982 kg and ring mass 8.054621149050126 kg. Three bounded
bulk cells at indices 0, 24 and 5832 passed their state-pointer checks. The
step counter was `0xffffffff`; Run Physics, Run Automated and iterations per
frame were all zero.

This establishes native parsing and idle initialization for this legacy
Sport225 TGM. It does not establish QSA convergence, a newly generated lookup,
Fy force behavior, or the full structural matrix. The optional 49-node
runtime-contact snapshot remains disabled because its layout has not been
validated. Local method: `tyres/tools/capture_rf2_qsa_snapshot.py`.
