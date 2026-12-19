function Y = treadsim_de_hoogh_reference(X, source_path)
%TREADSIM_DE_HOOGH_REFERENCE Evaluate rows ordered as in de_hoogh.json.
% Y contains [Fx (N), Fy (N), Mz (Nm), pneumatic trail (m)].
arguments
    X (:,25) double
    source_path (1,1) string
end

source = fileread(source_path);
folder = tempname;
[~, name] = fileparts(folder);
name = matlab.lang.makeValidName("de_hoogh_" + name);
runner_path = fullfile(folder, name + ".m");

source = replace_once(source, ...
    "function [Fx,Fy,Mz,t] = ftreadsim(", ...
    "function [Fx,Fy,Mz,t] = " + name + "(");
% Suppress the two debug plots that run even in the fixed picture = 0 mode.
source = replace_once(source, "plot(xFybeam,Fybeam,xFyplot,Fyplot)", "");
source = replace_once(source, "plot(s1(1:2:end))", "");
% Both expressions solve Kc*s1 = FM. Kc is assembled from a periodic beam
% and positive foundation stiffness, so a reusable sparse Cholesky
% factor avoids inverting a dense matrix for every operating point.
source = replace_once(source, "iKc     = inv(Kc);", ...
    "factor = decomposition(sparse(Kc), 'chol');");
source = replace_once(source, "s1          = iKc*FM;", "s1 = factor\FM;");

mkdir(folder);
cleanup = onCleanup(@() remove_runner(folder, runner_path)); %#ok<NASGU>
writelines(source, runner_path, TrailingLineEndingRule="never");
addpath(folder, "-begin");
solver = str2func(name);

Y = NaN(size(X, 1), 4);
for index = 1:size(X, 1)
    row = X(index, :);
    if ~is_viable(row)
        continue
    end
    % MATLAB handles the zero-curvature case as 1/0 = Inf.
    radius = 1 / row(5);
    [Fx, Fy, Mz, trail] = solver(row(1), row(2), row(3), row(4), radius, ...
        row(6), row(7), row(8), row(9), row(10), row(11), row(12), row(13), ...
        0, row(14:25));
    result = [Fx, Fy, Mz, trail];
    finite_real = isfinite(result) & imag(result) == 0;
    Y(index, finite_real) = real(result(finite_real));
end
end

function yes = is_viable(row)
integer_inputs = row([6, 7, 8, 10]);
positive_inputs = row([4, 9, 11, 12, 13, 14, 17:24]);
yes = isreal(row) && all(isfinite(row)) && ...
    all(integer_inputs >= 1 & integer_inputs == fix(integer_inputs)) && ...
    row(8) > row(6) && all(positive_inputs > 0) && ...
    row(3) > -1 && abs(row(2) + row(25)) < 90 && ...
    row(15) >= 0 && row(16) >= 0 && row(19) + row(20) < 1;
end

function source = replace_once(source, old, new)
if count(source, old) ~= 1
    error("treadsim:DeHooghSource", "Expected one source occurrence of %s.", old);
end
source = replace(source, old, new);
end

function remove_runner(folder, runner_path)
if any(strcmp(strsplit(path, pathsep), folder))
    rmpath(folder);
end
if isfile(runner_path)
    delete(runner_path);
end
rmdir(folder);
end
