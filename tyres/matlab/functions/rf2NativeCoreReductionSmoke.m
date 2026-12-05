function report = rf2NativeCoreReductionSmoke(fixturePath)
%RF2NATIVECOREREDUCTIONSMOKE Compare MEX outputs with retained Sport225 words.
% Generate the inputs and expected outputs with verify_rf2_native_reduction.py.
file = fopen(fixturePath, 'r', 'ieee-le');
assert(file >= 0, 'Cannot open the native reduction fixture.');
fileCleanup = onCleanup(@() fclose(file));
mass = fread(file, 1, '*double');
step = fread(file, 1, '*double');
observations = fread(file, [6, 5], '*double');
expectedCompliance = fread(file, [6, 6], '*double').';
expectedInverse = fread(file, [6, 6], '*double').';
expectedPacked = fread(file, [1, 12], '*double');
pairs = fread(file, [2, 10], '*double');
expectedVolume = fread(file, [1, 4], '*double');
stations = fread(file, 1, '*uint32');
samples = reshape(fread(file, 260 * double(stations), '*double'), ...
    [2, 13, 10, double(stations)]);
expectedD = reshape(fread(file, 156 * double(stations), '*single'), ...
    [13, 12, double(stations)]);
sections = fread(file, 1, 'uint32=>double');
profile = fread(file, [2, double(stations)], '*double');
raw = reshape(fread(file, 520 * double(stations), '*double'), ...
    [4, 13, double(stations), 10]);
headers = fread(file, [16, 2], '*double');
expectedR = fread(file, [1, 16], '*double');
assert(isempty(fread(file, 1)), 'Unexpected trailing fixture data.');

reduction = rf2NativeCore('reduceStructure', mass, observations);
assert(sameWords(reduction.compliance, expectedCompliance));
assert(sameWords(reduction.inverse, expectedInverse));
assert(sameWords(reduction.packedInverse, expectedPacked));
volume = rf2NativeCore('fitVolume', pairs);
assert(~volume.usedFallback && sameWords(volume.coefficients, expectedVolume));
d = rf2NativeCore('reducePatchD', samples, step);
assert(isa(d, 'single') && sameWords(d, expectedD));
patch = rf2NativeCore('reducePatchCase', profile, sections, raw, headers, pairs, step);
assert(sameWords(patch.patchR, expectedR) && sameWords(patch.patchD, expectedD));
try
    singular = rf2NativeCore('reduceStructure', mass, zeros(6,5));
    error('rf2:native:SmokeFailure', 'Accepted a singular compliance matrix.');
catch cause
    assert(strcmp(cause.identifier, 'rf2:native:Singular'), ...
        'Expected singular compliance error, received %s.', cause.identifier);
end
report = struct('matrixAndVolumeBitwise', true, 'patchDFloat32Words', numel(d), ...
    'patchCompletedCaseBitwise', true);
end

function yes = sameWords(actual, expected)
yes = isequal(size(actual), size(expected)) && ...
    isequal(typecast(actual(:), 'uint8'), typecast(expected(:), 'uint8'));
end
