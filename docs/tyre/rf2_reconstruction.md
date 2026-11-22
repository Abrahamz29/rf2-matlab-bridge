# rFactor 2 reconstruction ledger

Status: investigation in progress. No independent QSA or runtime solver is
validated yet. Target: installed 1.1.3.4, with exact executable identity recorded
by the inventory command. File version alone is not a reproducible identity.

## Evidence rules

Every finding records artifact SHA-256, file offset or RVA, observation method,
interpretation, counter-test and remaining uncertainty. Static code inspection
does not establish observed runtime behavior. Similar output curves alone do
not establish an identical algorithm.

The existing extractor's equal-sized QSA rows and pressure/temperature/rotation
ordering are hypotheses. Divisibility of payload length is not evidence for
record boundaries. Keep raw offsets authoritative, including unknown fields.

## Required milestones

1. Inventory and reversible byte codecs for LookupData, LookupV2 and PatchV1.
2. Identify readers/writers, checksum rules, typed fields and actual indexing.
3. Identify structure assembly, degrees of freedom, equilibrium solver,
   convergence and reduction into lookup records.
4. Identify runtime interpolation, patch construction, bristle state, force and
   moment integration and time stepping.
5. Reconstruct heat, pressure, abrasion and degradation state updates.
6. Implement each proven subsystem in Python with exposed intermediate values;
   export results to MATLAB and compare against withheld cases.

Each milestone remains incomplete until its evidence and tests exist. Unknown
algorithms must not silently become fitted substitutes.

## Reference experiments

Use G_9.2-20.0-13x10_Soft_Slick_1975 as the discovery tyre. Use BFGoodrich
g-ForceR1 205/50 R15 as an independent modern-format check and g-ForceSport
195/55 R15 for legacy serialization. Hash the actual source for each run;
copies in rf2-main can differ despite identical filenames.

Start with three identical unloaded and loaded baseline repetitions. Determine
load through the official deflection procedure before slip sweeps. Preserve raw
CSV headers, units and test-index values; do not assume the index is integral.
The existing 20-row CSV is unloaded and cannot validate loaded contact forces.

Then vary one input at a time: pressure, carcass temperature, rotation squared,
one geometric coordinate and one material stiffness. Freeze every other input.
Retain original and modified TGM, generated tables, run settings, completion and
convergence evidence, tool version, hashes and result CSV. Axis order probes
require unequal axis counts and distinctive values, subject to accepted tTool
input ranges. A rejected or unconverged run supplies no valid solver reference.

Proceed through deflection, rolling resistance, lateral and longitudinal sweep,
combined slip, camber, transient excitation, heating/cooling and wear. Use the
actual ODS sheet names (the installed workbook uses `6 CombinedCurves`).

## Acceptance

Codec roundtrips are byte-exact. Numerical comparisons use identical initial
states, coordinates and inputs. Report per-channel errors, repeatability and
convergence separately. Initial behavioral targets are 1% stationary and 5%
transient error normalized by reference peak magnitude; near-zero channels
require an explicit unit-bearing noise floor established from baseline repeats.
Do not declare success for channels that were not observable or remained zero.
Use withheld tyres and intermediate grid locations without refitting.

Simulator agreement is separate from validation against physical measurements.
An independent runtime model and a simulator-loadable TGM writer are separate
deliverables; neither follows merely from successful payload decoding.
