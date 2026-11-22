function report = rf2ReconstructedComplianceInverseSmoke(fixturePath)
% Compare all intermediate rows and pivots, not merely C*inverse residual.
reference = jsondecode(fileread(fixturePath)); count = 0;
for i = 1:numel(reference.cases)
    item = reference.cases(i); expected = item.expected;
    actual = rf2ReconstructedComplianceInverse(item.matrix);
    assert(strcmp(actual.status,expected.status));
    assert(isequal(actual.failed_column,expected.failed_column));
    count = count+check(actual.inverse,expected.inverse);
    count = count+check(actual.header12_23,expected.header12_23);
    assert(numel(actual.solves)==numel(expected.solves));
    for j = 1:numel(actual.solves)
        a = actual.solves{j}; e = expected.solves(j);
        assert(a.status==e.status);
        count = count+check(a.augmented,e.augmented);
        count = count+check(a.pivot_rows,e.pivot_rows);
        count = count+check(a.solution,e.solution);
    end
end
caught = false;
try
    rf2ReconstructedComplianceInverse(ones(5));
catch
    caught = true;
end
assert(caught);
report = struct('cases',numel(reference.cases),'exact_binary64_values',count, ...
    'matlab_version',version,'scope','Synthetic Python/MATLAB solver parity; no native equilibrium claim');
disp(jsonencode(report));
end

function count = check(actual,expected)
assert(numel(actual)==numel(expected));
if ~isempty(actual)
    assert(isequal(typecast(actual(:),'uint64'),typecast(expected(:),'uint64')), ...
        'rf2:ComplianceSmoke','Binary64 solver trace differs from Python');
end
count = numel(actual);
end
