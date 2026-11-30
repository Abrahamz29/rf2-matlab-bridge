# Sport225 PatchR candidate repeats across two native runs

Audited 2026-11-30 from the retained ten raw Sport225 contact-test packets
`tyres/output/reconstruction/sport225-patch-raw-20261130-18132` and the
separate processed Case-0 packet
`tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130`.
Their manifest SHA-256 values are respectively
`dee64cb6b7b5ea2c9ecc35b2d5257d4cadb5f8068265c8e0e80cfeff06b8a2a2`
and `cb735f49ee1ec4eff3bb78b83187fd12a5b55010dab2d1a9ed53db46817f4b57`.
The audited source is `tyres/reconstruction/qsa_volume.py`; no new native
process or binary analysis was used.

`tyres/tools/audit_sport_patch_r_candidate_crossrun.py` first calls the
existing per-packet decoders and cross-run input comparator. They verify
packet hashes, executable/TGM/compact-lookup identity, initial outer profile,
test chronology and the twenty load/volume inputs. The new audit compares
**160/160** first-header binary64 words across the ten tests. Of the two
49-node center-X vectors, **50/98** stored words agree across the raw and
processed phases. The 48 differences are outside the selected midpoint;
this cross-run comparison does not isolate processing from hidden state
differences. Both native midpoint expressions for 49 nodes select node 24, and
the four selected center reads (including duplicate midpoint reads) agree
**4/4**. These are two distinct native invocations with matching declared
inputs, not a same-call initial-state proof.

Using each run's own headers and center values, `patch_r_from_test_records`
produces the same **16/16 binary64 candidate R words**. Its cubic solver
returns status 0 in both runs. The first candidate word is
`-4.659557250670568e-09`, equal to the one final native `R[0]` exposed by
the processed packet ([retained final R[0] audit](sport225-retained-final-patch-r0-20261130.md)).
The other fifteen candidate values agree *between source calculations*, but
no final native `R[1..15]` bytes were retained. Their native parity therefore
remains unproved and still needs the prepared final-R recorder.

The ignored report is
`tyres/output/reconstruction/sport225-patch-r-candidate-crossrun-20261130-v2.json`.
Run the focused real-packet check with
`python -B -m unittest tyres.tools.test_audit_sport_patch_r_candidate_crossrun -v`.
This verifies source reduction repeatability from observed native tests; it
does not independently generate the contact-test solutions or physical tyre
behavior.
