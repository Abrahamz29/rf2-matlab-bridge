function treadsim_label_mat_batches(model, source_path, worker_dir)
% Evaluate binary shards through the native archived TreadSim adapters.
ref = str2func(['treadsim_' model '_reference']);
input_files = dir(fullfile(worker_dir, 'input_*.mat'));
assert(~isempty(input_files), 'No input shards found in %s.', worker_dir);
for k = 1:numel(input_files)
    name = input_files(k).name;
    output_path = fullfile(worker_dir, regexprep(name, '^input_', 'label_'));
    if isfile(output_path)
        continue;
    end
    data = load(fullfile(worker_dir, name), 'X');
    start_time = tic;
    Y = ref(data.X, source_path);
    assert(isequal(size(Y), [size(data.X, 1), 4]), 'Invalid reference output dimensions.');
    temporary_path = [output_path '.tmp.mat'];
    save(temporary_path, 'Y', '-v6');
    movefile(temporary_path, output_path, 'f');
    fprintf('%s %s: %d / %d finite force rows in %.1f s\n', model, name, ...
        nnz(all(isfinite(Y(:, 1:3)), 2)), size(Y, 1), toc(start_time));
end
end
