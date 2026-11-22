function result = rf2ExportReconstructedLookup(inputJson, outputMat, jsonCopy)
%RF2EXPORTRECONSTRUCTEDLOOKUP Export validated lookup to MAT and optional exact JSON copy.
% Derived MATLAB arrays are included with the unmodified source document.
arguments
    inputJson (1,1) string
    outputMat (1,1) string
    jsonCopy (1,1) string = ""
end
paths = [inputJson, outputMat];
if strlength(jsonCopy) > 0
    paths(end+1) = jsonCopy;
end
canonical = strings(size(paths));
for k = 1:numel(paths)
    canonical(k) = string(java.io.File(char(paths(k))).getCanonicalPath());
end
assert(numel(unique(lower(canonical))) == numel(canonical), ...
    'rf2:LookupOverwrite', 'Input and output paths must be distinct.');
lookup = rf2ReadReconstructedLookup(inputJson);
ensureParent(outputMat);
save(outputMat, 'lookup', '-v7');
if strlength(jsonCopy) > 0
    ensureParent(jsonCopy);
    fid = fopen(jsonCopy, 'wb');
    assert(fid >= 0, 'rf2:LookupOpen', 'Cannot write %s', jsonCopy);
    cleanup = onCleanup(@() fclose(fid));
    written = fwrite(fid, lookup.sourceJsonBytes, 'uint8');
    assert(written == numel(lookup.sourceJsonBytes), 'rf2:LookupWrite', 'Incomplete JSON copy.');
end
result = struct('matPath', outputMat, 'jsonCopyPath', jsonCopy, ...
    'rows', size(lookup.runtime52,1), 'columns',52, 'status',string(lookup.status));
end

function ensureParent(path)
parent = fileparts(path);
if strlength(parent) > 0 && ~isfolder(parent)
    mkdir(parent);
end
end
