% Callable MATLAB boundary smoke; invoke from repository root with run(...).
root = fileparts(fileparts(fileparts(mfilename('fullpath'))));
addpath(fullfile(root,'tyres','matlab','functions'));
tgm = fullfile(root,'tyres','cache','tgm','BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm');
dll = fullfile(root,'tyres','output','tyretest-native-20261206','rf2_native_core.dll');
python = fullfile(getenv('LOCALAPPDATA'),'Python','pythoncore-3.14-64','python.exe');
opts = struct('pythonExecutable',python,'backend','hybrid_c_bristle','nativeLibrary',dll);
[r,bericht] = tyreTest(struct('sourceTgm',tgm),struct('steps',16),opts);
expected = jsondecode(fileread(fullfile(root,'tyres','output','reconstruction', ...
    'tyretest-bridge-parity-20261206-final','cold45-hybrid.json')));
assert(strcmp(r.status,'completed') && r.steps==16 && ~r.native_only);
assert(isequal(r.result,expected.result));
assert(isequal(r.final_state,expected.final_state));
assert(r.native.bristle_branches.activation>0);
assert(r.timing.matlab_process_seconds>=r.timing.solve_and_collect_seconds);
assert(strcmp(bericht.backend,r.backend) && ~bericht.nativeOnly);
assert(isequal(bericht.timings,r.timing) && isequal(bericht.modelProvenance,r.model));
rejected = false;
try
    tyreTest(struct('sourceTgm',tgm,'runtimeReady',false),struct('steps',1),opts);
catch exception
    rejected = strcmp(exception.identifier,'tyreTest:IncompleteModel');
end
assert(rejected,'Structural-only build must not be accepted as a runtime model.');
opts.backend = 'hybrid_c_primitives';
[primitives,primitiveReport] = tyreTest(tgm,struct('steps',16),opts);
assert(isequal(primitives.result,r.result) && isequal(primitives.final_state,r.final_state));
assert(primitives.native.kernel_calls.gas==16);
assert(primitives.native.kernel_calls.ring_integration==16);
assert(strcmp(primitiveReport.backend,'hybrid_c_primitives'));
target = fullfile(root,'tyres','output','reconstruction','tyretest-matlab-smoke-20261206.json');
fid = fopen(target,'w','n','UTF-8');
assert(fid>=0);
guard = onCleanup(@() fclose(fid));
fprintf(fid,'%s\n',jsonencode(r));
clear guard;
fprintf('tyreTest MATLAB smoke passed: 16 hybrid steps, all returned arrays exact.\n');
