function measurements = rf2BenchmarkTyreTest(tgm, nativeLibrary, pythonExecutable, outputFile, repetitions, backend)
%RF2BENCHMARKTYRETEST Time fresh 480-step R1 runs through the public MATLAB API.
arguments
    tgm (1,1) string
    nativeLibrary (1,1) string
    pythonExecutable (1,1) string
    outputFile (1,1) string
    repetitions (1,1) double {mustBeInteger, mustBePositive} = 5
    backend (1,1) string {mustBeMember(backend,["hybrid_c_bristle","hybrid_c_primitives","hybrid_c_patch","hybrid_c_contact","hybrid_c_collision","hybrid_c_pool","hybrid_c_thermal"])} = "hybrid_c_patch"
end
if isfile(outputFile)
    error('rf2:BenchmarkOutputExists', 'Choose a new timing output path.');
end
programme = struct('steps',480, 'nominal_radius_m',0.325, ...
    'deflection_m',0.045, 'longitudinal_velocity_m_s',20, 'slip_ratio',0.25, ...
    'gauge_pressure_pa',150000, 'gas_temperature_k',298.15, ...
    'thermal_enabled',true, 'wear_enabled',true, 'rigid_ring_enabled',true);
options = struct('backend',backend, 'nativeLibrary',nativeLibrary, ...
    'pythonExecutable',pythonExecutable);
template = struct('solveSeconds',0, 'setupSeconds',0, 'matlabSeconds',0, ...
    'meanForceNativeXYZ_N',zeros(1,3), 'meanTorqueNativeXYZ_Nm',zeros(1,3));
rows = repmat(template,1,repetitions);
for k = 1:repetitions
    started = tic;
    result = tyreTest(tgm, programme, options);
    wall = toc(started);
    assert(strcmp(result.status,'completed') && result.steps == programme.steps);
    rows(k) = struct('solveSeconds',result.timing.solve_and_collect_seconds, ...
        'setupSeconds',result.timing.setup_seconds, 'matlabSeconds',wall, ...
        'meanForceNativeXYZ_N',mean(result.result.force_N,1), ...
        'meanTorqueNativeXYZ_Nm',mean(result.result.torque_Nm,1));
    if k > 1
        assert(isequal(rows(k).meanForceNativeXYZ_N, rows(1).meanForceNativeXYZ_N) && ...
            isequal(rows(k).meanTorqueNativeXYZ_Nm, rows(1).meanTorqueNativeXYZ_Nm), ...
            'Repeated runs from fresh states diverged.');
    end
    fprintf('R1 repetition %d of %d: %.3f s solver, %.3f s MATLAB.\n', ...
        k, repetitions, rows(k).solveSeconds, wall);
end
measurements = struct('schema',1, 'matlabVersion',version, 'backend',result.backend, ...
    'nativeOnly',result.native_only, 'tgmSha256',result.model.sha256, ...
    'programme',programme, 'rows',rows, 'simulatedSecondsPerRun',result.timing.simulated_seconds);
[handle, reason] = fopen(outputFile,'wt','n','UTF-8');
if handle < 0
    error('rf2:BenchmarkOutput','Cannot open timing output. %s',reason);
end
guard = onCleanup(@() fclose(handle));
fprintf(handle,'%s\n',jsonencode(measurements,PrettyPrint=true));
end
