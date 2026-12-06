#include "mex.h"
#include "rf2_lookup_prepare.h"
#include "rf2_qsa_reduction.h"
#include "rf2_runtime_core.h"
#include "rf2_tgm_codec.h"

#include <cmath>
#include <climits>
#include <cstring>

mxArray *rf2_r1_mex_series(const mxArray *model, const mxArray *cases, const mxArray *options);

namespace {

bool real_doubles(const mxArray *array)
{
    return mxIsDouble(array) && !mxIsSparse(array) && !mxIsComplex(array);
}

bool double_matrix(const mxArray *array, mwSize rows, mwSize columns)
{
    return real_doubles(array) && mxGetNumberOfDimensions(array) == 2 &&
           mxGetM(array) == rows && mxGetN(array) == columns;
}

void check_reduction(int status)
{
    switch (status) {
    case RF2_QSA_REDUCTION_OK:
        return;
    case RF2_QSA_REDUCTION_SINGULAR:
        mexErrMsgIdAndTxt("rf2:native:Singular", "The QSA compliance matrix is singular.");
        break;
    case RF2_QSA_REDUCTION_RANGE:
        mexErrMsgIdAndTxt("rf2:native:Range", "The QSA reduction exceeded its numeric range.");
        break;
    default:
        mexErrMsgIdAndTxt("rf2:native:Invalid", "The QSA inputs are invalid.");
    }
}

mxArray *matlab_square_matrix(const double *row_major)
{
    mxArray *matrix = mxCreateDoubleMatrix(6, 6, mxREAL);
    for (mwSize row = 0; row < 6; ++row) {
        for (mwSize column = 0; column < 6; ++column) {
            mxGetPr(matrix)[column * 6 + row] = row_major[row * 6 + column];
        }
    }
    return matrix;
}

mxArray *reduce_structure(const mxArray *mass, const mxArray *observations)
{
    if (!double_matrix(mass, 1, 1) || !double_matrix(observations, 6, 5)) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "Expected a double mass and 6-by-5 double observations.");
    }
    rf2_qsa_ring_observation tests[5];
    for (mwSize test = 0; test < 5; ++test) {
        const double *values = mxGetPr(observations) + 6 * test;
        std::memcpy(tests[test].center, values, 3 * sizeof(double));
        std::memcpy(tests[test].rotation, values + 3, 3 * sizeof(double));
    }
    rf2_qsa_structural_result result;
    check_reduction(rf2_qsa_reduce_structure(mxGetScalar(mass), tests, &result));
    const char *names[] = {"compliance", "inverse", "packedInverse"};
    mxArray *out = mxCreateStructMatrix(1, 1, 3, names);
    mxSetField(out, 0, "compliance", matlab_square_matrix(result.compliance));
    mxSetField(out, 0, "inverse", matlab_square_matrix(result.inverse));
    mxArray *packed = mxCreateDoubleMatrix(1, 12, mxREAL);
    std::memcpy(mxGetPr(packed), result.packed_inverse, sizeof result.packed_inverse);
    mxSetField(out, 0, "packedInverse", packed);
    return out;
}

mxArray *fit_volume(const mxArray *pairs)
{
    if (!double_matrix(pairs, 2, 10)) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "Expected 2-by-10 double load/volume pairs.");
    }
    double values[4];
    int fallback;
    check_reduction(rf2_qsa_fit_volume(mxGetPr(pairs), values, &fallback));
    const char *names[] = {"coefficients", "usedFallback"};
    mxArray *out = mxCreateStructMatrix(1, 1, 2, names);
    mxArray *polynomial = mxCreateDoubleMatrix(1, 4, mxREAL);
    std::memcpy(mxGetPr(polynomial), values, sizeof values);
    mxSetField(out, 0, "coefficients", polynomial);
    mxSetField(out, 0, "usedFallback", mxCreateLogicalScalar(fallback != 0));
    return out;
}

mxArray *reduce_patch_d(const mxArray *samples, const mxArray *step)
{
    const mwSize *dimensions = mxGetDimensions(samples);
    const mwSize nd = mxGetNumberOfDimensions(samples);
    if (!real_doubles(samples) || !double_matrix(step, 1, 1) ||
        (nd != 3 && nd != 4) || dimensions[0] != 2 ||
        dimensions[1] != 13 || dimensions[2] != 10 ||
        (nd == 4 && dimensions[3] == 0)) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "Expected double samples of shape 2-by-13-by-10-by-N and a double step.");
    }
    const mwSize stations = nd == 4 ? dimensions[3] : 1;
    const mwSize shape[] = {13, 12, stations};
    mxArray *out = mxCreateNumericArray(3, shape, mxSINGLE_CLASS, mxREAL);
    auto *output = static_cast<float *>(mxGetData(out));
    const double *input = mxGetPr(samples);
    const double increment = mxGetScalar(step);
    for (mwSize station = 0; station < stations; ++station) {
        const int status = rf2_qsa_reduce_patch_d(
            input + station * 260, increment, output + station * 156);
        if (status != RF2_QSA_REDUCTION_OK) {
            mxDestroyArray(out);
            check_reduction(status);
        }
    }
    return out;
}

mxArray *reduce_patch_case(const mxArray *profile, const mxArray *sections,
                           const mxArray *raw, const mxArray *headers,
                           const mxArray *pairs, const mxArray *step)
{
    const mwSize nodes = mxGetN(profile);
    const mwSize *shape = mxGetDimensions(raw);
    if (nodes < 3 || nodes > INT_MAX || !double_matrix(profile, 2, nodes) ||
        !double_matrix(sections, 1, 1) || !real_doubles(raw) ||
        mxGetNumberOfDimensions(raw) != 4 || shape[0] != 4 || shape[1] != 13 ||
        shape[2] != nodes || shape[3] != 10 ||
        !double_matrix(headers, 16, 2) || !double_matrix(pairs, 2, 10) ||
        !double_matrix(step, 1, 1)) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "Invalid PatchV1 profile or converged test record shape.");
    }
    const double n_sections = mxGetScalar(sections);
    if (!std::isfinite(n_sections) || n_sections < 13 || n_sections > INT_MAX ||
        std::floor(n_sections) != n_sections) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "The QSA section count must be an integer of at least 13.");
    }
    auto *areas = static_cast<double *>(mxMalloc(nodes * sizeof(double)));
    auto *processed = static_cast<double *>(mxMalloc(mxGetNumberOfElements(raw) * sizeof(double)));
    const mwSize d_shape[] = {13, 12, nodes};
    mxArray *patch_r = mxCreateDoubleMatrix(1, 16, mxREAL);
    mxArray *patch_d = mxCreateNumericArray(3, d_shape, mxSINGLE_CLASS, mxREAL);
    const int status = rf2_qsa_reduce_patch_case(
        static_cast<int>(nodes), static_cast<int>(n_sections), mxGetPr(profile), mxGetPr(raw),
        mxGetPr(headers), mxGetPr(pairs), mxGetScalar(step), areas, processed,
        mxGetPr(patch_r), static_cast<float *>(mxGetData(patch_d)));
    mxFree(areas);
    mxFree(processed);
    if (status != RF2_QSA_REDUCTION_OK) {
        mxDestroyArray(patch_r);
        mxDestroyArray(patch_d);
        check_reduction(status);
    }
    const char *names[] = {"patchR", "patchD"};
    mxArray *out = mxCreateStructMatrix(1, 1, 2, names);
    mxSetField(out, 0, "patchR", patch_r);
    mxSetField(out, 0, "patchD", patch_d);
    return out;
}

bool row_bytes(const mxArray *array)
{
    return array && mxIsUint8(array) && !mxIsSparse(array) &&
           mxGetNumberOfDimensions(array) == 2 && mxGetM(array) == 1;
}

mxArray *copy_bytes(const void *source, size_t count)
{
    mxArray *out = mxCreateNumericMatrix(1, count, mxUINT8_CLASS, mxREAL);
    if (count != 0) {
        std::memcpy(mxGetData(out), source, count);
    }
    return out;
}

void check_codec(rf2_tgm_status status)
{
    if (status != RF2_TGM_OK) {
        mexErrMsgIdAndTxt("rf2:native:TgmPayload", "%s", rf2_tgm_status_message(status));
    }
}

mxArray *read_axes(const char *source, size_t count, const rf2_tgm_layout &layout,
                   rf2_tgm_status *status)
{
    mxArray *axes = mxCreateCellMatrix(1, 3);
    double *axis_values[3];
    for (size_t i = 0; i < 3; ++i) {
        mxArray *axis = mxCreateDoubleMatrix(1, layout.axis_counts[i], mxREAL);
        axis_values[i] = mxGetPr(axis);
        mxSetCell(axes, i, axis);
    }
    *status = rf2_tgm_read_axes(source, count, &layout, axis_values);
    if (*status != RF2_TGM_OK) {
        mxDestroyArray(axes);
        return nullptr;
    }
    return axes;
}

mxArray *decode_tgm(const mxArray *text)
{
    if (!row_bytes(text)) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "Expected TGM text as a uint8 row.");
    }
    const auto *source = static_cast<const char *>(mxGetData(text));
    const size_t count = mxGetNumberOfElements(text);
    rf2_tgm_payload payload = {};
    check_codec(rf2_tgm_read_payload(source, count, &payload));

    const char *names[] = {"axes", "axisCounts", "nodeCount", "lookup", "deflectionStep", "patchR", "patchD"};
    rf2_tgm_status status;
    mxArray *axes = read_axes(source, count, payload.layout, &status);
    if (status != RF2_TGM_OK) {
        rf2_tgm_payload_free(&payload);
        check_codec(status);
    }
    mxArray *counts = mxCreateDoubleMatrix(1, 3, mxREAL);
    for (size_t i = 0; i < 3; ++i) {
        mxGetPr(counts)[i] = static_cast<double>(payload.layout.axis_counts[i]);
    }
    mxArray *result = mxCreateStructMatrix(1, 1, 7, names);
    mxSetField(result, 0, "axes", axes);
    mxSetField(result, 0, "axisCounts", counts);
    mxSetField(result, 0, "nodeCount", mxCreateDoubleScalar(static_cast<double>(payload.layout.node_count)));
    mxSetField(result, 0, "lookup", copy_bytes(payload.lookup, payload.lookup_size));
    mxSetField(result, 0, "deflectionStep", mxCreateDoubleScalar(payload.deflection_step));
    mxArray *patch_r = mxCreateCellMatrix(1, RF2_TGM_PATCH_CASES);
    mxArray *patch_d = mxCreateCellMatrix(1, RF2_TGM_PATCH_CASES);
    for (size_t i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        const auto &patch = payload.patches[i];
        mxSetCell(patch_r, i, copy_bytes(patch.r, patch.r_size));
        mxSetCell(patch_d, i, copy_bytes(patch.d, patch.d_size));
    }
    mxSetField(result, 0, "patchR", patch_r);
    mxSetField(result, 0, "patchD", patch_d);
    rf2_tgm_payload_free(&payload);
    return result;
}

mxArray *prepare_lookup(const mxArray *text)
{
    if (!row_bytes(text)) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "Expected TGM text as a uint8 row.");
    }
    const auto *source = static_cast<const char *>(mxGetData(text));
    const size_t count = mxGetNumberOfElements(text);
    rf2_tgm_layout layout;
    check_codec(rf2_tgm_read_layout(source, count, &layout));
    rf2_tgm_lookup_scales tgm_scales;
    check_codec(rf2_tgm_read_lookup_scales(source, count, &tgm_scales));
    if (layout.node_count > SIZE_MAX / (3 * sizeof(double))) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "TGM node count exceeds the supported size.");
    }
    auto *geometry = static_cast<double *>(mxMalloc(3 * layout.node_count * sizeof(double)));
    double camber;
    const auto profile_status = rf2_tgm_read_profile(source, count, layout.node_count, geometry, &camber);
    rf2_lookup_sample samples[7];
    const int sample_status = profile_status == RF2_TGM_OK
        ? rf2_lookup_profile_samples(geometry, layout.node_count, camber, samples) : 0;
    mxFree(geometry);
    check_codec(profile_status);
    if (sample_status != 0) {
        mexErrMsgIdAndTxt("rf2:native:Profile", "Failed to select seven tread stations (%d).", sample_status);
    }
    rf2_tgm_payload payload = {};
    check_codec(rf2_tgm_read_payload(source, count, &payload));
    const size_t points = payload.lookup_size / ((layout.node_count + 6) * 32);
    mxArray *table = mxCreateNumericMatrix(52, points, mxSINGLE_CLASS, mxREAL);
    rf2_lookup_scales scales = {};
    std::memcpy(scales.size, tgm_scales.coordinate_scales, sizeof scales.size);
    std::memcpy(scales.inertia, tgm_scales.inertia_multipliers, sizeof scales.inertia);
    scales.override_enabled = tgm_scales.has_inertia_override;
    std::memcpy(scales.inertia_override, tgm_scales.inertia_override, sizeof scales.inertia_override);
    std::memcpy(scales.source_ring_inertia, tgm_scales.source_ring_inertia, sizeof scales.source_ring_inertia);
    std::memcpy(scales.source_total_inertia, tgm_scales.source_total_inertia, sizeof scales.source_total_inertia);
    const int status = rf2_lookup_prepare(payload.lookup, payload.lookup_size, layout.node_count,
                                          points, samples, &scales, static_cast<float *>(mxGetData(table)));
    rf2_tgm_payload_free(&payload);
    if (status != 0) {
        mxDestroyArray(table);
        mexErrMsgIdAndTxt("rf2:native:Lookup", "TGM does not contain a usable runtime lookup (%d).", status);
    }
    rf2_tgm_status axes_status;
    mxArray *axes = read_axes(source, count, layout, &axes_status);
    if (axes_status != RF2_TGM_OK) {
        mxDestroyArray(table);
        check_codec(axes_status);
    }
    mxArray *station = mxCreateDoubleMatrix(2, 7, mxREAL);
    for (size_t i = 0; i < 7; ++i) {
        mxGetPr(station)[2 * i] = static_cast<double>(samples[i].index);
        mxGetPr(station)[2 * i + 1] = samples[i].fraction;
    }
    const char *names[] = {"axes", "runtime52", "samplesZeroBased"};
    mxArray *result = mxCreateStructMatrix(1, 1, 3, names);
    mxSetField(result, 0, "axes", axes);
    mxSetField(result, 0, "runtime52", table);
    mxSetField(result, 0, "samplesZeroBased", station);
    return result;
}

mxArray *encode_tgm(const mxArray *text, const mxArray *model)
{
    if (!row_bytes(text) || !mxIsStruct(model) || mxGetNumberOfElements(model) != 1) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "Expected TGM bytes and a scalar payload struct.");
    }
    const mxArray *lookup = mxGetField(model, 0, "lookup");
    const mxArray *increment = mxGetField(model, 0, "deflectionStep");
    const mxArray *patch_r = mxGetField(model, 0, "patchR");
    const mxArray *patch_d = mxGetField(model, 0, "patchD");
    if (!row_bytes(lookup) || !increment || !double_matrix(increment, 1, 1) ||
        !patch_r || !patch_d || !mxIsCell(patch_r) || !mxIsCell(patch_d) ||
        mxGetNumberOfElements(patch_r) != RF2_TGM_PATCH_CASES ||
        mxGetNumberOfElements(patch_d) != RF2_TGM_PATCH_CASES) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "The payload needs lookup bytes, deflectionStep and eleven PatchR/PatchD slots.");
    }
    const auto *source = static_cast<const char *>(mxGetData(text));
    const size_t size = mxGetNumberOfElements(text);
    rf2_tgm_payload payload = {};
    check_codec(rf2_tgm_read_layout(source, size, &payload.layout));
    // The encoder reads the MATLAB-owned byte arrays for the duration of this call.
    payload.lookup = static_cast<uint8_t *>(mxGetData(lookup));
    payload.lookup_size = mxGetNumberOfElements(lookup);
    payload.deflection_step = mxGetScalar(increment);
    for (size_t i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        const mxArray *r = mxGetCell(patch_r, i);
        const mxArray *d = mxGetCell(patch_d, i);
        if (!row_bytes(r) || !row_bytes(d)) {
            mexErrMsgIdAndTxt("rf2:native:Shape", "Each patch slot must contain a uint8 row.");
        }
        payload.patches[i] = {static_cast<uint8_t *>(mxGetData(r)), mxGetNumberOfElements(r),
                              static_cast<uint8_t *>(mxGetData(d)), mxGetNumberOfElements(d)};
    }
    char *encoded;
    size_t encoded_size;
    check_codec(rf2_tgm_replace_payload(source, size, &payload, &encoded, &encoded_size));
    mxArray *result = copy_bytes(encoded, encoded_size);
    rf2_tgm_text_free(encoded);
    return result;
}

mxArray *query_lookup(const mxArray *table, const mxArray *axes, const mxArray *query)
{
    if (!mxIsSingle(table) || mxIsSparse(table) || mxIsComplex(table) ||
        mxGetNumberOfDimensions(table) != 2 || mxGetM(table) != 52 ||
        !mxIsCell(axes) || mxGetNumberOfElements(axes) != 3 ||
        !real_doubles(query) || mxGetNumberOfDimensions(query) != 2 || mxGetM(query) != 3) {
        mexErrMsgIdAndTxt("rf2:native:Shape", "Expected single(52-by-N), three axes and double(3-by-Q).");
    }
    rf2_rt_lookup lookup = {};
    lookup.runtime52 = static_cast<const float *>(mxGetData(table));
    lookup.rows = mxGetN(table);
    for (size_t i = 0; i < 3; ++i) {
        const mxArray *axis = mxGetCell(axes, i);
        if (!axis || !real_doubles(axis) || mxGetNumberOfDimensions(axis) != 2 ||
            (mxGetM(axis) != 1 && mxGetN(axis) != 1) || mxIsEmpty(axis)) {
            mexErrMsgIdAndTxt("rf2:native:Shape", "Each axis must be a nonempty double vector.");
        }
        lookup.axes[i] = {mxGetNumberOfElements(axis), mxGetPr(axis), 1.0f, 0.0f, 1.0f, 1.0f};
    }
    if (rf2_rt_lookup_validate(&lookup) != 0) {
        mexErrMsgIdAndTxt("rf2:native:Lookup", "Lookup data or axes are invalid.");
    }
    const double *points = mxGetPr(query);
    const mwSize count = mxGetN(query);
    for (mwSize row = 0; row < count; ++row) {
        for (size_t i = 0; i < 3; ++i) {
            const auto &axis = lookup.axes[i];
            const double value = points[row * 3 + i];
            if (!std::isfinite(value) || value < axis.values[0] || value > axis.values[axis.count - 1]) {
                mexErrMsgIdAndTxt("rf2:native:LookupRange", "Each query must be within its stored grid.");
            }
        }
    }
    const char *names[] = {"runtime52", "volumeCoefficients"};
    mxArray *result = mxCreateStructMatrix(1, 1, 2, names);
    mxArray *output = mxCreateNumericMatrix(52, count, mxSINGLE_CLASS, mxREAL);
    mxArray *coefficients = mxCreateDoubleMatrix(4, count, mxREAL);
    mxSetField(result, 0, "runtime52", output);
    mxSetField(result, 0, "volumeCoefficients", coefficients);
    auto *values = static_cast<float *>(mxGetData(output));
    double *volume = mxGetPr(coefficients);
    for (mwSize row = 0; row < count; ++row) {
        if (rf2_rt_lookup_query(&lookup, points + 3 * row, values + 52 * row, volume + 4 * row) != 0) {
            mxDestroyArray(result);
            mexErrMsgIdAndTxt("rf2:native:Lookup", "A lookup query exceeded its numeric range.");
        }
    }
    return result;
}

} // namespace

void mexFunction(int nlhs, mxArray *plhs[], int nrhs, const mxArray *prhs[])
{
    char command[32];
    if (nlhs != 1 || nrhs < 1 || !mxIsChar(prhs[0]) || mxGetM(prhs[0]) != 1 ||
        mxGetString(prhs[0], command, sizeof command) != 0) {
        mexErrMsgIdAndTxt("rf2:native:Usage", "Pass a command and request exactly one output.");
    }
    if (std::strcmp(command, "reduceStructure") == 0 && nrhs == 3) {
        plhs[0] = reduce_structure(prhs[1], prhs[2]);
    } else if (std::strcmp(command, "fitVolume") == 0 && nrhs == 2) {
        plhs[0] = fit_volume(prhs[1]);
    } else if (std::strcmp(command, "reducePatchD") == 0 && nrhs == 3) {
        plhs[0] = reduce_patch_d(prhs[1], prhs[2]);
    } else if (std::strcmp(command, "reducePatchCase") == 0 && nrhs == 7) {
        plhs[0] = reduce_patch_case(prhs[1], prhs[2], prhs[3], prhs[4], prhs[5], prhs[6]);
    } else if (std::strcmp(command, "decodeTgmPayload") == 0 && nrhs == 2) {
        plhs[0] = decode_tgm(prhs[1]);
    } else if (std::strcmp(command, "encodeTgmPayload") == 0 && nrhs == 3) {
        plhs[0] = encode_tgm(prhs[1], prhs[2]);
    } else if (std::strcmp(command, "prepareLookup") == 0 && nrhs == 2) {
        plhs[0] = prepare_lookup(prhs[1]);
    } else if (std::strcmp(command, "queryLookup") == 0 && nrhs == 4) {
        plhs[0] = query_lookup(prhs[1], prhs[2], prhs[3]);
    } else if (std::strcmp(command, "runR1Series") == 0 && nrhs == 4) {
        plhs[0] = rf2_r1_mex_series(prhs[1], prhs[2], prhs[3]);
    } else {
        mexErrMsgIdAndTxt("rf2:native:Usage", "Unknown command or incorrect argument count.");
    }
}
