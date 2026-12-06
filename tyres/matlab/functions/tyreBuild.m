function [model, bericht] = tyreBuild(tgm, lastfaelle, options)
%TYREBUILD Compute the admitted fresh-source QSA structural stage.
% model = tyreBuild(tgm, struct('kind','qsa_structure'), ...
%     struct('maxSteps',100,'maxSeconds',120))
% [model, bericht] also returns diagnostics and artifact/source references.
% options.resumeCheckpoint continues a verified fresh-source checkpoint;
% maxSteps is an additional per-call budget, structuralSteps is cumulative.
% This transitional engine initializes from TGM construction, calibrates the
% timestep and runs the five structural cases in serial native order. Stored
% LookupData is ignored. RuntimeReady remains false: Patch/lookup generation
% and a complete runtime Brush-model build are not implemented here.
% Currently admitted: Sport225 singleton construction, including a TGM with
% its LookupData removed. Limits apply between steps, not inside preparation.
arguments
    tgm (1,1) string
    lastfaelle (1,1) struct
    options (1,1) struct = struct()
end
if ~isfield(lastfaelle,'kind') || string(lastfaelle.kind) ~= "qsa_structure"
    error('tyreBuild:UnsupportedScope', ...
        'Use lastfaelle.kind=qsa_structure. Complete Brush generation is not available.');
end
if ~isequal(fieldnames(lastfaelle), {'kind'})
    error('tyreBuild:UnsupportedCases', 'Only kind is accepted; the admitted TGM defines the QSA point.');
end
allowed = {'maxSteps','maxSeconds','pythonExecutable','outputDirectory','resumeCheckpoint', ...
    'axisymmetricEngine','axisymmetricLibrary','fullStructuralEngine'};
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
request = struct('tgm',info.Name,'kind','qsa_structure', ...
    'maxSteps',getOption(options,'maxSteps',100), ...
    'maxSeconds',getOption(options,'maxSeconds',120));
validateattributes(request.maxSteps, {'numeric'}, {'scalar','integer','>=',1,'<=',1000000});
validateattributes(request.maxSeconds, {'numeric'}, {'scalar','finite','>=',1,'<=',86400});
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
script = fullfile(root,'tyres','tools','tyre_build_cli.py');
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
