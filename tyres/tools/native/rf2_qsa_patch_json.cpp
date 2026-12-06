/* Canonical finite binary64 JSON arrays for the V6 checkpoint. Python uses
 * shortest round-trip digits, fixed notation for decimal exponents [-4,16)
 * and a trailing .0 for fixed integers. Preserve the sign of negative zero. */
#include <charconv>
#include <cmath>
#include <cstddef>
#include <cstring>

namespace {

char *append_number(double value, char *out)
{
    if (!std::isfinite(value))
        return nullptr;
    if (std::signbit(value)) {
        *out++ = '-';
        value = -value;
    }

    char tmp[64];
    auto conversion = std::to_chars(tmp, tmp + sizeof(tmp), value, std::chars_format::scientific);
    if (conversion.ec != std::errc{})
        return nullptr;
    auto exponent_pos = static_cast<const char *>(std::memchr(tmp, 'e', conversion.ptr - tmp));
    if (!exponent_pos || exponent_pos + 2 >= conversion.ptr)
        return nullptr;
    int exponent = 0;
    for (const char *p = exponent_pos + 2; p < conversion.ptr; ++p)
        exponent = 10 * exponent + (*p - '0');
    if (exponent_pos[1] == '-')
        exponent = -exponent;
    if (exponent < -4 || exponent >= 16) {
        const auto length = conversion.ptr - tmp;
        std::memcpy(out, tmp, length);
        return out + length;
    }
    if (exponent < 0) {
        *out++ = '0';
        *out++ = '.';
        for (int i = -1; i > exponent; --i)
            *out++ = '0';
    }
    int digits = 0;
    for (const char *p = tmp; p < exponent_pos; ++p) {
        if (*p == '.')
            continue;
        if (exponent >= 0 && digits == exponent + 1)
            *out++ = '.';
        *out++ = *p;
        ++digits;
    }
    if (exponent >= 0 && digits <= exponent + 1) {
        while (digits++ < exponent + 1)
            *out++ = '0';
        *out++ = '.';
        *out++ = '0';
    }
    return out;
}

char *append_array(const double *&input, const size_t *shape, size_t dims, char *out)
{
    *out++ = '[';
    for (size_t i = 0; i < shape[0]; ++i) {
        if (i)
            *out++ = ',';
        out = dims == 1 ? append_number(*input++, out) : append_array(input, shape + 1, dims - 1, out);
        if (!out)
            return nullptr;
    }
    *out++ = ']';
    return out;
}
}

extern "C" __declspec(dllexport) ptrdiff_t rf2_qsa_json_array(
    const double *input, size_t count, const size_t *shape, size_t dims, char *out, size_t capacity)
{
    if (!input || !shape || !out || dims == 0 || dims > 3 || !count || capacity < 2)
        return -1;
    size_t product = 1;
    for (size_t i = 0; i < dims; ++i) {
        if (!shape[i] || shape[i] > count / product)
            return -1;
        product *= shape[i];
    }
    // At most 24 bytes per double plus commas and three levels of brackets.
    if (product != count || count > (capacity - 2) / 32)
        return -1;
    char *end = append_array(input, shape, dims, out);
    return end ? end - out : -1;
}
