function result = rf2ReadReconstructedLookup(jsonPath)
%RF2READRECONSTRUCTEDLOOKUP Load a partial, evidenced 52-field lookup artifact.
% No solver or interpolation runs here. Source axes and query are unchanged.
arguments
    jsonPath (1,1) string
end
fid = fopen(jsonPath, 'rb');
assert(fid >= 0, 'rf2:LookupOpen', 'Cannot open %s', jsonPath);
cleanup = onCleanup(@() fclose(fid));
sourceBytes = fread(fid, Inf, '*uint8');
document = jsondecode(native2unicode(sourceBytes', 'UTF-8'));
required = {'schema_version','axes','axis_units','axis_order','status', ...
    'query','table','samples','evidence','scope','source_sha256'};
assert(all(isfield(document, required)), 'rf2:LookupSchema', ...
    'Missing reconstructed lookup metadata; regenerate with build_runtime_table.py.');
assert(document.schema_version == 1, 'rf2:LookupSchema', 'Unsupported schema version.');
assert(strcmp(document.status, 'partial_reconstruction'), 'rf2:LookupStatus', ...
    'Expected an explicitly partial reconstruction artifact.');
axisKeys = {'GaugePressure','CarcassTemperature','RotationSquared'};
assert(all(isfield(document.axes, axisKeys)), 'rf2:LookupAxes', 'Missing axes.');
assert(all(isfield(document.axis_units, axisKeys)), 'rf2:LookupAxes', 'Missing axis units.');
assert(strcmp(document.axis_order, 'GaugePressure -> CarcassTemperature -> RotationSquared'), ...
    'rf2:LookupAxes', 'Unsupported axis ordering.');
pointCount = 1;
for k = 1:numel(axisKeys)
    values = document.axes.(axisKeys{k});
    assert(isnumeric(values) && isvector(values) && ~isempty(values) && ...
        all(isfinite(values)) && all(diff(values) > 0), ...
        'rf2:LookupAxes', 'Invalid declared axis %s', axisKeys{k});
    pointCount = pointCount * numel(values);
end
table = document.table;
assert(isnumeric(table) && isequal(size(table), [pointCount 52]) && all(isfinite(table), 'all'), ...
    'rf2:LookupTable', 'Expected finite grid-points by 52 table.');
assert(numel(document.samples) == 7 && all(isfield(document.samples, {'index','fraction'})), ...
    'rf2:LookupSamples', 'Expected seven source-node samples.');
for k = 1:7
    sample = document.samples(k);
    assert(isscalar(sample.index) && isfinite(sample.index) && sample.index >= 0 && ...
        fix(sample.index) == sample.index && isscalar(sample.fraction) && ...
        isfinite(sample.fraction) && sample.fraction >= 0 && sample.fraction <= 1, ...
        'rf2:LookupSamples', 'Invalid zero-based source-node sample.');
end
runtime52 = single(table);
assert(all(isfinite(runtime52), 'all') && isequal(double(runtime52), table), ...
    'rf2:LookupPrecision', 'Runtime table values must be exactly representable as float32.');
result = struct;
result.document = document;
result.runtime52 = runtime52;
result.header24 = runtime52(:, 1:24);
result.node7 = permute(reshape(runtime52(:, 25:52), pointCount, 4, 7), [1 3 2]);
result.axes = document.axes;
result.axisUnits = document.axis_units;
result.query = document.query;
result.samplesZeroBased = document.samples;
result.status = document.status;
result.scope = document.scope;
result.evidence = document.evidence;
result.sourceJsonBytes = sourceBytes;
result.sourceJsonPath = jsonPath;
result.nodeComponentOrder = ["profile_component_0", "profile_component_1", ...
    "direction_component_0", "direction_component_1"];
result.nodeComponentUnits = ["m", "m", "dimensionless", "dimensionless"];
end
