function report = rf2NativeCoreLookupSmoke(tgmPath, sourcePath, nativePath)
%RF2NATIVECORELOOKUPSMOKE Verify the codec and Runtime52 through MATLAB.
file = fopen(tgmPath, 'r');
assert(file >= 0, 'Cannot open the native R1 TGM fixture.');
cleanup = onCleanup(@() fclose(file));
bytes = fread(file, [1, inf], '*uint8');
original = jsondecode(fileread(sourcePath));
native = jsondecode(fileread(nativePath));

payload = rf2NativeCore('decodeTgmPayload', bytes);
assert(isequal(payload.axisCounts, [5, 3, 4]));
roundtrip = rf2NativeCore('encodeTgmPayload', bytes, payload);
assert(isequal(bytes, roundtrip));

prepared = rf2NativeCore('prepareLookup', bytes);
assert(isequal(prepared.axes, payload.axes));
assert(isequal(size(prepared.runtime52), [52, 60]));
assert(sameWords(prepared.runtime52, single(original.table.')));
point = [native.inputs.GaugePressure; native.inputs.CarcassTemperature; ...
    native.inputs.RotationSquared];
query = rf2NativeCore('queryLookup', prepared.runtime52, prepared.axes, [point point]);
assert(sameWords(query.runtime52(:,1), query.runtime52(:,2)));
assert(sameWords(query.runtime52(:,1), single(native.native(:))));

try
    invalid = rf2NativeCore('queryLookup', prepared.runtime52, prepared.axes, [-1; point(2:3)]);
    error('rf2:native:SmokeFailure', 'Accepted a query outside the stored grid.');
catch cause
    assert(strcmp(cause.identifier, 'rf2:native:LookupRange'), ...
        'Expected out-of-grid error, received %s.', cause.identifier);
end
payload.lookup(65:72) = uint8([0 0 0 0 0 0 248 127]); % little-endian quiet NaN
diagnostic = rf2NativeCore('encodeTgmPayload', bytes, payload);
try
    invalid = rf2NativeCore('prepareLookup', diagnostic);
    error('rf2:native:SmokeFailure', 'Accepted a nonfinite lookup for runtime.');
catch cause
    assert(strcmp(cause.identifier, 'rf2:native:Lookup'), ...
        'Expected nonfinite lookup error, received %s.', cause.identifier);
end
report = struct('tgmBytes', numel(bytes), 'preparedWords', numel(prepared.runtime52), ...
    'nativeQueryWords', numel(native.native));
end

function yes = sameWords(actual, expected)
yes = isequal(size(actual), size(expected)) && ...
    isequal(typecast(actual(:), 'uint8'), typecast(expected(:), 'uint8'));
end
