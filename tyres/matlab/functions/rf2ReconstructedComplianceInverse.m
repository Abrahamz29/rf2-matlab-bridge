function result = rf2ReconstructedComplianceInverse(matrix)
% Native-order six solves C*v=e_i, with every pivot and modified row retained.
% Port of tyres/reconstruction/gaussian_solver.py and qsa_compliance.py.
% No tolerance, backslash, inv, or pseudoinverse substitutes the native solver.
validateattributes(matrix, {'double'}, {'real','finite','size',[6 6]});
inverse = zeros(6); solves = cell(1,6);
for column = 1:6
    rhs = zeros(6,1); rhs(column) = 1;
    trace = solveRows([matrix rhs]);
    solves{column} = trace;
    if trace.status ~= 0
        result = struct('status','singular','failed_column',column-1, ...
            'inverse',[],'header12_23',[],'solves',{solves(1:column)});
        return
    end
    inverse(:,column) = trace.solution;
end
% Native indices are zero-based row-major, unlike MATLAB linear indexing.
indices = [0 3 7 8 10 11 18 21 25 26 28 29];
flat = reshape(inverse.',1,[]);
result = struct('status','solved','failed_column',[], ...
    'inverse',inverse,'header12_23',flat(indices+1),'solves',{solves});
end

function trace = solveRows(rows)
n = size(rows,1); pivots = zeros(1,n);
for k = 1:n
    best = k; magnitude = abs(rows(k,k));
    for j = k+1:n
        candidate = abs(rows(j,k));
        if candidate > magnitude
            best = j; magnitude = candidate;
        end
    end
    pivots(k) = best-1;
    if best ~= k
        tail = rows(k,k:n+1);
        rows(k,k:n+1) = rows(best,k:n+1);
        rows(best,k:n+1) = tail;
    end
    pivot = rows(k,k);
    if pivot == 0
        trace = struct('status',-1,'solution',[], ...
            'augmented',rows,'pivot_rows',pivots(1:k));
        return
    end
    reciprocal = 1/pivot;
    for c = k+1:n+1
        rows(k,c) = rows(k,c)*reciprocal;
    end
    for j = k+1:n
        factor = -rows(j,k);
        for c = k+1:n+1
            product = rows(k,c)*factor;
            rows(j,c) = product+rows(j,c);
        end
    end
end
for k = n-1:-1:1
    for j = k+1:n
        product = rows(j,n+1)*rows(k,j);
        rows(k,n+1) = rows(k,n+1)-product;
    end
end
trace = struct('status',0,'solution',rows(:,n+1), ...
    'augmented',rows,'pivot_rows',pivots);
end
