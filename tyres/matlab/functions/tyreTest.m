function [result, bericht] = tyreTest(model, programme, options)
%TYRETEST Coupled transient R1 runtime with explicit reference/hybrid backend.
% result = tyreTest(tgmPath, struct('steps',16), options)
% [result, bericht] additionally returns timing, backend, scope and provenance.
% model may alternatively be a struct with a sourceTgm field. A vector of
% programme structs runs independent cases in one process, in input order.
% options.pythonExecutable is an existing Python executable; otherwise the
% executable configured through pyenv is used. With a nativeLibrary DLL,
% backend defaults to 'hybrid_c_pool'. A MEX library selects the native series.
% Without a library the backend defaults to
% 'python_reference'. The 'hybrid_c_bristle', 'hybrid_c_primitives',
% 'hybrid_c_patch', 'hybrid_c_contact', 'hybrid_c_collision' and
% 'hybrid_c_pool' backends as well as 'hybrid_c_thermal'
% require nativeLibrary, a manifest-verified DLL from build_rf2_native_core.py.
% 'hybrid_c_contact' includes contact geometry, normal load and BVH refitting.
% 'hybrid_c_collision' also computes the ordered collision candidates in C.
% 'hybrid_c_pool' also prunes and admits contacts in C.
% 'hybrid_c_thermal' adds the prepared C bristle heat and wear phases.
% 'hybrid_c_friction' adds the C WLF and pressure-factor kernels.
% 'hybrid_c_sector' executes the sector frame over the raw state in C.
% 'hybrid_c_force' also executes the entire ordered contact force phase in C.
% 'native_c_r1_series' runs the R1 series in a single rf2NativeCore MEX call.
% Pass the MEX file as options.nativeLibrary. With options.preparedSeries,
% tyreTest reuses a prepared series and executes without starting Python.
% Set options.returnTrajectory=false to return only the native summaries.
%
% Programme units are SI: nominal_radius_m, deflection_m (UI radius minus
% prescribed hub height), longitudinal_velocity_m_s, lateral_velocity_m_s,
% camber_deg, slip_ratio (UI nominal slip), gauge_pressure_pa,
% gas_temperature_k (uniform initial temperature),
% thermal_enabled, wear_enabled, rigid_ring_enabled, steps. Default scene:
% 20 m/s, .325 m radius, .045 m UI deflection, .25 slip, 150000 Pa, 298.15 K.
% Result includes contact forces and separate post-coupling hub reactions.
% goal_load_n and free_rolling opt into experimental dynamic hub motion.
% The admitted physics is the verified R1 TGM or a physically identical
% re-encoding, on dry flat ground at 2400 Hz.
% For an experimental calculated tyre, supply options.calculatedPolicy with
% cp_boundary_policy, initializer_wear_scale and rotation_counter. The
% programme must stay within the calculated TGM's stored operating grid.
% Outputs include native xyz force/torque histories and coupled state. This
% interim implementation runs one Python process and supports C lookup,
% ring, gas, contact load and bristle calculations.
arguments
    model
    programme struct = struct()
    options (1,1) struct = struct()
end
if isempty(programme) || ~isvector(programme)
    error('tyreTest:Programme','Provide one programme struct or a vector of test cases.');
end
expectedCalculated = '';
if isstruct(model)
    if ~isscalar(model) || ~isfield(model,'sourceTgm')
        error('tyreTest:Model','Model struct requires sourceTgm.');
    end
    if isfield(options,'calculatedPolicy') && isfield(model,'lookupReady') && ...
            isequal(model.lookupReady,true) && isfield(model,'calculatedTgm') && ...
            isfield(model,'calculatedTgmSha256')
        expectedCalculated = char(model.calculatedTgmSha256);
        model = model.calculatedTgm;
    elseif isfield(model,'runtimeReady') && ~isequal(model.runtimeReady,true)
        error('tyreTest:IncompleteModel','This build artifact is not runtime-ready; tyreTest cannot consume a structural-only build.');
    else
        model = model.sourceTgm;
    end
end
if ~(ischar(model) || (isstring(model) && isscalar(model))) || ~isfile(model)
    error('tyreTest:Model','An existing TGM path is required.');
end
if isfield(options,'backend')
    nativeSeries = isequal(string(options.backend),"native_c_r1_series");
else
    nativeSeries = isfield(options,'nativeLibrary') && isscalar(string(options.nativeLibrary)) && ...
        endsWith(string(options.nativeLibrary),"." + mexext,'IgnoreCase',true);
end
if nativeSeries
    [result, bericht] = rf2RunR1Series(model,programme,options);
    return
end
allowed = {'backend','nativeLibrary','pythonExecutable','calculatedPolicy'};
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
if ~isempty(expectedCalculated)
    options.expectedCalculatedSha256 = expectedCalculated;
end
root = fileparts(fileparts(fileparts(fileparts(mfilename('fullpath')))));
script = fullfile(root,'tyres','tools','tyre_test_runtime.py');
inputPath = [tempname '.json'];
outputPath = [tempname '.json'];
timingPath = [tempname '.json'];
cleanup = onCleanup(@() removeTemporary(inputPath,outputPath,timingPath));
request = struct('model',char(model),'options',options);
request.programme = programme;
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
paths = {executable,script,inputPath,outputPath,timingPath};
for k = 1:numel(paths)
    if any(ismember(paths{k},[newline char(13) '"' '%' '!' '&' '|' '<' '>' '^' char(96) '$']))
        error('tyreTest:Path','Shell control characters in executable/workspace/temp path are unsupported.');
    end
end
command = sprintf('"%s" "%s" --input "%s" --output "%s" --timing-output "%s"',paths{:});
started = tic;
[status,message] = system(command);
elapsed = toc(started);
if status ~= 0 || ~isfile(outputPath) || ~isfile(timingPath)
    error('tyreTest:Runtime','Runtime failed (%d):\n%s',status,message);
end
started = tic;
result = jsondecode(fileread(outputPath));
readSeconds = toc(started);
outputTiming = jsondecode(fileread(timingPath));
result = reshape(result,size(programme));
for k = 1:numel(result)
    result(k).timing.matlab_process_seconds = elapsed;
    result(k).timing.matlab_process_includes_startup_and_json = true;
    result(k).timing.matlab_process_case_count = numel(result);
    result(k).timing.python_json_encode_seconds = outputTiming.json_encode_seconds;
    result(k).timing.python_json_write_seconds = outputTiming.json_write_seconds;
    result(k).timing.matlab_json_read_seconds = readSeconds;
    if nargout > 1
        if isempty(result(k).model.calculatedPreparation)
            testedScope = {'Verified R1 on dry flat ground at 2400 Hz.', ...
                'Native straight reference and bounded lateral, camber and signed-slip cases.'};
        else
            testedScope = {'Experimental calculated tyre on dry flat ground at 2400 Hz.', ...
                'Pressure, carcass temperature and squared rotation stay within the stored grid.'};
        end
        bericht(k) = struct('status',result(k).status,'backend',result(k).backend, ...
            'nativeOnly',result(k).native_only,'timings',result(k).timing, ...
            'modelProvenance',result(k).model,'programme',result(k).programme, ...
            'testedScope',{testedScope}, ...
            'limitations',{result(k).limitations}); %#ok<AGROW>
    end
end
if nargout > 1
    bericht = reshape(bericht,size(programme));
end
end

function removeTemporary(varargin)
for k = 1:nargin
    if isfile(varargin{k})
        delete(varargin{k});
    end
end
end
