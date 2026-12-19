function Y = treadsim_pacejka_reference(X, source_path, stabilize_endpoint)
% Evaluate the archived Pacejka script for one operating point per row of X.
% The compiled function reuses the script's original calculation blocks.

arguments
    X
    source_path
    stabilize_endpoint (1, 1) logical = true
end

schema_path = fullfile(fileparts(fileparts(mfilename('fullpath'))), 'pacejka.json');
schema = jsondecode(fileread(schema_path));
if iscell(schema.features)
    feature_names = cellfun(@(feature) feature.name, schema.features, 'UniformOutput', false);
else
    feature_names = {schema.features.name};
end
validateattributes(X, {'numeric'}, {'real', '2d', 'ncols', numel(feature_names)});
Y = NaN(size(X, 1), 4);
if isempty(X)
    return
end

source = fileread(source_path);
setup = source_block(source, 'CFkappa=CFkappaFz*Fz;', 'if picture==1');
motion = source_block(source, 'alpha=alphadeg*pi/180;', 'if alpharuns==1');
solver = source_block(source, 'R=a/(aphit+0.0001);', 'yfx(ia,j)=Fx;');
if stabilize_endpoint
    traction_marker = 'pii=sqrt(pxi*pxi+pyi*pyi);';
    trailing_limit = strjoin([
        "% Zero traction is the limit of the sliding projection at zero pressure."
        "if i == n + 1 && pzi == 0"
        "    if ~isfinite(pxi), pxi = 0; end"
        "    if ~isfinite(pyi), pyi = 0; end"
        "end"
        string(traction_marker)
    ], newline);
    solver = strrep(solver, traction_marker, char(trailing_limit));
end

% Suppress pictures and sweeps while preserving the original row and carcass
% branches. The schema exposes point inputs for all operating conditions.
assign_inputs = strings(numel(feature_names), 1);
for column = 1:numel(feature_names)
    assign_inputs(column) = sprintf('%s = row(%d);', feature_names{column}, column);
end
setup_modes = strjoin([
    "picture = 0;"
    "if nrow == 1, brow = 0; end"
    "if rigid == 1, cyaw = 1e7; cbend = 1e7; clat = 1e7; iitend = 1; end"
], newline);

temporary_dir = tempname;
mkdir(temporary_dir);
[~, temporary_name] = fileparts(temporary_dir);
function_name = ['treadsim_pacejka_' regexprep(temporary_name, '[^a-zA-Z0-9_]', '_')];
function_name = function_name(1:min(length(function_name), namelengthmax));
function_path = fullfile(temporary_dir, [function_name '.m']);
cleanup = onCleanup(@() remove_generated_function(temporary_dir, function_path)); %#ok<NASGU>
file = fopen(function_path, 'w');
if file < 0
    error('TreadSim:PacejkaTemporaryFile', 'Cannot create %s.', function_path);
end
close_file = onCleanup(@() fclose(file));
fprintf(file, '%s\n', sprintf('function y = %s(row)', function_name), ...
    char(strjoin(assign_inputs, newline)), char(setup_modes), setup, motion, ...
    solver, 'y = [Fx, Fy, Mz, t];', 'end');
clear close_file

addpath(temporary_dir);
evaluator = str2func(function_name);
valid = all(isfinite(X), 2);
for index = find(valid).'
    Y(index, :) = evaluator(X(index, :));
end
Y(imag(Y) ~= 0 | ~isfinite(Y)) = NaN;
Y = real(Y);
end

function block = source_block(source, start_marker, end_marker)
start_indices = strfind(source, start_marker);
if isempty(start_indices)
    error('TreadSim:PacejkaSource', 'Start of archived calculation section not found: %s.', start_marker);
end
start_index = start_indices(1);
end_indices = strfind(source(start_index:end), end_marker);
if isempty(end_indices)
    error('TreadSim:PacejkaSource', 'End of archived calculation section not found: %s.', end_marker);
end
block = source(start_index:(start_index + end_indices(1) - 2));
end

function remove_generated_function(temporary_dir, function_path)
if any(strcmp(strsplit(path, pathsep), temporary_dir))
    rmpath(temporary_dir);
end
if isfile(function_path)
    delete(function_path);
end
rmdir(temporary_dir);
end
