function treadsim_label_mat_batches(model, source_path, worker_dir, reverse)
% Evaluate binary shards through the native archived TreadSim adapters.
if nargin < 4
    reverse = false;
end
ref = str2func(['treadsim_' model '_reference']);
input_files = dir(fullfile(worker_dir, 'input_*.mat'));
assert(~isempty(input_files), 'No input shards found in %s.', worker_dir);
if reverse
    input_files = flip(input_files);
end
for k = 1:numel(input_files)
    name = input_files(k).name;
    input_path = fullfile(worker_dir, name);
    output_path = fullfile(worker_dir, regexprep(name, '^input_', 'label_'));
    if isfile(output_path) || ~isfile(input_path)
        continue;
    end
    data = load(input_path, 'X');
    start_time = tic;
    Y = ref(data.X, source_path);
    assert(isequal(size(Y), [size(data.X, 1), 4]), 'Invalid reference output dimensions.');
    % A worker can assist the same queue from the other end. Publish each
    % finished label atomically using a worker-private temporary file.
    if isfile(input_path) && ~isfile(output_path)
        temporary_path = [tempname(worker_dir) '.mat'];
        save(temporary_path, 'Y', '-v6');
        if isfile(input_path) && ~isfile(output_path)
            movefile(temporary_path, output_path);
        elseif isfile(temporary_path)
            delete(temporary_path);
        end
    end
    fprintf('%s %s: %d / %d finite force rows in %.1f s\n', model, name, ...
        nnz(all(isfinite(Y(:, 1:3)), 2)), size(Y, 1), toc(start_time));
end
end
