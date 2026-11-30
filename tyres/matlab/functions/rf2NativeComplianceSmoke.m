function report = rf2NativeComplianceSmoke(observationPath)
% Check a native completed QSA matrix against the MATLAB compliance solver.
observation = jsondecode(fileread(observationPath));
assert(strcmp(observation.scope, ...
    'Completed native case-4 onLeave; one matrix/record/state epoch'));
assert(mod(observation.test_id,5)==4);
flat = observation.matrix_row_major(:);
stored = observation.stored_inverse12(:);
assert(numel(flat)==36 && numel(stored)==12);
assert(all(isfinite(flat)) && all(isfinite(stored)));
matrix = reshape(flat,6,6).';
solved = rf2ReconstructedComplianceInverse(matrix);
assert(strcmp(solved.status,'solved'));
actual = solved.header12_23(:);
exact = isequal(typecast(actual,'uint64'),typecast(stored,'uint64'));
assert(exact,'rf2:NativeComplianceSmoke', ...
    'Native stored header differs from the MATLAB inversion');
report = struct('test_id',observation.test_id, ...
    'grid_index',observation.grid_index, ...
    'exact_binary64_header_values',numel(stored), ...
    'matlab_version',version, ...
    'scope','Native matrix-to-header algebra; not structural equilibrium');
disp(jsonencode(report));
end
