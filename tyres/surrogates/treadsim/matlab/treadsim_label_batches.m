function treadsim_label_batches(model, source_path, batch_dir)
% Label CSV batches in a single MATLAB session using the archived model.
ref = str2func(['treadsim_' model '_reference']);
inputs = dir(fullfile(batch_dir, 'input_*.csv'));
assert(~isempty(inputs), 'No input batches found in %s.', batch_dir);
for k = 1:numel(inputs)
    input_path = fullfile(batch_dir, inputs(k).name);
    output_name = regexprep(inputs(k).name, '^input_', 'label_');
    output_path = fullfile(batch_dir, output_name);
    if isfile(output_path)
        continue;
    end
    X = readmatrix(input_path);
    start_time = tic;
    Y = ref(X, source_path);
    assert(isequal(size(Y), [size(X, 1), 4]), 'Invalid reference output dimensions.');
    temp_path = [output_path '.tmp'];
    writematrix(Y, temp_path, 'FileType', 'text', 'Delimiter', ',');
    movefile(temp_path, output_path);
    fprintf('%s %s: %d / %d finite force rows in %.1f s\n', model, inputs(k).name, ...
        nnz(all(isfinite(Y(:, 1:3)), 2)), size(X, 1), toc(start_time));
end
end
