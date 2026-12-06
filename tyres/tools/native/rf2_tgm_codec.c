#include "rf2_tgm_codec.h"

#include <inttypes.h>
#include <locale.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *const patch_names[RF2_TGM_PATCH_CASES] = {
    "MID", "LGP", "HGP", "LCT", "HCT", "LRS", "HRS", "NFX", "PFX", "NFZ", "PFZ"
};

typedef struct {
    const char *data;
    size_t size;
} span;

typedef enum { SECTION_NONE, SECTION_QSA, SECTION_NODE, SECTION_REALTIME, SECTION_LOOKUP, SECTION_LEGACY,
               SECTION_PATCH, SECTION_OTHER } section;

typedef struct {
    char *data;
    size_t size;
    size_t capacity;
} buffer;

static int is_space(char c)
{
    return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

static span trim(span s)
{
    while (s.size && is_space(*s.data)) {
        ++s.data;
        --s.size;
    }
    while (s.size && is_space(s.data[s.size - 1])) {
        --s.size;
    }
    return s;
}

static int equals(span s, const char *literal)
{
    return s.size == strlen(literal) && memcmp(s.data, literal, s.size) == 0;
}

static span next_line(span *text)
{
    const char *newline = memchr(text->data, '\n', text->size);
    size_t size = newline ? (size_t)(newline - text->data) + 1 : text->size;
    span line = {text->data, size};
    text->data += size;
    text->size -= size;
    return line;
}

static size_t bom_size(span text)
{
    return text.size >= 3 && memcmp(text.data, "\xef\xbb\xbf", 3) == 0 ? 3 : 0;
}

static section section_kind(span line)
{
    line = trim(line);
    if (!line.size || *line.data != '[') {
        return SECTION_NONE;
    }
    const char *close = memchr(line.data, ']', line.size);
    if (!close) {
        return SECTION_NONE;
    }
    span name = {line.data + 1, (size_t)(close - line.data) - 1};
    if (equals(name, "QuasiStaticAnalysis")) return SECTION_QSA;
    if (equals(name, "Node")) return SECTION_NODE;
    if (equals(name, "Realtime")) return SECTION_REALTIME;
    if (equals(name, "LookupV2")) return SECTION_LOOKUP;
    if (equals(name, "LookupData")) return SECTION_LEGACY;
    if (equals(name, "PatchV1")) return SECTION_PATCH;
    return SECTION_OTHER;
}

static int assignment(span line, span *key, span *value)
{
    const char *split = memchr(line.data, '=', line.size);
    if (!split) return 0;
    size_t key_size = (size_t)(split - line.data);
    *key = trim((span){line.data, key_size});
    *value = trim((span){split + 1, line.size - key_size - 1});
    return key->size && *key->data != '/' && *key->data != ';';
}

static span scalar(span value)
{
    for (size_t i = 1; i < value.size; ++i) {
        if (value.data[i - 1] == '/' && value.data[i] == '/') {
            value.size = i - 1;
            break;
        }
    }
    return trim(value);
}

static int parse_size(span value, size_t *out)
{
    size_t result = 0;
    if (!value.size) return 0;
    for (size_t i = 0; i < value.size; ++i) {
        unsigned digit = (unsigned)(value.data[i] - '0');
        if (digit > 9 || result > (SIZE_MAX - digit) / 10) return 0;
        result = result * 10 + digit;
    }
    *out = result;
    return 1;
}

static int parse_checksum(span value, uint32_t *out)
{
    value = trim(value);
    if (!value.size) return 0;
    int negative = *value.data == '-';
    if (negative || *value.data == '+') {
        ++value.data;
        --value.size;
    }
    size_t magnitude;
    if (!parse_size(value, &magnitude) || magnitude > INT32_MAX + (uint32_t)negative) {
        return 0;
    }
    *out = negative ? 0u - (uint32_t)magnitude : (uint32_t)magnitude;
    return 1;
}

static int parse_checksum_pair(span value, uint32_t *r, uint32_t *d)
{
    if (value.size < 5 || value.data[0] != '(' || value.data[value.size - 1] != ')') {
        return 0;
    }
    const char *comma = memchr(value.data, ',', value.size);
    if (!comma) return 0;
    size_t index = (size_t)(comma - value.data);
    return parse_checksum((span){value.data + 1, index - 1}, r) &&
           parse_checksum((span){comma + 1, value.size - index - 2}, d);
}

static int parse_double(span value, double *out)
{
    char number[128];
    size_t used = 0;
    const char *decimal = localeconv()->decimal_point;
    size_t decimal_size = strlen(decimal);
    if (!value.size || value.size >= sizeof(number)) return 0;
    for (size_t i = 0; i < value.size; ++i) {
        char c = value.data[i];
        if (c == '.') {
            if (decimal_size >= sizeof(number) - used) return 0;
            memcpy(number + used, decimal, decimal_size);
            used += decimal_size;
        } else {
            if (!(c >= '0' && c <= '9') && c != 'e' && c != 'E' && c != '+' && c != '-') {
                return 0;
            }
            if (used + 1 == sizeof(number)) return 0;
            number[used++] = c;
        }
    }
    number[used] = '\0';
    char *end;
    double result = strtod(number, &end);
    if (*end || !isfinite(result)) return 0;
    *out = result;
    return 1;
}

static int parse_tuple(span value, size_t count, double *out)
{
    if (value.size < 3 || value.data[0] != '(' || value.data[value.size - 1] != ')') {
        return 0;
    }
    span remaining = {value.data + 1, value.size - 2};
    for (size_t i = 0; i + 1 < count; ++i) {
        const char *comma = memchr(remaining.data, ',', remaining.size);
        if (!comma) return 0;
        size_t length = (size_t)(comma - remaining.data);
        if (!parse_double(trim((span){remaining.data, length}), &out[i])) return 0;
        remaining.data = comma + 1;
        remaining.size -= length + 1;
    }
    return parse_double(trim(remaining), &out[count - 1]);
}

static int checked_mul(size_t a, size_t b, size_t *product)
{
    if (b && a > SIZE_MAX / b) return 0;
    *product = a * b;
    return 1;
}

static int layout_sizes(const rf2_tgm_layout *layout, size_t *lookup_size,
                        size_t *d7_size, size_t *d13_size)
{
    if (layout->node_count < 2 || layout->node_count > SIZE_MAX - 6) return 0;
    size_t stride, count = 1;
    if (!checked_mul(layout->node_count + 6, 32, &stride)) return 0;
    for (size_t i = 0; i < 3; ++i) {
        if (!layout->axis_counts[i] || !checked_mul(count, layout->axis_counts[i], &count)) {
            return 0;
        }
    }
    return checked_mul(count, stride, lookup_size) &&
           checked_mul(layout->node_count, 12 * 7 * 4, d7_size) &&
           checked_mul(layout->node_count, 12 * 13 * 4, d13_size);
}

const char *rf2_tgm_status_message(rf2_tgm_status status)
{
    switch (status) {
    case RF2_TGM_OK: return "ok";
    case RF2_TGM_INVALID_ARGUMENT: return "invalid codec argument";
    case RF2_TGM_MISSING_PAYLOAD: return "missing LookupV2 payload";
    case RF2_TGM_UNSUPPORTED_VERSION: return "unsupported TGM payload version";
    case RF2_TGM_INVALID_FORMAT: return "invalid TGM payload format";
    case RF2_TGM_INVALID_SHAPE: return "payload shape differs from the declared QSA layout";
    case RF2_TGM_CHECKSUM_MISMATCH: return "TGM payload checksum mismatch";
    case RF2_TGM_OUT_OF_MEMORY: return "could not allocate TGM payload storage";
    }
    return "unknown TGM codec status";
}

const char *rf2_tgm_patch_name(size_t case_index)
{
    return case_index < RF2_TGM_PATCH_CASES ? patch_names[case_index] : NULL;
}

static rf2_tgm_status read_layout(const char *text, size_t text_size, rf2_tgm_layout *out,
                                  const rf2_tgm_layout *capacity, double *const values[3],
                                  double patch_forces[2])
{
    static const char *const axes[3] = {"GaugePressure", "CarcassTemperature", "RotationSquared"};
    static const char *const force_keys[2] = {"LateralTestForce", "LongitudinalTestForce"};
    if (!text || !out || memchr(text, '\0', text_size)) return RF2_TGM_INVALID_ARGUMENT;
    span remaining = {text, text_size};
    size_t bom = bom_size(remaining);
    remaining.data += bom;
    remaining.size -= bom;
    section current = SECTION_NONE;
    rf2_tgm_layout layout = {0};
    double previous[3] = {0};
    /* Native QSA constructor defaults (qsa_patch_force_defaults_v2). */
    double forces[2] = {2500.0, 2500.0};
    int force_present[2] = {0};
    int saw_qsa = 0;
    while (remaining.size) {
        span line = next_line(&remaining);
        section next = section_kind(line);
        if (next != SECTION_NONE) {
            if (next == SECTION_QSA && saw_qsa++) return RF2_TGM_INVALID_FORMAT;
            current = next;
            continue;
        }
        span key, value;
        if (current != SECTION_QSA || !assignment(line, &key, &value)) continue;
        value = scalar(value);
        if (patch_forces) {
            for (size_t i = 0; i < 2; ++i) {
                if (!equals(key, force_keys[i])) continue;
                if (force_present[i] || !parse_double(value, &forces[i]) || forces[i] < 0.0) {
                    return RF2_TGM_INVALID_FORMAT;
                }
                force_present[i] = 1;
            }
        }
        if (equals(key, "NumNodes")) {
            if (layout.node_count || !parse_size(value, &layout.node_count) || layout.node_count < 2) {
                return RF2_TGM_INVALID_FORMAT;
            }
        }
        for (size_t i = 0; i < 3; ++i) {
            if (equals(key, axes[i])) {
                double axis_value;
                size_t index = layout.axis_counts[i];
                if (!parse_double(value, &axis_value) || (index && axis_value <= previous[i])) {
                    return RF2_TGM_INVALID_FORMAT;
                }
                if (values) {
                    if (index >= capacity->axis_counts[i]) return RF2_TGM_INVALID_SHAPE;
                    values[i][index] = axis_value;
                }
                previous[i] = axis_value;
                ++layout.axis_counts[i];
            }
        }
    }
    size_t lookup, d7, d13;
    if (!layout_sizes(&layout, &lookup, &d7, &d13)) return RF2_TGM_INVALID_SHAPE;
    if (patch_forces) memcpy(patch_forces, forces, sizeof forces);
    *out = layout;
    return RF2_TGM_OK;
}

rf2_tgm_status rf2_tgm_read_layout(const char *text, size_t text_size,
                                  rf2_tgm_layout *out)
{
    return read_layout(text, text_size, out, NULL, NULL, NULL);
}

rf2_tgm_status rf2_tgm_read_axes(const char *text, size_t text_size,
                                const rf2_tgm_layout *layout, double *const values[3])
{
    return rf2_tgm_read_patch_axes(text, text_size, layout, values, NULL);
}

rf2_tgm_status rf2_tgm_read_patch_axes(const char *text, size_t text_size,
                                      const rf2_tgm_layout *layout, double *const values[3],
                                      double patch_forces[2])
{
    if (!layout || !values || !values[0] || !values[1] || !values[2]) {
        return RF2_TGM_INVALID_ARGUMENT;
    }
    rf2_tgm_layout observed;
    rf2_tgm_status status = read_layout(text, text_size, &observed, layout, values, patch_forces);
    if (status != RF2_TGM_OK) return status;
    if (layout->node_count != observed.node_count ||
        memcmp(layout->axis_counts, observed.axis_counts, sizeof(layout->axis_counts))) {
        return RF2_TGM_INVALID_SHAPE;
    }
    return RF2_TGM_OK;
}

rf2_tgm_status rf2_tgm_read_profile(const char *text, size_t text_size, size_t node_count,
                                   double *geometry, double *camber_limit_degrees)
{
    if (!text || !geometry || !camber_limit_degrees || node_count < 2 ||
        node_count > SIZE_MAX / (3 * sizeof(double)) || memchr(text, '\0', text_size)) {
        return RF2_TGM_INVALID_ARGUMENT;
    }
    span remaining = {text, text_size};
    size_t bom = bom_size(remaining);
    remaining.data += bom;
    remaining.size -= bom;
    section current = SECTION_NONE;
    size_t nodes = 0;
    int has_geometry = 0, has_camber = 0;
    double camber;
    while (remaining.size) {
        span line = next_line(&remaining);
        section next = section_kind(line);
        if (next != SECTION_NONE) {
            if (current == SECTION_NODE && !has_geometry) return RF2_TGM_INVALID_FORMAT;
            current = next;
            if (current == SECTION_NODE) {
                if (nodes >= node_count) return RF2_TGM_INVALID_SHAPE;
                ++nodes;
                has_geometry = 0;
            }
            continue;
        }
        if (current != SECTION_NODE && current != SECTION_QSA) continue;
        span key, value;
        if (!assignment(line, &key, &value)) continue;
        if (current == SECTION_NODE && equals(key, "Geometry")) {
            double *node = geometry + 3 * (nodes - 1);
            if (has_geometry || !parse_tuple(scalar(value), 3, node) || node[2] < 0.0) {
                return RF2_TGM_INVALID_FORMAT;
            }
            has_geometry = 1;
        } else if (current == SECTION_QSA && equals(key, "RealtimeCamberLimit")) {
            value = scalar(value);
            int valid = value.size && (value.data[0] == '(' ? parse_tuple(value, 1, &camber)
                                                         : parse_double(value, &camber));
            if (has_camber || !valid) return RF2_TGM_INVALID_FORMAT;
            has_camber = 1;
        }
    }
    if (!has_camber || (current == SECTION_NODE && !has_geometry)) return RF2_TGM_INVALID_FORMAT;
    if (nodes != node_count) return RF2_TGM_INVALID_SHAPE;
    *camber_limit_degrees = camber;
    return RF2_TGM_OK;
}

rf2_tgm_status rf2_tgm_read_lookup_scales(const char *text, size_t text_size,
                                         rf2_tgm_lookup_scales *out)
{
    if (!text || !out || memchr(text, '\0', text_size)) return RF2_TGM_INVALID_ARGUMENT;
    enum { SIZE, MASS_INERTIA, OVERRIDE, RING_STANDARD, TOTAL_STANDARD, COUNT };
    static const char *const keys[COUNT] = {
        "SizeMultiplier", "MassInertiaMultiplier", "TemporaryRingMassInertia",
        "RingInertiaStandard", "TotalInertiaStandard"
    };
    span fields[COUNT] = {{0}};
    unsigned duplicates = 0;
    span remaining = {text, text_size};
    size_t bom = bom_size(remaining);
    remaining.data += bom;
    remaining.size -= bom;
    section current = SECTION_NONE;
    while (remaining.size) {
        span line = next_line(&remaining);
        section next = section_kind(line);
        if (next != SECTION_NONE) {
            current = next;
            continue;
        }
        if (current != SECTION_QSA && current != SECTION_REALTIME) continue;
        span key, value;
        if (!assignment(line, &key, &value)) continue;
        size_t first = current == SECTION_REALTIME ? SIZE : RING_STANDARD;
        size_t last = current == SECTION_REALTIME ? OVERRIDE + 1 : COUNT;
        for (size_t i = first; i < last; ++i) {
            if (equals(key, keys[i])) {
                if (fields[i].data) duplicates |= 1u << i;
                fields[i] = scalar(value);
                break;
            }
        }
    }
    rf2_tgm_lookup_scales scales = {0};
    double components[4];
    unsigned required = (1u << SIZE) | (1u << MASS_INERTIA) | (1u << OVERRIDE);
    if ((duplicates & required) || !parse_tuple(fields[SIZE], 2, scales.coordinate_scales) ||
        !parse_tuple(fields[MASS_INERTIA], 4, components)) return RF2_TGM_INVALID_FORMAT;
    memcpy(scales.inertia_multipliers, components + 1, sizeof(scales.inertia_multipliers));
    if (fields[OVERRIDE].data) {
        if (!parse_tuple(fields[OVERRIDE], 4, components)) return RF2_TGM_INVALID_FORMAT;
        if (components[1] > 0.0 && components[2] > 0.0 && components[3] > 0.0) {
            unsigned standard = (1u << RING_STANDARD) | (1u << TOTAL_STANDARD);
            if ((duplicates & standard) || !parse_tuple(fields[RING_STANDARD], 3, scales.source_ring_inertia) ||
                !parse_tuple(fields[TOTAL_STANDARD], 3, scales.source_total_inertia)) {
                return RF2_TGM_INVALID_FORMAT;
            }
            for (size_t i = 0; i < 3; ++i) {
                if (scales.source_ring_inertia[i] <= 0.0) return RF2_TGM_INVALID_FORMAT;
            }
            memcpy(scales.inertia_override, components + 1, sizeof(scales.inertia_override));
            scales.has_inertia_override = 1;
        }
    }
    *out = scales;
    return RF2_TGM_OK;
}

static uint32_t checksum(const uint8_t *bytes, size_t size, int patch)
{
    uint32_t weight = patch ? 7829u : 15249u;
    uint32_t increment = patch ? 17u : 13u;
    uint32_t result = patch ? 531u : 0u;
    for (size_t i = 0; i < size; i += 2) {
        uint32_t word = bytes[i] | (uint32_t)bytes[i + 1] << 8;
        result += word * weight;
        weight = (weight + increment) & 32767u;
        if (weight < increment) weight += increment;
    }
    return result;
}

static rf2_tgm_status decode_line(span value, uint8_t **out, size_t *size, size_t max_size)
{
    if (value.size % 5) return RF2_TGM_INVALID_FORMAT;
    size_t words = value.size / 5;
    if (words > (max_size - *size) / 4) return RF2_TGM_INVALID_SHAPE;
    if (!words) return RF2_TGM_OK;
    if (!*out) {
        *out = malloc(max_size);
        if (!*out) return RF2_TGM_OUT_OF_MEMORY;
    }
    uint8_t *dest = *out + *size;
    for (size_t i = 0; i < words; ++i) {
        uint64_t word = 0;
        for (size_t digit = 0; digit < 5; ++digit) {
            unsigned code = (unsigned)(value.data[i * 5 + digit] - '*');
            if (code >= 85u) return RF2_TGM_INVALID_FORMAT;
            word = word * 85 + code;
        }
        if (word > UINT32_MAX) return RF2_TGM_INVALID_FORMAT;
        for (size_t byte = 0; byte < 4; ++byte) dest[i * 4 + byte] = (uint8_t)(word >> (8 * byte));
    }
    *size += words * 4;
    return RF2_TGM_OK;
}

void rf2_tgm_payload_free(rf2_tgm_payload *payload)
{
    if (!payload) return;
    free(payload->lookup);
    for (size_t i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        free(payload->patches[i].r);
        free(payload->patches[i].d);
    }
    *payload = (rf2_tgm_payload){0};
}

typedef struct {
    int found;
    int version;
} section_record;

typedef struct {
    int found;
    int has_checksum;
    uint32_t r_crc;
    uint32_t d_crc;
} patch_record;

static int patch_index(span line)
{
    line = scalar(line);
    if (!line.size || line.data[line.size - 1] != ':') return -1;
    --line.size;
    for (size_t i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        if (equals(line, patch_names[i])) return (int)i;
    }
    return -1;
}

static int payload_version(span value)
{
    if (equals(value, "1.103")) return 103;
    if (equals(value, "1.104")) return 104;
    return 0;
}

rf2_tgm_status rf2_tgm_read_payload(const char *text, size_t text_size,
                                   rf2_tgm_payload *out)
{
    if (!out) return RF2_TGM_INVALID_ARGUMENT;
    rf2_tgm_payload payload = {0};
    rf2_tgm_status status = rf2_tgm_read_layout(text, text_size, &payload.layout);
    if (status != RF2_TGM_OK) return status;
    size_t lookup_size, d7_size, d13_size;
    if (!layout_sizes(&payload.layout, &lookup_size, &d7_size, &d13_size)) {
        return RF2_TGM_INVALID_SHAPE;
    }
    span remaining = {text, text_size};
    size_t bom = bom_size(remaining);
    remaining.data += bom;
    remaining.size -= bom;

    section_record lookup = {0}, patch = {0};
    patch_record cases[RF2_TGM_PATCH_CASES] = {{0}};
    section current = SECTION_NONE;
    uint32_t lookup_crc = 0;
    int has_lookup_crc = 0, current_case = -1, case_count = 0;
    while (remaining.size) {
        span line = trim(next_line(&remaining));
        section next = section_kind(line);
        if (next != SECTION_NONE) {
            current = next;
            current_case = -1;
            if ((current == SECTION_LOOKUP && lookup.found++) ||
                (current == SECTION_PATCH && patch.found++)) {
                status = RF2_TGM_INVALID_FORMAT;
                goto fail;
            }
            continue;
        }
        if (current != SECTION_LOOKUP && current != SECTION_PATCH) continue;
        if (!line.size || *line.data == '/' || *line.data == ';') continue;
        span key, value;
        if (!assignment(line, &key, &value)) {
            if (current != SECTION_PATCH || (current_case = patch_index(line)) < 0 ||
                cases[current_case].found++) {
                status = RF2_TGM_INVALID_FORMAT;
                goto fail;
            }
            ++case_count;
            continue;
        }
        if (equals(key, "Version")) {
            section_record *record = current == SECTION_LOOKUP ? &lookup : &patch;
            if (record->version) {
                status = RF2_TGM_INVALID_FORMAT;
                goto fail;
            }
            record->version = payload_version(scalar(value));
            if (!record->version) {
                status = RF2_TGM_UNSUPPORTED_VERSION;
                goto fail;
            }
        } else if (current == SECTION_LOOKUP && equals(key, "P")) {
            if (lookup_size > text_size) {
                status = RF2_TGM_INVALID_SHAPE;
                goto fail;
            }
            status = decode_line(value, &payload.lookup, &payload.lookup_size, lookup_size);
        } else if (current == SECTION_LOOKUP && equals(key, "Checksum")) {
            if (has_lookup_crc++ || !parse_checksum(scalar(value), &lookup_crc)) {
                status = RF2_TGM_INVALID_FORMAT;
            }
        } else if (current == SECTION_PATCH && equals(key, "DeflectionStepSize")) {
            if (payload.deflection_step > 0.0 || !parse_double(scalar(value), &payload.deflection_step) ||
                payload.deflection_step <= 0.0) {
                status = RF2_TGM_INVALID_FORMAT;
            }
        } else if (current == SECTION_PATCH && current_case >= 0) {
            rf2_tgm_patch_payload *item = &payload.patches[current_case];
            patch_record *record = &cases[current_case];
            if (equals(key, "R")) {
                status = decode_line(value, &item->r, &item->r_size, 128);
            } else if (equals(key, "D")) {
                status = d7_size > text_size ? RF2_TGM_INVALID_SHAPE :
                    decode_line(value, &item->d, &item->d_size, d13_size);
            } else if (equals(key, "C")) {
                if (record->has_checksum++ || !parse_checksum_pair(scalar(value), &record->r_crc, &record->d_crc)) {
                    status = RF2_TGM_INVALID_FORMAT;
                }
            } else {
                status = RF2_TGM_INVALID_FORMAT;
            }
        } else {
            status = RF2_TGM_INVALID_FORMAT;
        }
        if (status != RF2_TGM_OK) goto fail;
    }
    if (!lookup.found) {
        status = RF2_TGM_MISSING_PAYLOAD;
        goto fail;
    }
    if (!lookup.version || !has_lookup_crc ||
        (patch.found && (!patch.version || !case_count || payload.deflection_step <= 0.0))) {
        status = RF2_TGM_INVALID_FORMAT;
        goto fail;
    }
    if (payload.lookup_size != lookup_size) {
        status = RF2_TGM_INVALID_SHAPE;
        goto fail;
    }
    if (lookup_crc != checksum(payload.lookup, payload.lookup_size, 0)) {
        status = RF2_TGM_CHECKSUM_MISMATCH;
        goto fail;
    }
    for (size_t i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        const patch_record *record = &cases[i];
        const rf2_tgm_patch_payload *item = &payload.patches[i];
        if (!record->found) continue;
        if (!record->has_checksum) {
            status = RF2_TGM_INVALID_FORMAT;
            goto fail;
        }
        if (item->r_size != 128 ||
            (item->d_size != d13_size && (patch.version != 103 || item->d_size != d7_size))) {
            status = RF2_TGM_INVALID_SHAPE;
            goto fail;
        }
        if (record->r_crc != checksum(item->r, item->r_size, 1) ||
            record->d_crc != checksum(item->d, item->d_size, 1)) {
            status = RF2_TGM_CHECKSUM_MISMATCH;
            goto fail;
        }
    }
    *out = payload;
    return RF2_TGM_OK;

fail:
    rf2_tgm_payload_free(&payload);
    return status;
}

static int append(buffer *out, const char *data, size_t size)
{
    if (size >= SIZE_MAX - out->size) return 0;
    size_t needed = out->size + size + 1;
    if (needed > out->capacity) {
        size_t capacity = out->capacity ? out->capacity : 4096;
        while (capacity < needed) {
            capacity = capacity > SIZE_MAX / 2 ? needed : capacity * 2;
        }
        char *new_data = realloc(out->data, capacity);
        if (!new_data) return 0;
        out->data = new_data;
        out->capacity = capacity;
    }
    memcpy(out->data + out->size, data, size);
    out->size += size;
    out->data[out->size] = '\0';
    return 1;
}

static int append_line(buffer *out, const char *line, const char *nl, size_t nl_size)
{
    return append(out, line, strlen(line)) && append(out, nl, nl_size);
}

static int encode_stream(buffer *out, char key, const uint8_t *bytes, size_t size,
                         const char *nl, size_t nl_size)
{
    char line[2 + 125];
    line[0] = key;
    line[1] = '=';
    for (size_t pos = 0; pos < size;) {
        size_t words = (size - pos) / 4;
        if (words > 25) words = 25;
        for (size_t i = 0; i < words; ++i) {
            uint32_t word = (uint32_t)bytes[pos] | (uint32_t)bytes[pos + 1] << 8 |
                            (uint32_t)bytes[pos + 2] << 16 | (uint32_t)bytes[pos + 3] << 24;
            pos += 4;
            for (size_t digit = 5; digit > 0; --digit) {
                line[2 + i * 5 + digit - 1] = (char)('*' + word % 85);
                word /= 85;
            }
        }
        if (!append(out, line, 2 + words * 5) || !append(out, nl, nl_size)) return 0;
    }
    return 1;
}

static int64_t signed_checksum(uint32_t word)
{
    return word <= INT32_MAX ? (int64_t)word : (int64_t)word - INT64_C(4294967296);
}

static void format_deflection(char line[128], double value)
{
    const char *decimal = localeconv()->decimal_point;
    snprintf(line, 128, "DeflectionStepSize=%.17g", value);
    if (strcmp(decimal, ".") != 0) {
        char *point = strstr(line + sizeof("DeflectionStepSize=") - 1, decimal);
        if (point) {
            size_t size = strlen(decimal);
            *point = '.';
            memmove(point + 1, point + size, strlen(point + size) + 1);
        }
    }
}

static int append_payload(buffer *out, const rf2_tgm_payload *payload, int has_patch,
                          const char *nl, size_t nl_size)
{
    char line[128];
    int64_t crc = signed_checksum(checksum(payload->lookup, payload->lookup_size, 0));
    snprintf(line, sizeof(line), "Checksum=%" PRId64, crc);
    if (!append_line(out, "[LookupV2]", nl, nl_size) ||
        !append_line(out, "Version=1.103", nl, nl_size) ||
        !encode_stream(out, 'P', payload->lookup, payload->lookup_size, nl, nl_size) ||
        !append_line(out, line, nl, nl_size)) return 0;
    if (!has_patch) return 1;
    format_deflection(line, payload->deflection_step);
    if (!append(out, nl, nl_size) || !append_line(out, "[PatchV1]", nl, nl_size) ||
        !append_line(out, "Version=1.103", nl, nl_size) || !append_line(out, line, nl, nl_size)) {
        return 0;
    }
    for (size_t i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        const rf2_tgm_patch_payload *item = &payload->patches[i];
        if (!item->r_size) continue;
        snprintf(line, sizeof(line), "%s:", patch_names[i]);
        if (!append_line(out, line, nl, nl_size) ||
            !encode_stream(out, 'R', item->r, item->r_size, nl, nl_size) ||
            !encode_stream(out, 'D', item->d, item->d_size, nl, nl_size)) return 0;
        int64_t r_crc = signed_checksum(checksum(item->r, item->r_size, 1));
        int64_t d_crc = signed_checksum(checksum(item->d, item->d_size, 1));
        snprintf(line, sizeof(line), "C=(%" PRId64 ",%" PRId64 ")", r_crc, d_crc);
        if (!append_line(out, line, nl, nl_size)) return 0;
    }
    return 1;
}

rf2_tgm_status rf2_tgm_replace_payload(const char *text, size_t text_size,
                                      const rf2_tgm_payload *payload,
                                      char **out, size_t *out_size)
{
    if (!payload || !out || !out_size) return RF2_TGM_INVALID_ARGUMENT;
    rf2_tgm_layout layout;
    rf2_tgm_status status = rf2_tgm_read_layout(text, text_size, &layout);
    if (status != RF2_TGM_OK) return status;
    size_t lookup_size, d7_size, d13_size;
    if (layout.node_count != payload->layout.node_count ||
        memcmp(layout.axis_counts, payload->layout.axis_counts, sizeof(layout.axis_counts)) ||
        !layout_sizes(&layout, &lookup_size, &d7_size, &d13_size) ||
        !payload->lookup || payload->lookup_size != lookup_size) return RF2_TGM_INVALID_SHAPE;

    int has_patch = 0;
    for (size_t i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        const rf2_tgm_patch_payload *item = &payload->patches[i];
        if (!item->r_size && !item->d_size) continue;
        if (!item->r || !item->d || item->r_size != 128 ||
            (item->d_size != d7_size && item->d_size != d13_size)) return RF2_TGM_INVALID_SHAPE;
        has_patch = 1;
    }
    if (has_patch && (!isfinite(payload->deflection_step) || payload->deflection_step <= 0.0)) {
        return RF2_TGM_INVALID_FORMAT;
    }
    const char *first_newline = memchr(text, '\n', text_size);
    int use_crlf = first_newline && first_newline > text && first_newline[-1] == '\r';
    const char *nl = use_crlf ? "\r\n" : "\n";
    size_t nl_size = use_crlf ? 2 : 1;
    buffer output = {0};
    span remaining = {text, text_size};
    size_t bom = bom_size(remaining);
    if (bom && !append(&output, text, bom)) goto oom;
    remaining.data += bom;
    remaining.size -= bom;
    int omit = 0;
    int inserted = 0;
    while (remaining.size) {
        span line = next_line(&remaining);
        section current = section_kind(line);
        if (current != SECTION_NONE) {
            omit = current == SECTION_LOOKUP || current == SECTION_LEGACY || current == SECTION_PATCH;
            if (omit && !inserted) {
                if (!append_payload(&output, payload, has_patch, nl, nl_size)) goto oom;
                inserted = 1;
            }
        }
        if (!omit && !append(&output, line.data, line.size)) goto oom;
    }
    if (!inserted) {
        if (output.size && output.data[output.size - 1] != '\n' && !append(&output, nl, nl_size)) goto oom;
        if (!append(&output, nl, nl_size) || !append_payload(&output, payload, has_patch, nl, nl_size)) goto oom;
    }
    *out = output.data;
    *out_size = output.size;
    return RF2_TGM_OK;

oom:
    free(output.data);
    return RF2_TGM_OUT_OF_MEMORY;
}

void rf2_tgm_text_free(char *text)
{
    free(text);
}
