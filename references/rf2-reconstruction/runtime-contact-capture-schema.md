# Bounded runtime contact observation

Static source: ModMode7dc350 passes embedded controller+1f8 to9ac770;
9ae430 initializes pool dimensions;989870 consumes the fields below.
Retrieved2026-11-22. No live read was performed to produce this schema.

After the existing UI/controller and exact69-node TGM geometry gates, runtime
is controller+1f8 (not a pointer). Runtime+700 is uint32 pool count, initialized
to504=72*7; +708 is pool pointer. Records have stride0x108. Activecount+d68
is uint32; +d70 points to active pointers. Require poolcount504,activecount<=504,
every pointer within the pool and stride-aligned, with contact signed16+60
equal to its activevector index. Reject duplicated pointers. Contact uint16+64
must be<72 and byte+66<7. Revalidate count,pool/vector pointers and UI idle flags
after all reads. These gates avoid following unrelated heap objects.

Named runtime fields:52float at1020; orientation9double ea0..ee0; ring center
e50/e58/e60; linear velocitye38/e40/e48; angular velocityef0/ef8/f00;
materialbase pointer1248. Selected material descriptor=Mbase+(material+1)*1cf8,
with original thickness double+68.

Named contact fields: double remaining thickness30; signed16activeindex60;
uint16surfaceindex62,geometryindex64; bytes material66,packedstates67;
sixdouble anchors68..90; fourdouble direction histories98..b0;
twofloat microhistoryb8/bc; double candidate depthc0;
normal doublesc8/d0/d8; plane constante0; terrain pointere8 may be logged
but need not be dereferenced for prepared geometry validation.

Projected bristle points are temporary stack values, not persistent anchors.
Read-only geometry consistency checks therefore establish captured-input
consistency, not native intermediate-output parity. Native parity of those
temporaries requires separately authorized observation at the relevant code.
