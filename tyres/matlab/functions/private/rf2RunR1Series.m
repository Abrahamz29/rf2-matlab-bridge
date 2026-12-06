function [result, bericht] = rf2RunR1Series(tgm, programme, options)
%RF2RUNR1SERIES Bind the prepared R1 data and run one resident MEX series.
preparationTimer = tic;
allowed = {'backend','nativeLibrary','pythonExecutable','preparedSeries', ...
    'returnTrajectory','returnFinalState','firstSample'};
unknown = setdiff(fieldnames(options),allowed);
if ~isempty(unknown)
    error('tyreTest:Option','Unsupported native R1 option: %s',strjoin(unknown,', '));
end
if ~isfield(options,'nativeLibrary') || ~isscalar(string(options.nativeLibrary)) || ...
        ~isfile(string(options.nativeLibrary))
    error('tyreTest:NativeSeries','Set nativeLibrary to the built rf2NativeCore MEX file.');
end
[ok, library] = fileattrib(options.nativeLibrary);
if ~ok, error('tyreTest:NativeSeries','Cannot resolve the selected MEX file.'); end
[folder, name, extension] = fileparts(library.Name);
if ~strcmp(name,'rf2NativeCore') || ~strcmp(extension,['.' mexext])
    error('tyreTest:NativeSeries','Expected the rf2NativeCore MEX file for this MATLAB platform.');
end
[~,~,endian] = computer;
if ~strcmp(endian,'L')
    error('tyreTest:NativeSeries','The prepared R1 layout requires little-endian MATLAB.');
end
if isfield(options,'firstSample')
    validateattributes(options.firstSample,{'numeric'},{'scalar','integer','>=',1,'<=',1000000});
end
[prepared,cacheHit] = bindSeries(tgm,programme,options);
model = prepared.model;
cases = reshape(prepared.cases,size(programme));
if isfield(options,'firstSample') && any([cases.firstSample] ~= options.firstSample)
    error('tyreTest:NativeSeries','Prepared series uses a different first summary sample.');
end
mexOptions = struct();
for field = {'returnTrajectory','returnFinalState'}
    key = field{1};
    if isfield(options,key)
        validateattributes(options.(key),{'logical'},{'scalar'});
        mexOptions.(key) = options.(key);
    end
end
if ~strcmpi(which('rf2NativeCore'),library.Name)
    originalPath = path;
    restorePath = onCleanup(@() path(originalPath));
    addpath(folder,'-begin');
end
if ~strcmpi(which('rf2NativeCore'),library.Name)
    error('tyreTest:NativeSeries','MATLAB resolved a different rf2NativeCore MEX file.');
end
preparationSeconds = toc(preparationTimer);
runTimer = tic;
result = rf2NativeCore('runR1Series',model,cases,mexOptions);
mexSeconds = toc(runTimer);
limitations = {'R1 on dry flat ground at 2400 Hz.', ...
    'Target load and free rolling use the reconstructed dynamic hub controller.'};
for k = 1:numel(result)
    result(k).programme = prepared.resolvedProgrammes(k);
    result(k).model.sourceTgm = char(tgm);
    result(k).model.calculatedPreparation = [];
    result(k).model.semanticAdmission = [];
    result(k).limitations = limitations;
    result(k).coordinates = struct( ...
        'force','Contact force in native world xyz. x is lateral and y is up.', ...
        'torque','Contact torque in native world xyz about the ring center.', ...
        'hub_reaction','Post-coupling reactions in world xyz at the hub.', ...
        'sample','Post-step state at time_s and hub motion at hub_time_s.');
    result(k).timing.matlab_preparation_seconds = preparationSeconds;
    result(k).timing.matlab_preparation_cache_hit = cacheHit;
    result(k).timing.matlab_mex_seconds = mexSeconds;
    result(k).timing.matlab_series_case_count = numel(result);
    bericht(k) = struct('status',result(k).status,'backend',result(k).backend, ...
        'nativeOnly',result(k).native_only,'timings',result(k).timing, ...
        'modelProvenance',result(k).model,'programme',result(k).programme, ...
        'testedScope',{limitations},'limitations',{limitations}); %#ok<AGROW>
end
bericht = reshape(bericht,size(programme));
end

function [prepared, hit] = bindSeries(tgm,programme,options)
persistent cached
requested = canonical(programme);
sourceSha = fileDigest(tgm);
key = struct('sourceSha',sourceSha,'requested',requested,'packageSha','', ...
    'pythonExecutable','','firstSample',1);
if isfield(options,'preparedSeries')
    packageBytes = readBytes(options.preparedSeries);
    key.packageSha = byteDigest(packageBytes);
elseif isfield(options,'pythonExecutable')
    key.pythonExecutable = char(options.pythonExecutable);
end
if isfield(options,'firstSample'), key.firstSample = double(options.firstSample); end
hit = ~isempty(cached) && isequal(cached.key,key);
if hit
    prepared = cached.prepared;
    return
end
if isfield(options,'preparedSeries')
    prepared = jsondecode(native2unicode(typecast(packageBytes,'uint8').','UTF-8'));
else
    prepared = prepare(tgm,programme,options);
end
if ~isfield(prepared,'requestProgramme') || ...
        ~isequal(requested,canonical(prepared.requestProgramme))
    error('tyreTest:NativeSeries','Prepared programmes differ from the requested series.');
end
if ~strcmpi(sourceSha,prepared.model.sourceSha256)
    error('tyreTest:NativeSeries','Prepared series belongs to a different source TGM.');
end
prepared.model = decodeFields(prepared.model);
prepared.model.lookupAxes = arrayfun(@decodeArray, ...
    reshape(prepared.model.lookupAxes,1,[]),'UniformOutput',false);
prepared.cases = arrayfun(@decodeFields,prepared.cases);
cached = struct('key',key,'prepared',prepared);
end

function value = canonical(programmes)
if ~isstruct(programmes)
    error('tyreTest:NativeSeries','Prepared programmes must use the MATLAB series field layout.');
end
value = jsonencode(orderfields(reshape(programmes,1,[])));
end

function result = decodeFields(value)
result = value;
fields = fieldnames(value);
for k = 1:numel(fields)
    key = fields{k};
    item = value.(key);
    if isstruct(item) && isscalar(item) && all(isfield(item,{'dtype','shape','data'}))
        result.(key) = decodeArray(item);
    end
end
end

function result = decodeArray(descriptor)
bytes = matlab.net.base64decode(descriptor.data);
validateattributes(descriptor.shape,{'double'},{'vector','numel',2,'integer','nonnegative'});
types = {'double','single','uint8','uint16','uint32','uint64'};
if ~ismember(descriptor.dtype,types)
    error('tyreTest:NativeSeries','Invalid prepared array class.');
end
result = reshape(typecast(bytes(:),descriptor.dtype),descriptor.shape(:).');
end

function package = prepare(tgm, programme, options)
root = fileparts(fileparts(fileparts(fileparts(fileparts(mfilename('fullpath'))))));
script = fullfile(root,'tyres','tools','prepare_r1_mex_series.py');
if isfield(options,'pythonExecutable')
    python = char(options.pythonExecutable);
else
    environment = pyenv;
    python = char(environment.Executable);
end
if isempty(python) || ~isfile(python)
    error('tyreTest:Python','Set options.pythonExecutable or supply a preparedSeries file.');
end
inputPath = [tempname '.json'];
outputRoot = tempname;
outputPath = [outputRoot '.json'];
cleanup = onCleanup(@() removeTemporary(inputPath,outputPath,[outputRoot '.preparation.json']));
request = struct('model',char(tgm));
request.programme = programme;
file = fopen(inputPath,'w','n','UTF-8');
if file < 0, error('tyreTest:IO','Cannot create the native preparation request.'); end
closeFile = onCleanup(@() fclose(file));
fprintf(file,'%s\n',jsonencode(request));
clear closeFile;
paths = {python,script,inputPath,outputPath};
for k = 1:numel(paths)
    if any(ismember(paths{k},[newline char(13) '"' '%' '!' '&' '|' '<' '>' '^' char(96) '$']))
        error('tyreTest:Path','Unsupported shell character in a native preparation path.');
    end
end
command = sprintf('"%s" "%s" --input "%s" --output "%s"',paths{:});
if isfield(options,'firstSample')
    command = [command sprintf(' --first-sample %u',uint32(options.firstSample))];
end
[status,message] = system(command);
if status ~= 0 || ~isfile(outputPath)
    error('tyreTest:NativeSeries','R1 preparation failed (%d).\n%s',status,message);
end
package = jsondecode(fileread(outputPath));
end

function digest = fileDigest(path)
digest = byteDigest(readBytes(path));
end

function bytes = readBytes(path)
file = fopen(path,'rb');
if file < 0, error('tyreTest:IO','Cannot read a native series input file.'); end
cleanup = onCleanup(@() fclose(file));
bytes = fread(file,Inf,'*int8');
end

function digest = byteDigest(bytes)
hash = java.security.MessageDigest.getInstance('SHA-256');
hash.update(bytes);
digest = lower(reshape(dec2hex(typecast(hash.digest(),'uint8'),2).',1,[]));
end

function removeTemporary(varargin)
for k = 1:nargin
    if isfile(varargin{k}), delete(varargin{k}); end
end
end
