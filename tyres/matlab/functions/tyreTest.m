function [result, bericht] = tyreTest(model, programme, options)
%TYRETEST Coupled transient R1 runtime with explicit reference/hybrid backend.
% result = tyreTest(tgmPath, struct('steps',16), options)
% [result, bericht] additionally returns timing, backend, scope and provenance.
% model may alternatively be a struct with a sourceTgm field.
% options.pythonExecutable is an existing Python executable; otherwise the
% executable configured through pyenv is used. backend defaults to
% 'python_reference'. The 'hybrid_c_bristle', 'hybrid_c_primitives' and
% 'hybrid_c_patch' backends require nativeLibrary, a manifest-verified DLL
% produced by build_rf2_native_core.py. 'hybrid_c_patch' also computes the
% prepared contact half-load in C.
%
% Programme units are SI: nominal_radius_m, deflection_m (UI radius minus
% prescribed hub height), longitudinal_velocity_m_s, slip_ratio (UI nominal
% slip), gauge_pressure_pa, gas_temperature_k (uniform initial temperature),
% thermal_enabled, wear_enabled, rigid_ring_enabled, steps. Default scene:
% 20 m/s, .325 m radius, .045 m UI deflection, .25 slip, 150000 Pa, 298.15 K.
% Only the pinned R1 TGM and dry flat straight motion at 2400 Hz are supported.
% Outputs include native xyz force/torque histories and coupled state. This
% interim implementation runs one Python process and supports C lookup,
% ring, gas, contact load and bristle calculations.
arguments
    model
    programme (1,1) struct = struct()
    options (1,1) struct = struct()
end
if isstruct(model)
    if ~isscalar(model) || ~isfield(model,'sourceTgm')
        error('tyreTest:Model','Model struct requires sourceTgm.');
    end
    if isfield(model,'runtimeReady') && ~isequal(model.runtimeReady,true)
        error('tyreTest:IncompleteModel','This build artifact is not runtime-ready; tyreTest cannot consume a structural-only build.');
    end
    model = model.sourceTgm;
end
if ~(ischar(model) || (isstring(model) && isscalar(model))) || ~isfile(model)
    error('tyreTest:Model','An existing TGM path is required.');
end
allowed = {'backend','nativeLibrary','pythonExecutable'};
unknown = setdiff(fieldnames(options),allowed);
if ~isempty(unknown)
    error('tyreTest:Option','Unsupported option: %s',strjoin(unknown,', '));
end
if isfield(options,'pythonExecutable')
    executable = char(options.pythonExecutable);
    options = rmfield(options,'pythonExecutable');
else
    environment = pyenv;
    executable = char(environment.Executable);
end
if isempty(executable) || ~isfile(executable)
    error('tyreTest:Python','Set options.pythonExecutable to an existing Python executable or configure pyenv.');
end
root = fileparts(fileparts(fileparts(fileparts(mfilename('fullpath')))));
script = fullfile(root,'tyres','tools','tyre_test_runtime.py');
inputPath = [tempname '.json'];
outputPath = [tempname '.json'];
cleanup = onCleanup(@() removeTemporary(inputPath,outputPath));
request = struct('model',char(model),'programme',programme,'options',options);
fid = fopen(inputPath,'w','n','UTF-8');
if fid < 0
    error('tyreTest:IO','Cannot create temporary request file.');
end
try
    fprintf(fid,'%s',jsonencode(request));
catch exception
    fclose(fid);
    rethrow(exception);
end
fclose(fid);
% Paths are the only shell arguments. Reject shell expansion/control syntax
% rather than interpolating model/programme data into a command.
paths = {executable,script,inputPath,outputPath};
for k = 1:numel(paths)
    if any(ismember(paths{k},[char(10) char(13) '"' '%' '!' '&' '|' '<' '>' '^' char(96) '$']))
        error('tyreTest:Path','Shell control characters in executable/workspace/temp path are unsupported.');
    end
end
command = sprintf('"%s" "%s" --input "%s" --output "%s"',paths{:});
started = tic;
[status,message] = system(command);
elapsed = toc(started);
if status ~= 0 || ~isfile(outputPath)
    error('tyreTest:Runtime','Runtime failed (%d):\n%s',status,message);
end
result = jsondecode(fileread(outputPath));
result.timing.matlab_process_seconds = elapsed;
result.timing.matlab_process_includes_startup_and_json = true;
if nargout > 1
    bericht = struct('status',result.status,'backend',result.backend, ...
        'nativeOnly',result.native_only,'timings',result.timing, ...
        'modelProvenance',result.model,'programme',result.programme, ...
        'testedScope',{{'Pinned R1 TGM; dry flat ground; prescribed straight motion; 2400 Hz.', ...
        'Three cold16 cases and one warm256 source/reference integration gate.'}}, ...
        'limitations',{result.limitations});
end
end

function removeTemporary(varargin)
for k = 1:nargin
    if isfile(varargin{k})
        delete(varargin{k});
    end
end
end
