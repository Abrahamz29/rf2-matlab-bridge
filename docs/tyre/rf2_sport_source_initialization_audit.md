# Independent legacy Sport source audit

Both locally cached g-ForceSport sources pass strict parsing and independent
initialization at298.15K. No snapshot coefficients, fits or repaired values were
used. `audit_qsa_source_initialization.py` records source hashes, material axes,
source-line references and computed/stored differences in
`references/rf2-reconstruction/sport_source_initialization_20261122.json`.

| Source | Profiles / sections / layers | States | Total mass difference | Largest inertia difference |
|---|---|---:|---:|---:|
|195-55-R15x7,c42149d61e12|49 /132 /2|12936|0kg|1.11e-16kg m²|
|225-50-R16x7,aad9761f6030|49 /122 /2|11956|1.78e-15kg|1.11e-16kg m²|

195's ring mass matches exactly;225's ring mass differs by1.78e-15kg.
All computed state masses are finite and positive; all finalized link
coefficients are finite and nonnegative. Each source yields386 finalized
directional entries. Neither contains Mirror directives or InnerGeometryOverride.
All ply flags are3. Bulk and ply axes span273.15..373.15K; tread material axes
also include323.15 and423.15K. The tested298.15K lies inside every material axis.

This adds source diversity (49 versus R1's69 profiles,122/132 versus210 sections,
different construction dimensions/material rows). It does not test outside-axis
extrapolation, mirrored sources, alternate flag combinations, extra layers or
runtime solver convergence. The reference scalars were stored in historical
TGM files: their agreement is independent initialization evidence, not proof
that a current native solver run or force curve matches either tyre.

Reproduce on one line:
`python -B tyres/tools/audit_qsa_source_initialization.py tyres/cache/tgm/BFGoodrich_g-ForceSport_195-55-R15x7__c42149d61e12.tgm tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm --out REPORT.json`.
