function report = rf2SourceDiagnosticBundleSmoke(bundleRoot)
%RF2SOURCEDIAGNOSTICBUNDLESMOKE Verify decode and exact MAT word roundtrip.
arguments
    bundleRoot (1,1) string
end
bundle = rf2SourceDiagnosticBundleRead(bundleRoot);
assert(isequal(size(bundle.lookup), [1 220]) && ...
    isequal(size(bundle.patchR), [11 16]) && ...
    isequal(size(bundle.patchD), [11 49 12 13]), ...
    'rf2:BundleSmokeShape', 'Decoded matrix dimensions differ.');
lookup = bundle.lookup;
patchR = bundle.patchR;
patchD = bundle.patchD;
matPath = string(tempname) + ".mat";
cleanup = onCleanup(@() deleteIfExists(matPath));
save(matPath, 'lookup', 'patchR', 'patchD', '-v7');
loaded = load(matPath, 'lookup', 'patchR', 'patchD');
assert(isequal(typecast(lookup(:), 'uint64'), ...
               typecast(loaded.lookup(:), 'uint64')) && ...
       isequal(typecast(patchR(:), 'uint64'), ...
               typecast(loaded.patchR(:), 'uint64')) && ...
       isequal(typecast(patchD(:), 'uint32'), ...
               typecast(loaded.patchD(:), 'uint32')), ...
       'rf2:BundleSmokeRoundtrip', 'MAT save/load changed source words.');
report = struct();
report.schema = 1;
report.kind = 'sport225_source_diagnostic_bundle_matlab_smoke';
report.fixture_only = bundle.fixtureOnly;
report.diagnostic_only = bundle.diagnosticOnly;
report.runtime_safe = bundle.runtimeSafe;
report.lookup_shape = size(bundle.lookup);
report.patch_r_shape = size(bundle.patchR);
report.patch_d_shape = size(bundle.patchD);
report.mat_word_roundtrip_exact = true;
report.case_names = bundle.caseNames;
report.manifest_path = bundle.manifestPath;
if bundle.fixtureOnly
    report.conclusion = 'synthetic transport fixture only; no Source solver completion';
else
    report.conclusion = 'diagnostic Source transport only; NaN Lookup is not runtime safe';
end
disp(jsonencode(report));
end

function deleteIfExists(path)
if isfile(path)
    delete(path);
end
end
