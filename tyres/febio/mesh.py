"""Conforming HEX8 sweep of a bead-to-bead profile around the x axis (SI).

Logical indices (i, j, k) run in the positive circumferential, meridional
and inside-to-outside directions. FEBio node and element IDs start at one.
The mesh has one shared ring at the seam. No angular endpoint is duplicated.
"""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
import math


Vec3 = tuple[float, float, float]
Face = tuple[int, int, int, int]
_EPS = 64 * math.ulp(1.0)
_GAUSS = ((1 - 1 / math.sqrt(3)) / 2, (1 + 1 / math.sqrt(3)) / 2)


@dataclass(frozen=True, slots=True)
class Hex:
    id: int
    nodes: tuple[int, ...]
    layer: int
    active: bool  # False selects this layer's fill_rubber, with no fibres.
    i: int
    j: int
    k: int
    e_circ: Vec3
    e_meridian: Vec3


@dataclass(frozen=True, slots=True)
class Mesh:
    nodes: tuple[Vec3, ...]
    elements: tuple[Hex, ...]
    inside: tuple[Face, ...]
    exterior: tuple[Face, ...]
    bead_start: tuple[int, ...]
    bead_end: tuple[int, ...]
    angles: tuple[float, ...]
    stations: tuple[float, ...]
    fractions: tuple[float, ...]
    min_jacobian_m3: float
    volume_m3: float

    def node_id(self, i, j, k):
        if not (0 <= j < len(self.stations) and 0 <= k < len(self.fractions)):
            raise IndexError("Profile or thickness index outside the mesh")
        return 1 + ((i % len(self.angles)) * len(self.stations) + j) * len(self.fractions) + k


def _number(value, name):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def _count(value, name, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return value


def _angles(mesh):
    count = _count(mesh.get("sectors"), "sectors", 3)
    near = _count(mesh.get("near_sectors", 0), "near_sectors", 0)
    if near == 0:
        return tuple(-math.pi + math.tau * i / count for i in range(count))
    half = _number(mesh.get("near_half_angle_rad"), "near_half_angle_rad")
    if not 0 < half < math.pi or near >= count:
        raise ValueError("Grading requires 0 < near_half_angle_rad < pi and near_sectors < sectors")
    far = count - near
    near_width = 2 * half / near
    far_length = math.tau - 2 * half
    # Keep the contact strip uniform. Distribute the extra arc length smoothly
    # and symmetrically towards the crown opposite the road.
    base = min(near_width, far_length / far)
    weights = [math.sin(math.pi * (i + 0.5) / far)**2 for i in range(far)]
    scale = (far_length - far * base) / math.fsum(weights)
    angles = [-half + 2 * half * i / near for i in range(near)]
    angle = half
    for weight in weights:
        angles.append(angle)
        angle += base + scale * weight
    return tuple(angles)


def _edge(point, key):
    pair = point.get(key)
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        raise ValueError(f"{key} must contain axial position and radius in metres")
    x, r = (_number(v, key) for v in pair)
    if r <= 0:
        raise ValueError(f"{key} radius must be positive")
    return x, r


def _difference(a, b):
    return a[0] - b[0], a[1] - b[1]


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _simple_boundary(points):
    """Local Jacobian tests alone cannot exclude intersecting non-adjacent strips."""
    edges = list(zip(points, points[1:] + points[:1]))

    def straddles(a, b, c, d):
        ab = _difference(b, a)
        p = _cross(ab, _difference(c, a))
        q = _cross(ab, _difference(d, a))
        return min(p, q) <= 0 <= max(p, q)

    for i, (a, b) in enumerate(edges):
        for j in range(i + 2, len(edges)):
            if i == 0 and j == len(edges) - 1:
                continue
            c, d = edges[j]
            if any(max(a[k], b[k]) < min(c[k], d[k]) or
                   max(c[k], d[k]) < min(a[k], b[k]) for k in (0, 1)):
                continue
            if straddles(a, b, c, d) and straddles(c, d, a, b):
                raise ValueError(f"Profile boundary intersects at edges {i} and {j}")


def _layer_grid(layers):
    if not isinstance(layers, (list, tuple)) or not layers:
        raise ValueError("At least one layer is required")
    names = set()
    fractions = [0.0]
    owners = []
    ranges = []
    for index, layer in enumerate(layers):
        if not isinstance(layer, dict):
            raise ValueError(f"Layer {index} must be an object")
        name = layer.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("Layer names must be nonempty and unique")
        names.add(name)
        start = _number(layer.get("start_s", 0), "start_s")
        end = _number(layer.get("end_s", 1), "end_s")
        if not 0 <= start < end <= 1 or end - start <= _EPS:
            raise ValueError(f"Invalid meridional range in layer {name}")
        ranges.append((start, end))
        for key in (("rubber", "fill_rubber") if start > 0 or end < 1 else ("rubber",)):
            if not isinstance(layer.get(key), str) or not layer[key].strip():
                raise ValueError(f"Layer {name} requires {key}")
        width = _number(layer.get("thickness_fraction"), "thickness_fraction")
        n = _count(layer.get("subdivisions", 1), "subdivisions")
        if width / n <= _EPS:
            raise ValueError(f"Non-positive or unresolved thickness in layer {name}")
        offset = fractions[-1]
        fractions.extend(offset + width * k / n for k in range(1, n + 1))
        owners.extend([index] * n)
    if abs(fractions[-1] - 1.0) > 1e-12 or fractions[-2] >= 1.0:
        raise ValueError("Layer thickness fractions must sum to one")
    fractions[-1] = 1.0
    return tuple(fractions), owners, ranges


def _lerp(a, b, t):
    if t == 0 or t == 1:
        return a if t == 0 else b
    return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])


def _coarsen_profile(stations, anchors, coarsening):
    if not isinstance(coarsening, (list, tuple)) or len(coarsening) != 3:
        raise ValueError("Profile coarsening needs a protected start, protected end and interval group size")
    lower, upper, size = (_number(value, "profile coarsening") for value in coarsening)
    if not (0 <= lower < upper <= 1 and upper - lower > _EPS and size >= 2 and size.is_integer()):
        raise ValueError("Profile coarsening needs 0 <= start < end <= 1 and an integer group size of at least two")

    start = bisect_right(stations, lower) - 1
    end = bisect_left(stations, upper)
    indices = {value: index for index, value in enumerate(stations)}
    retained = set(range(start, end + 1))
    retained.update(indices[value] for value in anchors)
    boundaries = sorted(retained)
    stride = int(size)
    # Count away from the protected region on each side so symmetric inputs stay symmetric.
    for left, right in zip(boundaries, boundaries[1:]):
        if right <= start:
            retained.update(range(right - stride, left, -stride))
        elif left >= end:
            retained.update(range(left + stride, right, stride))
    return tuple(stations[index] for index in sorted(retained))


def _section(profile, intervals, ranges, fractions, refinement=None, coarsening=None):
    if (not isinstance(profile, (list, tuple)) or len(profile) < 2 or
            any(not isinstance(p, dict) for p in profile)):
        raise ValueError("A profile needs at least two stations")
    s = [_number(p.get("s"), "profile.s") for p in profile]
    if s[0] != 0 or s[-1] != 1 or any(b - a <= _EPS for a, b in zip(s, s[1:])):
        raise ValueError("Profile s must increase strictly from 0 to 1")
    inside = [_edge(p, "inner_m") for p in profile]
    outside = [_edge(p, "outer_m") for p in profile]
    _simple_boundary(inside + outside[::-1])

    # Keep explicit profile vertices when a uniform division coincides to roundoff.
    candidates = [(u, 0) for u in s]
    candidates.extend((u, 1) for pair in ranges for u in pair)
    candidates.extend((j / intervals, 2) for j in range(1, intervals))
    if refinement is not None:
        if not isinstance(refinement, (list, tuple)) or len(refinement) != 3:
            raise ValueError("Profile refinement needs a start, an end and a subdivision count")
        lower, upper, count = (_number(value, "profile refinement") for value in refinement)
        if not (0 <= lower < upper <= 1 and upper - lower > _EPS and count >= 2 and count.is_integer()):
            raise ValueError("Profile refinement needs 0 <= start < end <= 1 and at least two integer subdivisions")
        subdivisions = int(count)
        candidates.extend(((lower, 2), (upper, 2)))
    selected = []
    for u, priority in sorted(candidates):
        if not selected or u - selected[-1][0] > _EPS:
            selected.append((u, priority))
        elif priority < selected[-1][1]:
            selected[-1] = (u, priority)
    stations = tuple(u for u, _ in selected)
    anchors = [value for value, priority in selected if priority < 2] if coarsening is not None else []
    if refinement is not None:
        if coarsening is not None:
            indices = [bisect_left(stations, boundary - _EPS) for boundary in (lower, upper)]
            anchors.extend(stations[index] for index in indices)
        refined = [left + (right-left)*i/subdivisions for left, right in zip(stations, stations[1:])
                   if left >= lower - _EPS and right <= upper + _EPS for i in range(1, subdivisions)]
        stations = tuple(sorted((*stations, *refined)))
    if coarsening is not None:
        stations = _coarsen_profile(stations, anchors, coarsening)
    section = []
    for u in stations:
        j = min(bisect_right(s, u) - 1, len(s) - 2)
        t = (u - s[j]) / (s[j + 1] - s[j])
        a = _lerp(inside[j], inside[j + 1], t)
        b = _lerp(outside[j], outside[j + 1], t)
        section.append([_lerp(a, b, f) for f in fractions])
    return stations, section


def _section_metrics(section):
    """Exact HEX8 Jacobian on the reference cube [-1,1]^3.

    For a swept bilinear section (x,r), det J = sin(delta_theta) * r *
    det(d(x,r)/d(u,v)) / 8. The circumferential coordinate drops out.
    The 2D determinant is affine, so positive corners certify positivity
    throughout the cell. The 2x2 rule integrates r times this determinant.
    """
    minimum = math.inf
    moments = []
    slopes = []
    for j, (row, next_row) in enumerate(zip(section, section[1:])):
        for k in range(len(row) - 1):
            a, b = row[k], next_row[k]
            d, c = row[k + 1], next_row[k + 1]
            ab, dc = _difference(b, a), _difference(c, d)
            ad, bc = _difference(d, a), _difference(c, b)
            slopes.append(_lerp(ab, dc, 0.5))
            for samples in ((0, 1), _GAUSS):
                for u in samples:
                    for v in samples:
                        du, dv = _lerp(ab, dc, v), _lerp(ad, bc, u)
                        det = _cross(du, dv)
                        radius = _lerp(_lerp(a, b, u), _lerp(d, c, u), v)[1]
                        moment = radius * det
                        if (not math.isfinite(moment) or moment <= 0 or
                                det <= _EPS * math.hypot(*du) * math.hypot(*dv)):
                            raise ValueError(f"Invalid HEX8 Jacobian at profile {j}, thickness {k}")
                        minimum = min(minimum, moment)
                        if samples is _GAUSS:
                            moments.append(moment / 4)
    return minimum, math.fsum(moments), slopes


def _meridian(slope, circ, half_cos):
    # Centre tangent of the actual trilinear element, including chord shortening.
    dx, dr = slope
    tangent = (dx, dr * half_cos * circ[2], -dr * half_cos * circ[1])
    dot = sum(a * b for a, b in zip(tangent, circ))
    orthogonal = tuple(a - dot * b for a, b in zip(tangent, circ))
    length = math.hypot(*orthogonal)
    return tuple(x / length for x in orthogonal)


def build_mesh(config):
    """Build the whole ring. Input material definitions stay with the deck writer."""
    mesh = config.get("mesh")
    if not isinstance(mesh, dict):
        raise ValueError("mesh settings are required")
    angles = _angles(mesh)
    widths = [b - a for a, b in zip(angles, angles[1:] + (angles[0] + math.tau,))]
    if any(w <= _EPS or w >= math.pi - _EPS for w in widths):
        raise ValueError("Every angular interval must lie strictly between zero and pi")
    fractions, owners, ranges = _layer_grid(config.get("layers"))
    intervals = _count(mesh.get("profile_intervals"), "profile_intervals")
    stations, section = _section(config.get("profile"), intervals, ranges, fractions,
                                 mesh.get("profile_refinement"), mesh.get("profile_coarsening"))
    minimum, moment, slopes = _section_metrics(section)
    sine_widths = [math.sin(w) for w in widths]
    min_jacobian = minimum * min(sine_widths) / 8
    volume = moment * math.fsum(sine_widths)
    if not math.isfinite(volume) or min_jacobian <= 0:
        raise ValueError("Invalid HEX8 volume or Jacobian")

    nodes, elements, inside, exterior, bead_start, bead_end = [], [], [], [], [], []
    nz = len(fractions)
    stride = len(stations) * nz
    for i, angle in enumerate(angles):
        first = 1 + i * stride
        following = 1 + ((i + 1) % len(angles)) * stride
        bead_start.extend(range(first, first + nz))
        bead_end.extend(range(first + stride - nz, first + stride))
        sine, cosine = math.sin(angle), math.cos(angle)
        nodes.extend((x, r * sine, -r * cosine) for row in section for x, r in row)

        theta = angle + widths[i] / 2
        circ = (0.0, math.cos(theta), math.sin(theta))
        half_cos = math.cos(widths[i] / 2)
        for j, (left, right) in enumerate(zip(stations, stations[1:])):
            a, b = first + j * nz, following + j * nz
            inner = (a, b, b + nz, a + nz)
            inside.append(inner[::-1])
            for k, layer in enumerate(owners):
                outer = tuple(node + 1 for node in inner)
                start, end = ranges[layer]
                active = start <= (left + right) / 2 < end
                slope = slopes[j * len(owners) + k]
                elements.append(Hex(len(elements) + 1, inner + outer, layer, active, i, j, k,
                                    circ, _meridian(slope, circ, half_cos)))
                inner = outer
            exterior.append(inner)

    return Mesh(tuple(nodes), tuple(elements), tuple(inside), tuple(exterior),
                tuple(bead_start), tuple(bead_end), angles, stations, fractions,
                min_jacobian, volume)
