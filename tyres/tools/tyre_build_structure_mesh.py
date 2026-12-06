"""Ordered native mesh construction from a TGM's profile, dimensions and materials."""
from collections import OrderedDict
from copy import copy
import ctypes as ct
import hashlib
import math
from typing import NamedTuple

import numpy as np

from tyres.reconstruction.qsa_automated import prepare_structural_test
from tyres.reconstruction.qsa_bulk import TetraRecord
from tyres.reconstruction.qsa_force_assembly import PreparedBulkCell
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_preparation import (_material, bulk_pair, source_anchor_stiffness,
                                                source_link_transition, source_plane_coefficients)
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.qsa_source_state import PreparedSourceState
from tyres.reconstruction.qsa_step import GasSettings, StepState
from tyres.reconstruction.qsa_structural_preparation_cache import StructuralPreparationCache
from tyres.reconstruction.tgm_input import strict_numbers
from tyres.tools import tyre_build_native_sidecar
from tyres.tools.tyre_build_backend import bind_backend, sha


class Buffer(ct.Structure):
    _fields_ = [("data", ct.c_void_p), ("bytes", ct.c_size_t)]


class CellIndex(NamedTuple):
    nodes: tuple


class UnsupportedMeshMaterial(ValueError):
    """The original source constructor handles this material outside the fast domain."""


class MeshLibrary:
    def __init__(self, sidecar):
        self.identity = dict(binarySha256=sidecar.binary_sha256, manifestSha256=sidecar.manifest_sha256)
        self.dll = sidecar.dll
        self.construct = self.dll.rf2_qsa_structure_mesh_v1
        self.construct.argtypes = [ct.c_int, ct.c_int, ct.c_int, ct.POINTER(Buffer), ct.c_size_t]
        self.construct.restype = ct.c_int


def _triplets(values):
    return tuple(zip(values[::3], values[1::3], values[2::3]))


class PackedMesh:
    """Keep immutable native statics and the compatible source cell ordering."""
    def __init__(self, library, model, positions, *, temperature, sections, layers, materialize):
        model.require_valid()
        n = len(model.nodes)
        if (not math.isfinite(temperature) or n < 2 or layers < 2 or sections < 4 or
                sections % 2 or len(positions) != n*sections*layers or len(positions) > 0x7fffffff):
            raise ValueError("Invalid source mesh dimensions or temperature")
        coords = np.ascontiguousarray(positions, dtype=np.float64)
        if coords.shape != (len(positions), 3):
            raise ValueError("Expected three source coordinates per node")
        reference = [_material(node, "BulkMaterial", 298.15) for node in model.nodes]
        current = [_material(node, "BulkMaterial", temperature) for node in model.nodes]
        self.pairs = tuple(bulk_pair(reference[i], reference[i+1], current[i], current[i+1])
                           for i in range(n-1))
        if any(not (m.young_modulus > 0. and -1. < m.poisson_ratio < .5 and m.thermal_scale > 0.)
               for m in self.pairs):
            raise UnsupportedMeshMaterial("Source material outside native mesh constructor domain")
        materials = np.array([(m.young_modulus, m.poisson_ratio, m.thermal_scale) for m in self.pairs],
                             dtype=np.float64)
        cells = sections*(layers-1)*(n-1)
        arrays = []
        for field, elements, ctype in (("indices", 8*cells, ct.c_uint32), ("reference", 24*cells, ct.c_double),
                ("scales", cells, ct.c_double), ("maps", 120*cells, ct.c_double),
                ("records", 230*cells, ct.c_double), ("ends", 8, ct.c_uint32)):
            array = (ctype * elements)()
            setattr(self, field, array)
            arrays.append(Buffer(ct.addressof(array), ct.sizeof(array)))
        buffers = (Buffer * 8)(Buffer(coords.ctypes.data, coords.nbytes),
                               Buffer(materials.ctypes.data, materials.nbytes), *arrays)
        error = library.construct(n, layers, sections, buffers, len(buffers))
        if error:
            raise ValueError(f"Native source mesh construction failed, status {error}")
        self.count = len(positions)
        indices = np.ctypeslib.as_array(self.indices).reshape(-1, 8).tolist()
        if materialize:
            rows = np.ctypeslib.as_array(self.records).reshape(-1, 10, 23)
            maps = np.ctypeslib.as_array(self.maps).reshape(-1, 10, 12)
            prepared = []
            for i, ids in enumerate(indices):
                records = tuple(TetraRecord(tuple(r[:9]), _triplets(r[9:21]), r[21], r[22], _triplets(m))
                                for r, m in zip(rows[i].tolist(), maps[i].tolist()))
                prepared.append(PreparedBulkCell(tuple(ids), tuple(positions[j] for j in ids),
                                                 self.scales[i], records))
            self.cells = tuple(prepared)
        else:
            self.cells = tuple(CellIndex(tuple(ids)) for ids in indices)
        self.groups = tuple(self.cells[first:last] for first, last in zip((0, *self.ends), self.ends))

    def _pack(self, groups, count):
        if groups is not self.groups or count != self.count:
            raise ValueError("Native source mesh does not own this source state")

    def private_copy(self):
        local = copy(self)
        local.records = type(self.records).from_buffer_copy(self.records)
        return local


def supports_source(settings):
    return (settings["gas"]["fixed_pressure"] is True and settings["reference_geometry"] is False
            and settings["anchor_stiffness"] == "source_ring_and_rim" and settings["plane_stiffness"] == "source_tread"
            and settings["step_counter"] == 0xffffffff and settings["target_x"] == settings["target_z"] == 0.
            and tuple(settings["patch_force"]) == (0., 0.))


def supports_native_layout(model):
    """The shared full-force kernel requires an even ring for its eight colors."""
    qsa = {a.key: a.raw_value for section in model.sections if section.name == "QuasiStaticAnalysis"
           for a in section.assignments if a.key in ("NumLayers", "NumSections")}
    if set(qsa) != {"NumLayers", "NumSections"}:
        return False
    sizes = [strict_numbers(qsa[key]) for key in ("NumLayers", "NumSections")]
    if any(len(values) != 1 or not values[0].is_integer() for values in sizes):
        return False
    layers, sections = (int(values[0]) for values in sizes)
    return (len(model.nodes) >= 2 and layers >= 2 and sections >= 4 and sections % 2 == 0
            and len(model.nodes)*layers*sections <= 0x7fffffff//3)


def fixed_source_template(model, settings, *, axisymmetric, bulk):
    """Unobserved fixed-pressure structural start. All geometry and material
    inputs come from the same authoritative source constructors as the reference."""
    if not supports_source(settings):
        raise ValueError("Unsupported native structural source settings")
    temperature = settings["carcass_temperature_k"]
    source = initialize_source(model, temperature=temperature)
    positions, masses = source["positions"], source["masses"]
    layers, sections = source["layers"], source["sections"]
    if any(not math.isfinite(m) or m <= 0 for m in masses):
        raise ValueError("Positive finite source node masses required")
    geometry = geometry_from_tgm(model)
    transition = source_link_transition(model)
    compression, tension, blend = (settings[k] for k in ("compression_fraction", "tension_fraction", "transition_blend"))
    override = (compression, tension, blend) != (transition.compression_fraction, transition.tension_fraction,
                                                  transition.blend)
    groups, pairs = bulk(model, positions, temperature=temperature, sections=sections, layers=layers)
    plane = source_plane_coefficients(model, positions, temperature=temperature, sections=sections, layers=layers)
    links = []
    for profile in range(len(geometry)):
        row = []
        for direction in range(8 if axisymmetric else 4):
            link = source["links"].get((profile, direction))
            row.append(None if link is None else dict(rest_length=link.rest_length_a,
                tension_stiffness=link.tension_stiffness, compression_stiffness=link.compression_stiffness,
                damping=link.damping, bypass_transition=link.bypass_transition, tension_fraction=tension,
                compression_fraction=compression, blend=blend))
        links.append(tuple(row))
    inputs = dict(inner_geometry=tuple(g.inner for g in geometry), outer_geometry=tuple(g.outer for g in geometry),
        layers=layers, sections=sections, link_coefficients=links, anchor_stiffness=source_anchor_stiffness(model),
        plane_stiffness=tuple(p.stiffness for p in plane), plane_normal=tuple(settings["plane_normal"]),
        outer_pressure=settings["outer_pressure_pa"], target_x=settings["target_x"], target_z=settings["target_z"],
        angular_speed=settings["angular_speed_rad_s"], selected_force=tuple(settings["selected_force"]),
        selected_torque=tuple(settings["selected_torque"]), reference_geometry=False)
    if not axisymmetric:
        inputs["rotational_blend"] = settings["rotational_blend"]
    zeros = ((0., 0., 0.),)*len(positions)
    state = StepState(positions, zeros, zeros, masses, groups, settings["ramp"], settings["step_counter"],
                      settings["damping"], settings["plane_offset"], tuple(settings["patch_force"]), settings["width_parameter"])
    return PreparedSourceState(state, inputs, GasSettings(**settings["gas"]), model.sha256, False, pairs,
                               transition, override, (0.,)*len(positions))


class SourcePreparation:
    """Bound static mesh storage for one grid invocation and immutable source."""
    def __init__(self, library):
        from tyres.tools import tyre_build_structure_calibration
        self.library = library
        self.identity = {
            **library.identity, "meshAdapterSha256": sha(__file__),
            "calibrationAdapterSha256": sha(tyre_build_structure_calibration.__file__),
            "loaderSha256": sha(tyre_build_native_sidecar.__file__),
        }
        self.meshes = OrderedDict()
        self.capacity = 2

    def calibrate(self, model, base):
        from tyres.tools.tyre_build_structure_calibration import source_mesh_calibration
        return source_mesh_calibration(self.library, model, base)

    def cache(self, max_templates):
        self.capacity = max(1, (max_templates+1)//2)
        return StructuralPreparationCache(max_templates, prepare_template=self.prepare)

    def prepare(self, model, settings, *, axisymmetric):
        if not supports_native_layout(model) or not supports_source(settings):
            return prepare_structural_test(model, settings, axisymmetric=axisymmetric)
        def bulk(model, positions, *, temperature, sections, layers):
            coordinates = np.ascontiguousarray(positions, dtype=np.float64)
            key = (model.sha256, temperature, sections, layers, hashlib.sha256(coordinates).digest())
            mesh = self.meshes.get(key)
            if mesh is None:
                mesh = PackedMesh(self.library, model, positions, temperature=temperature,
                                  sections=sections, layers=layers, materialize=True)
                self.meshes[key] = mesh
                if len(self.meshes) > self.capacity:
                    self.meshes.popitem(last=False)
            self.meshes.move_to_end(key)
            return mesh.groups, mesh.pairs

        # StructuralPreparationCache admits only the fresh zero-force source
        # controls for which prepare_structural_test discards the first getter.
        try:
            return fixed_source_template(model, settings, axisymmetric=axisymmetric, bulk=bulk)
        except UnsupportedMeshMaterial:
            return prepare_structural_test(model, settings, axisymmetric=axisymmetric)

    def bind(self, pipeline, fallback_bulk):
        groups = pipeline.state.bulk_groups
        for mesh in self.meshes.values():
            if groups is mesh.groups:
                return bind_backend(pipeline, mesh.private_copy())
        # Includes restart with refreshed tetrahedra and all unsupported settings.
        return bind_backend(pipeline, fallback_bulk)


def load_source_preparation(core):
    """Load independently verified geometry preparation for the ordinary native solver."""
    sidecar = tyre_build_native_sidecar.load_sidecar(core, "rf2_qsa_structure_mesh",
        ("rf2_qsa_structure_mesh.c", "rf2_bulk_batch.c", "rf2_bulk.c"))
    return None if sidecar is None else SourcePreparation(MeshLibrary(sidecar))
