"""Compare the native source mesh byte-for-byte to the ordered QSA source constructor for a TGM."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_preparation import source_bulk_groups
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.tyre_build_backend import NATIVE
from tyres.tools.tyre_build_native_sidecar import load_sidecar
from tyres.tools.tyre_build_structure_mesh import Buffer, MeshLibrary, PackedMesh, supports_native_layout


def verify(tgm, core, temperature=None):
    model = load_tgm(tgm).require_valid()
    if not supports_native_layout(model):
        raise ValueError("This layout is outside the native full-force kernel's domain")
    if temperature is None:
        temperature = model.axes["CarcassTemperature"][0]
    sidecar = load_sidecar(core, "rf2_qsa_structure_mesh", ("rf2_qsa_structure_mesh.c", "rf2_bulk_batch.c", "rf2_bulk.c"))
    if sidecar is None:
        raise ValueError("Build the structural source mesh sidecar beside the selected native core")
    library = MeshLibrary(sidecar)
    src = initialize_source(model, temperature=temperature)
    opts = dict(temperature=temperature, layers=src["layers"], sections=src["sections"])
    positions = src["positions"]
    native = PackedMesh(library, model, positions, **opts, materialize=False)
    groups, pairs = source_bulk_groups(model, positions, **opts)
    oracle = NativeBulkBatch(NATIVE / "rf2_bulk_batch.dll")
    oracle._pack(groups, len(positions))
    if native.pairs != pairs:
        raise AssertionError("Profile material interpolation differs")
    hashes = {}
    for field in ("indices", "reference", "scales", "maps", "records", "ends"):
        expected, actual = bytes(getattr(oracle, field)), bytes(getattr(native, field))
        if actual != expected:
            raise AssertionError(f"Native source mesh differs in {field}")
        hashes[field] = hashlib.sha256(actual).hexdigest()

    # Each solve may mutate all its rotations without modifying the source.
    private = native.private_copy()
    private.records[0] += 1.
    if private.records[0] == native.records[0] or private.maps is not native.maps:
        raise AssertionError("Dynamic buffer isolation or static mesh sharing failed")

    # Construct valid capacities for the smallest admitted full mesh. An aliased
    # or undersized buffer must be rejected before the singular zero inputs.
    allocations = [(ct.c_double * 48)(), (ct.c_double * 3)(), (ct.c_uint32 * 32)(),
                   (ct.c_double * 96)(), (ct.c_double * 4)(), (ct.c_double * 480)(),
                   (ct.c_double * 920)(), (ct.c_uint32 * 8)()]
    allocations[1][:] = (1.e6, .3, 1.)
    descriptors = (Buffer * 8)(*(Buffer(ct.addressof(array), ct.sizeof(array)) for array in allocations))
    def status(expected):
        result = library.construct(2, 2, 4, descriptors, 8)
        if result != expected:
            raise AssertionError(f"Expected ABI status {expected}, received {result}")
    status(-3)
    descriptors[6].bytes -= 8
    status(-1)
    descriptors[6].bytes += 8
    descriptors[3].data = descriptors[6].data
    status(-1)
    descriptors[3].data = ct.addressof(allocations[3])
    allocations[0][0] = float("nan")
    status(-2)
    return dict(sourceSha256=model.sha256, temperatureK=temperature, profileNodes=len(model.nodes),
                sections=src["sections"], layers=src["layers"], cells=len(native.cells),
                packedSha256=hashes, matchesReference=True, privateRotations=True, abiGuards=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tgm", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--temperature", type=float)
    args = parser.parse_args()
    print(json.dumps(verify(args.tgm, args.native, args.temperature), indent=2))
