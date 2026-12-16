function [model, bericht] = tyreBuild(tgm, lastfaelle, options)
%TYREBUILD Compute QSA results from the source TGM geometry and materials.
% model = tyreBuild(tgm, struct('kind','qsa_structure'), ...
%     struct('maxSteps',100,'maxSeconds',120))
% [model, bericht] also returns diagnostics and artifact/source references.
% options.resumeCheckpoint continues a verified fresh-source checkpoint;
% maxSteps is an additional per-call budget, structuralSteps is cumulative.
% For finite grids maxSteps can reach 10000000. axisymmetricStepLimit
% controls only symmetric structure tests (60000..4800000).
% Fast defaults to 1200000. A regular Fast structure can resume with an explicit higher limit.
% kind='qsa_grid_structure' computes all five structural cases for each
% TGM grid point using options.nativeLibrary and supports the same resume.
% kind='qsa_full' also runs all Patch tests and attempts calculated TGM export.
% It requires options.nativeLibrary from build_rf2_native_core.py. A bounded
% full build can resume from options.resumeFull=model.resultFile. Its default
% budget is six hours, including structure and the Patch stages. A finite
% grid can start Patch from a complete qsa_grid_structure result.
% A regular Fast resume can set structureResumeTimeScaleFactor for its
% active Fy/My test after 120000 steps, using a factor in (0.25,1].
% structureResumeStepLimit can also raise the limit for that test.
% Finite grids default to four workers in each non-axisymmetric phase.
% options.structureWorkers and options.patchWorkers accept 1..64 for Fast,
% subject to the native library and CPU limits. Ultra-Fast accepts 1..8.
% For a full Windows build, options.physicalCores limits the solver process
% to these physical cores. Worker counts above it select SMT siblings.
% options.shortPatchConfirmation=true enables verified 20/40-step checks for Ultra-Fast predictions.
% It defaults to false. An unavailable short-test encoder leaves the 100-step check in use.
% options.patchCaseParallel=true lets reference and fast run concurrent C Patch cases.
% Ultra-Fast uses this option to prepare static candidates on spare C-worker lanes.
% options.patchPrefetchWorkers sets the Ultra-Fast background lane count (1..4).
% The actual predecessor state must confirm a parallel result before publication.
% For qsa_full, options.solveMode accepts 'reference' (default), 'fast',
% or 'ultra_fast'.
% Fast uses native source preparation and retains regular C integration.
% Ultra-fast is experimental. It proposes structural and contact equilibria
% and checks them with the native solver. Its calculated lookup may differ
% from the reference. Both modes use the reference path on a singleton. The model
% and bericht report solveModeRequested, solveModeEffective and
% solveModeFallbackReason (empty when the requested mode runs).
% A singleton may produce a diagnostic TGM. A finite
% calculated lookup reports lookupReady=true separately from runtimeReady.
arguments
    tgm (1,1) string
    lastfaelle (1,1) struct
    options (1,1) struct = struct()
end
if ~isfield(lastfaelle,'kind') || ~isscalar(string(lastfaelle.kind)) || ...
        ~any(string(lastfaelle.kind) == ["qsa_structure","qsa_grid_structure","qsa_full"])
    error('tyreBuild:UnsupportedScope', ...
        'Use lastfaelle.kind=qsa_structure, qsa_grid_structure or qsa_full.');
end
if ~isequal(fieldnames(lastfaelle), {'kind'})
    error('tyreBuild:UnsupportedCases', 'Only kind is accepted. The TGM defines the QSA axes.');
end
allowed = {'maxSteps','maxSeconds','pythonExecutable','outputDirectory','resumeCheckpoint', ...
    'axisymmetricEngine','axisymmetricLibrary','fullStructuralEngine'};
kind = string(lastfaelle.kind);
fullBuild = kind == "qsa_full";
gridStructure = kind == "qsa_grid_structure";
if fullBuild
    allowed = [setdiff(allowed,{'resumeCheckpoint'}), ...
        {'nativeLibrary','resumeFull','patchWorkers','structureWorkers','solveMode', ...
        'patchCaseParallel','patchPrefetchWorkers','shortPatchConfirmation','axisymmetricStepLimit','physicalCores', ...
        'patchTimeScaleFactor','structureResumeTimeScaleFactor','structureResumeStepLimit'}];
elseif gridStructure
    allowed = {'maxSteps','maxSeconds','pythonExecutable','outputDirectory', ...
        'resumeCheckpoint','nativeLibrary','structureWorkers','axisymmetricStepLimit'};
end
if (fullBuild || gridStructure) && ~isfield(options,'nativeLibrary')
    error('tyreBuild:MissingLibrary','%s requires options.nativeLibrary.',kind);
end
unknown = setdiff(fieldnames(options), allowed);
if ~isempty(unknown)
    error('tyreBuild:UnknownOption','Unknown option: %s',unknown{1});
end
root = fileparts(fileparts(fileparts(fileparts(mfilename('fullpath')))));
if ~isfile(tgm)
    error('tyreBuild:MissingTgm','TGM does not exist: %s',tgm);
end
[ok, info] = fileattrib(tgm);
if ~ok, error('tyreBuild:MissingTgm','Cannot resolve TGM path.'); end
defaultSteps = 100;
stepCeiling = 1000000;
defaultSeconds = 120;
if fullBuild || gridStructure
    defaultSteps = 1000000;
    stepCeiling = 10000000;
    defaultSeconds = 21600;
end
request = struct('tgm',info.Name,'kind',char(kind), ...
    'maxSteps',getOption(options,'maxSteps',defaultSteps), ...
    'maxSeconds',getOption(options,'maxSeconds',defaultSeconds));
validateattributes(request.maxSteps, {'numeric'}, {'scalar','integer','>=',1,'<=',stepCeiling});
validateattributes(request.maxSeconds, {'numeric'}, {'scalar','finite','>=',1,'<=',86400});
% Keep the step budget an integer in JSON, including the default 1000000.
request.maxSteps = uint32(request.maxSteps);
if isfield(options,'axisymmetricEngine')
    engine = string(options.axisymmetricEngine);
    if ~isscalar(engine) || ~any(engine == ["python","native"])
        error('tyreBuild:UnsupportedEngine','axisymmetricEngine must be python or native.');
    end
    request.axisymmetricEngine = char(engine);
end
if isfield(options,'fullStructuralEngine')
    engine = string(options.fullStructuralEngine);
    if ~isscalar(engine) || ~any(engine == ["step","block"])
        error('tyreBuild:UnsupportedEngine','fullStructuralEngine must be step or block.');
    end
    request.fullStructuralEngine = char(engine);
end
if isfield(options,'axisymmetricLibrary')
    library = string(options.axisymmetricLibrary);
    if ~isscalar(library) || ~isfile(library)
        error('tyreBuild:MissingLibrary','axisymmetricLibrary must be an existing library file.');
    end
    [ok, libraryInfo] = fileattrib(library);
    if ~ok, error('tyreBuild:MissingLibrary','Cannot resolve library.'); end
    request.axisymmetricLibrary = libraryInfo.Name;
end
if fullBuild || gridStructure
    request.nativeLibrary = existingFile(options.nativeLibrary,'nativeLibrary');
    if isfield(options,'axisymmetricStepLimit')
        validateattributes(options.axisymmetricStepLimit,{'numeric'},{'scalar','integer','>=',60000,'<=',4800000});
        request.axisymmetricStepLimit = uint32(options.axisymmetricStepLimit);
    end
    if isfield(options,'structureWorkers')
        validateattributes(options.structureWorkers,{'numeric'},{'scalar','integer','>=',1,'<=',64});
        request.structureWorkers = uint32(options.structureWorkers);
    end
end
if fullBuild
    if isfield(options,'solveMode')
        mode = options.solveMode;
        if ~(isStringScalar(mode) || (ischar(mode) && isrow(mode))) || ...
                ~any(strcmp(mode,{'reference','fast','ultra_fast'}))
            error('tyreBuild:UnsupportedSolveMode','solveMode must be reference, fast or ultra_fast.');
        end
        request.solveMode = char(mode);
    end
    if isfield(options,'patchWorkers')
        validateattributes(options.patchWorkers,{'numeric'},{'scalar','integer','>=',1,'<=',64});
        request.patchWorkers = uint32(options.patchWorkers);
    end
    if isfield(options,'patchTimeScaleFactor')
        validateattributes(options.patchTimeScaleFactor,{'numeric'},{'scalar','finite','>',0,'<=',1});
        if ~isfield(request,'solveMode') || ~strcmp(request.solveMode,'fast')
            error('tyreBuild:UnsupportedPatchTimeScale','patchTimeScaleFactor requires solveMode=fast.');
        end
        request.patchTimeScaleFactor = double(options.patchTimeScaleFactor);
    end
    if isfield(options,'structureResumeTimeScaleFactor')
        validateattributes(options.structureResumeTimeScaleFactor,{'numeric'},{'scalar','real','finite','>',0.25,'<=',1});
        if ~isfield(request,'solveMode') || ~strcmp(request.solveMode,'fast') || ~isfield(options,'resumeFull')
            error('tyreBuild:UnsupportedStructureTimeScale', ...
                'structureResumeTimeScaleFactor requires a regular Fast resumeFull.');
        end
        request.structureResumeTimeScaleFactor = double(options.structureResumeTimeScaleFactor);
    end
    if isfield(options,'structureResumeStepLimit')
        validateattributes(options.structureResumeStepLimit,{'numeric'},{'scalar','integer','>=',300100,'<=',10000000});
        if ~isfield(request,'structureResumeTimeScaleFactor') || mod(options.structureResumeStepLimit,100) ~= 0
            error('tyreBuild:UnsupportedStructureStepLimit', ...
                'structureResumeStepLimit must be a multiple of 100 and requires structureResumeTimeScaleFactor.');
        end
        request.structureResumeStepLimit = uint32(options.structureResumeStepLimit);
    end
    if isfield(options,'physicalCores')
        validateattributes(options.physicalCores,{'numeric'},{'scalar','integer','>=',1,'<=',64});
        request.physicalCores = uint32(options.physicalCores);
    end
    if isfield(options,'shortPatchConfirmation')
        validateattributes(options.shortPatchConfirmation,{'logical'},{'scalar'});
        if ~isfield(request,'solveMode') || ~strcmp(request.solveMode,'ultra_fast')
            error('tyreBuild:UnsupportedShortConfirmation','shortPatchConfirmation requires solveMode=ultra_fast.');
        end
        request.shortPatchConfirmation = options.shortPatchConfirmation;
    end
    if isfield(options,'patchCaseParallel')
        validateattributes(options.patchCaseParallel,{'logical'},{'scalar'});
        request.patchCaseParallel = options.patchCaseParallel;
    end
    if isfield(options,'patchPrefetchWorkers')
        validateattributes(options.patchPrefetchWorkers,{'numeric'},{'scalar','integer','>=',1,'<=',4});
        if ~isfield(request,'solveMode') || ~strcmp(request.solveMode,'ultra_fast') || ...
                ~isfield(request,'patchCaseParallel') || ~request.patchCaseParallel || ...
                options.patchPrefetchWorkers >= getOption(options,'patchWorkers',4)
            error('tyreBuild:UnsupportedPrefetchWorkers', ...
                'patchPrefetchWorkers requires parallel Ultra-Fast and at least one foreground worker.');
        end
        request.patchPrefetchWorkers = uint32(options.patchPrefetchWorkers);
    end
    if isfield(options,'resumeFull')
        request.resumeFull = existingFile(options.resumeFull,'resumeFull');
    end
end
if isfield(options,'resumeCheckpoint')
    resume = string(options.resumeCheckpoint);
    if ~isscalar(resume) || ~isfolder(resume)
        error('tyreBuild:MissingCheckpoint','resumeCheckpoint must be an existing directory.');
    end
    [ok, checkpointInfo] = fileattrib(resume);
    if ~ok, error('tyreBuild:MissingCheckpoint','Cannot resolve checkpoint directory.'); end
    request.resumeCheckpoint = checkpointInfo.Name;
end
outRoot = string(getOption(options,'outputDirectory',fullfile(root,'tyres','output','tyre-build')));
if ~isfolder(outRoot), mkdir(outRoot); end
job = string(tempname(outRoot));
mkdir(job);
requestPath = fullfile(job,'request.json');
resultPath = fullfile(job,'result.json');
fid = fopen(requestPath,'w','n','UTF-8');
if fid < 0, error('tyreBuild:WriteFailed','Cannot write request.'); end
cleanup = onCleanup(@() fclose(fid));
fprintf(fid,'%s\n',jsonencode(request));
clear cleanup;
python = string(getOption(options,'pythonExecutable','python'));
if isfield(request,'solveMode') && strcmp(request.solveMode,'ultra_fast')
    script = fullfile(root,'tyres','tools','tyre_build_ultra_cli.py');
else
    script = fullfile(root,'tyres','tools','tyre_build_cli.py');
end
command = quoteArgument(python) + " " + quoteArgument(script) + ...
    " --request " + quoteArgument(requestPath) + " --out " + quoteArgument(resultPath);
[status, log] = system(command);
if status ~= 0 || ~isfile(resultPath)
    error('tyreBuild:BackendFailed','Build failed; request retained at %s.\n%s',requestPath,log);
end
model = jsondecode(fileread(resultPath));
model.resultFile = char(resultPath);
bericht = struct('runtimeReady',model.runtimeReady,'status',model.status, ...
    'engine',model.engine,'validationScope',model.validationScope, ...
    'axisymmetricEngine',model.axisymmetricEngine,'fullStructuralEngine',model.fullStructuralEngine, ...
    'limitations',{model.limitations},'structuralSteps',model.structuralSteps, ...
    'invocationSteps',model.invocationSteps,'completedTestCount',numel(model.completedTests), ...
    'latestCompletion',model.latestCompletion,'computeSeconds',model.computeSeconds, ...
    'elapsedSeconds',model.elapsedSeconds,'calibrationReused',model.calibrationReused, ...
    'references',struct('sourceTgm',model.sourceTgm,'sourceSha256',model.sourceSha256, ...
        'resultFile',char(resultPath),'documentation',fullfile(root,'docs','tyre','tyre_build_transitional.md')));
if isfield(model,'checkpointDirectory')
    bericht.references.checkpointDirectory = model.checkpointDirectory;
end
if isfield(model,'structuralController')
    bericht.structuralController = model.structuralController;
end
for diagnostic = {'structuralTiming','structuralPreparationCache','structureWorkers','axisymmetricStepLimit','structuralRecovery','cpuBudget', ...
        'patchTiming','patchWorkspace','patchInvocationSteps','patchCaseScheduling', ...
        'solveModeRequested','solveModeEffective','solveModeFallbackReason', ...
        'shortPatchConfirmationRequested','shortPatchConfirmationEffective', ...
        'shortPatchConfirmationFallbackReason','patchStartPolicy','patchTimeScaleFactor','patchTimeScaleOverride', ...
        'experimental','patchNativeWorkSteps','patchEquilibriumSelections', ...
        'structuralEquilibrium'}
    field = diagnostic{1};
    if isfield(model,field), bericht.(field) = model.(field); end
end
if fullBuild
    bericht.completedPatchTestCount = model.completedPatchTestCount;
    bericht.fullBuildSeconds = model.fullBuildSeconds;
    bericht.references.calculatedTgm = model.calculatedTgm;
    bericht.references.patchProgress = model.patchProgress;
    if isfield(model,'lookupReady')
        bericht.lookupReady = model.lookupReady;
    end
    if isfield(model,'runtime52')
        bericht.references.runtime52 = model.runtime52;
    end
end
if gridStructure
    bericht.pointCount = model.pointCount;
    bericht.currentTestIndex = model.currentTestIndex;
end
end

function path = existingFile(value,name)
value = string(value);
if ~isscalar(value) || ~isfile(value)
    error('tyreBuild:MissingFile','%s must be an existing file.',name);
end
[ok, info] = fileattrib(value);
if ~ok, error('tyreBuild:MissingFile','Cannot resolve %s.',name); end
path = info.Name;
end

function value = getOption(options, name, fallback)
if isfield(options,name), value = options.(name); else, value = fallback; end
end

function result = quoteArgument(value)
value = string(value);
if ~isscalar(value) || strlength(value)==0 || any(contains(value, ["""", newline, char(13), "%", "!", "`", "$", "&", "|", "<", ">", "^"]))
    error('tyreBuild:UnsafePath','Unsupported shell character in executable or path.');
end
result = """" + value + """";
end
