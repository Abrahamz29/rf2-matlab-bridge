# C runtime friction preparation

Reviewed and measured on 2026-12-06. The two kernels follow the
operation order in `tyres/reconstruction/runtime_logspeed.py` and
`tyres/reconstruction/runtime_friction.py`. The WLF inputs and native
64-word float32 coefficient table are recorded in
`references/rf2-reconstruction/runtime-logspeed-table.json` and
`tyres/reconstruction/runtime_source_friction.py`. The prepared
pressure tables and the native pressure-word verification are described
in [runtime source pressure](runtime-source-pressure.md).

The standalone comparison covers 2289 log-speed/WLF cases, 1741 cubic
and 349 rational pressure queries, and 15 exceptional inputs. All output
fields matched bitwise and the exceptional inputs were rejected. The
standalone result and microbenchmark are under
`tyres/output/tyrecore-friction-prep-check-20261206`.

The coupled run used the same O3 DLL in alternating Python harness
trials. It compared all carried header, pool and side digests and the
complete returned force and hub reaction arrays over 481 steps in each
trial. Both backends produced identical results. Median solver time was
8.184 s for the C pool and 8.612 s with the added C friction functions.
[Per-run evidence](r1-friction-preparation-paired-20261206.json)
