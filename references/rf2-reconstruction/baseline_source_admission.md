# Baseline source admission, 2026-11-22

Local input inspection, no changes to TGM bytes.

## Excluded GY geometry

`G_9.2-20.0-13x10_Soft_Slick_1975.tgm` in project `tyres/input/tgm`,
`../rf2-main/tyres/input/tgm` and installed `rFactor 2/pTool` has identical
SHA256 `f668b0a5ab53669901c858c9e0ac989e11a25af2fd3905bbbd91ea3296d1f75f`.
All 75 Geometry tuples have other than three comma-separated numeric fields.
Example: `Geometry=(0,127325,-0,170918,0,0129)`.
This cannot be accepted as an unambiguous three-component solver input.
No locale conversion or silent repair was performed. Encoded payload bytes
remain useful for codec research, independently of invalid model inputs.

The older cached source in `../rf2-main/tyres/cache/tgm`, filename suffix
`9af9e8692686`, SHA256
`9af9e8692686dd3aedff0be57a47a2acdf41f73cce505be128dbbc5ad66d0189`,
has 74 of 75 such invalid tuples and is likewise excluded.

## First admitted candidate

`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`
and installed `rFactor 2/pTool/BFGoodrich_g-ForceR1_205-50-R15x7.tgm`
match SHA256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
All 69 Geometry tuples contain three parseable float components. The central
tuple is `(0.0,-0.2875,0.0112)`; 0.2875 m is used only as a provisional
nominal-radius seed for zero-speed tests. It is not asserted to be dynamic
unloaded radius or evidence of a general coordinate convention.

Pressure 210000 Pa and carcass temperature 348.15 K occur explicitly in QSA
axis declarations. File admission is a syntax check, not physical validation.

Generator: `tyres/tools/build_rf2_reconstruction_baseline.py`.
Definition and manifest: `tyres/scenarios/ttool/reconstruction/`.
The manifest records source hashes, exact case values, ODS origins and known
limitations, notably the inherited inactive-load state before unloaded tests.
