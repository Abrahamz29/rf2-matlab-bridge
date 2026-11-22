function report = rf2ReconstructedLookupSmoke(inputJson)
%RF2RECONSTRUCTEDLOOKUPSMOKE Verify source preservation and MATLAB array layout.
arguments
    inputJson (1,1) string
end
folder = string(tempname);
mkdir(folder);
cleanup = onCleanup(@() rmdir(folder,'s'));
lookup = rf2ReadReconstructedLookup(inputJson);
assert(isequal(lookup.runtime52(:,25), lookup.node7(:,1,1)));
assert(isequal(lookup.runtime52(:,52), lookup.node7(:,7,4)));
exported = rf2ExportReconstructedLookup(inputJson, fullfile(folder,'lookup.mat'), fullfile(folder,'copy.json'));
loaded = load(exported.matPath, 'lookup');
copied = rf2ReadReconstructedLookup(exported.jsonCopyPath);
assert(isequal(lookup.sourceJsonBytes, copied.sourceJsonBytes));
assert(isequal(lookup.runtime52, loaded.lookup.runtime52));
assert(isequaln(lookup.axes, loaded.lookup.axes) && isequaln(lookup.query, copied.query));
bad = lookup.document;
bad.table = bad.table(:,1:51);
badPath = fullfile(folder,'bad.json');
fid = fopen(badPath,'w'); fprintf(fid,'%s',jsonencode(bad)); fclose(fid);
caught = false;
try
    rf2ReadReconstructedLookup(badPath);
catch ex
    caught = strcmp(ex.identifier,'rf2:LookupTable');
end
assert(caught, 'rf2:Smoke', 'Malformed table was not rejected.');
report = struct('ok',true,'rows',size(lookup.runtime52,1),'columns',52, ...
    'nodes',7,'status',string(lookup.status),'sourceBytesPreserved',true);
disp(report);
end
