"""Resume source-only Patch tests from an admitted finite structural grid."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, fields, replace
from functools import partial
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_calculated_output import CalculatedTgmEncoder, Completed
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_multipoint import (
    AXES, PLANE_NORMAL, CompletedPatchCase, MultipointQsaGrid, point_from_completed_tests,
)
from tyres.reconstruction.qsa_native_crt_atan import load_patch_atan_table
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed
from tyres.reconstruction.qsa_patch_case_producer import SolvedPatchTest
from tyres.reconstruction.qsa_patch_resident import MAX_FULL_STEPS, PatchWorkspaceLibrary
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_warm_start_v1 import PatchPositionCache, positions_sha256, select_patch_start_positions
from tyres.tools import tyre_build_grid, tyre_build_timeline as trace
from tyres.tools.patch_contact_checkpoint_v6 import TANGENTIAL_STEP_LIMIT, load, save
from tyres.tools.tyre_build_backend import NATIVE, sha, source_controls, vectors_sha
from tyres.tools.tyre_build_checkpoint import settings_digest
from tyres.tools.tyre_build_cli import write_report
from tyres.tools.tyre_build_patch_observation import PATCH_CASES, PE, PE_SHA, TESTS_PER_CASE, observe
from tyres.tools.tyre_build_patch_terminal import ConfirmedState, FastPatchIO


sha = trace.traced("files.hash")(sha)
TOTAL = PATCH_CASES * TESTS_PER_CASE
STEPS_PER_TEST = 60000
FIRST_TANGENTIAL_CASE = 7
KIND = "qsa_grid_patch"
PATCH_START_POLICIES = ("reference", "equilibrium", "continuation")
PACKING_SOURCE = "tyres/tools/tyre_build_grid_patch_packing.py"
REPORT_SOURCE = "tyres/tools/tyre_build_cli.py"
_INVENTORY_SOURCE = "tyres/reconstruction/qsa_native_inventory.py"
_PRE_FORCE_SECTOR_INVENTORY = {
    "85ed8d673f7e2c11a718ac60a6e501c5bf2d5080fad684a5ab069c2b85ba07dd",
    "e060431ecc5dbe0126ab0c18cc32f617c07e6aa62112dffe8e088dec26d37038",
}
_IO_MODULES = ("tyres/tools/tyre_build_native_sidecar.py", "tyres/tools/tyre_build_patch_terminal.py",
               _INVENTORY_SOURCE)
_FAST_MODULES = (*_IO_MODULES, "tyres/tools/tyre_build_patch_static.py", "tyres/tools/tyre_build_patch_reuse.py")
_CONTINUATION_SOURCE = "tyres/tools/tyre_build_patch_continuation.py"
_TANGENT_SOURCE = "tyres/tools/tyre_build_patch_tangent.py"
_EQUILIBRIUM_SOURCE = "tyres/tools/tyre_build_patch_equilibrium.py"
_STATIC_PREFETCH_SOURCE = "tyres/tools/tyre_build_ultra_prefetch.py"
_ULTRA_V6_SOURCE = "tyres/tools/tyre_build_patch_ultra_v6.py"
_RESIDENT_SOURCE = "tyres/tools/tyre_build_grid_patch_resident.py"
_FAST_BINDING_SOURCE = "tyres/tools/tyre_build_patch_fast_binding.py"
_CANDIDATE_HANDOFF_SOURCE = "tyres/reconstruction/qsa_patch_resident.py"
_STATIC_POOL_SOURCE = "tyres/tools/tyre_build_patch_static_pool.py"
_PREPARATION_SOURCE = "tyres/reconstruction/qsa_patch_preparation_cache.py"
_NORMAL_PARALLEL_SOURCES = (
    "tyres/tools/tyre_build_patch_normal_parallel.py",
    "tyres/tools/tyre_build_patch_normal_runtime.py",
    "tyres/tools/tyre_build_ultra_cli.py",
)
_NORMAL_PARALLEL_RUNTIME = "normalParallelRuntimeSha256"
_BINARY_CHECKPOINT_SOURCE = "tyres/tools/tyre_build_patch_binary_state.py"
_BINARY_CHECKPOINT_MAX_BYTES = 30_000_000
_BINARY_CHECKPOINT_RESIDENTS = {
    "e8bd29cef209a4a22eb58948c59e9c69600ade92daeb89d76a1b077be9e61191",
    "46d57b4814fe716ad389572538568eac0dad96026f2d0288014eb301b8c87349",
}
_BEFORE_BINARY_CHECKPOINT = (
    ("487be7dbbaea407f2997dacd2c86d8b34e003c522cf2d36091a34344aa48d2d4",
     "3a2bb8abb5c04069ea5977a36e9410c62471426e7979fd24060d78c5ae57f630"),
    ("487be7dbbaea407f2997dacd2c86d8b34e003c522cf2d36091a34344aa48d2d4",
     "b32f103fc474125c3d13e879c9ba48277fce98ed1e00e529432a4b9c91943e66"),
    ("a4aaf2d8fef220b88b6b5c263e2ac2c96ef6047a8cad1e000fbd5a3fd78721c5",
     "3a2bb8abb5c04069ea5977a36e9410c62471426e7979fd24060d78c5ae57f630"),
)
_TEMPERATURE_CACHE_RESIDENTS = {
    "b32f103fc474125c3d13e879c9ba48277fce98ed1e00e529432a4b9c91943e66",
    "3a2bb8abb5c04069ea5977a36e9410c62471426e7979fd24060d78c5ae57f630",
}
_BEFORE_TEMPERATURE_CACHE = (
    ("5ff70c6e4d89349a52969b3f6edaa9c8083517fc94a54003ef3ce8963a6664b2",
     "4f0226b247dd17240300ad51d6368ce7e8f0f009e51f4cfa8e55bd06ae46b78d"),
    ("5ff70c6e4d89349a52969b3f6edaa9c8083517fc94a54003ef3ce8963a6664b2",
     "6788a769d83b3620f21c0cfa1687b6379044b0a5d3cf15877328bf7bc9736dcb"),
    ("6c4fad9905a50564b6126983e292bf587fa3b15caed5bbd8c35ca4521e9caa28",
     "4f0226b247dd17240300ad51d6368ce7e8f0f009e51f4cfa8e55bd06ae46b78d"),
)
_BEFORE_OBSERVATION_WRITER = {
    "b0489c2c4b35b1a3f4ce204cd38e0b5b7f0b2b447357f9e5158cfc9eb2dc29ee",
    "2050637abf40877a250159edb3dd4112955aac1ee8f142df1d5ffb549f8a48f9",
}
_BEFORE_NORMAL_PARALLEL = {
    "db1fe9dd5c53067fbab430e8f8f403556917408f5e9b0b53df09cc7ad9140b0f",
    "497b81d7f333a3e968473adbe97e3be344e284b01ce51d3b6e3c93cd686e8478",
}
_BEFORE_NORMAL_PARALLEL_SOURCES = {
    _EQUILIBRIUM_SOURCE: {
        "83aebad1184c4b435d84f74d740a65774584fef9e8a41c4c690d646d8dabc041",
        "a03ebbbe8e9e8cd35c20a208d6a67920c022a909b168cd09ede28c867ff7e7e6",
    },
    _STATIC_POOL_SOURCE: {
        "8bf74d249053bd4bf13b351d58c0b6f6c9cf12feabd983ce2e29788b7a9e1af0",
        "bc69567004f7af4a98d319f626619ae510ee822c4d1b9de243e32ead196c647b",
    },
}
_BEFORE_STATIC_POOL = {
    "03e9657824167ebf6c6a55e6c1665e5672958e96717e5afc772bd1590ab9900f",
    "75fda5ea1d6ba834a14363ff2b43fba447963f817fce9a71339093a33db541b0",
}
_BEFORE_STATIC_POOL_SOURCES = {
    _RESIDENT_SOURCE: {
        "f1345fd53625c1a3aa57353375429772374ddd93e26d39d46f0778e1f086cb6e",
        "cd9cd1656a7db3dedb5b238692991487acf9260f6ec2dc6a09894b23cc8b227c",
    },
    _EQUILIBRIUM_SOURCE: {
        "0e2a7ada6f255508d324804e8ebd4749d0d48d6e0c5edfdb0db6d012f75db16e",
        "c6d288433b456fb0d681db6f14214e2b1ab8311dc797f6d7e379dcc99b6b4d4f",
    },
}
_BEFORE_CANDIDATE_HANDOFF = {
    "7edeaf9e98f6c8abbc5badf6fb2644c414202741ba88632c39145ace7d280a3d",
    "cb1beb5b5804e86b69f9662f06b4c0bcfbe5d4337983ca6757d85a95a2aae05d",
}
_BEFORE_CANDIDATE_HANDOFF_EQUILIBRIUM = {
    "17dd0b7cacec7114bda2d357a359d04c5184ccbd9dc3996e8284596335d3882c",
    "fa6b44138ab6110f9f979a49278f237354eb92e8068dc835e2c0fb25416c1fde",
}
_BEFORE_FAST_BINDING = {
    "9e73c3452a268420606b32d0415255caa738abd66a81c83df0d132b2e2904b2b",
    "cc33525d19204b9d4e7107e9c51a71dfa865a9ee1376101ffb6ba4abe25b4c2e",
}
_BEFORE_FAST_BINDING_RESIDENT = {
    "24caab0d7bc43b8e0c29c990795b193522869fc6e3e782ce840918d5f636f6c6",
    "de2d743e57d990eebeb0df86bd562581e5f610b146533e00b8cc45caeb3b8a70",
}
_BEFORE_ULTRA_V6 = {
    "6971af9c4f1c1a47e9348cbf3a233567066edb448c8de220edcc91a56eb138e6",
    "fb1881d690eac5a0069d85a77c2b78bb6a2ed161ef79a205989d488995a82ea9",
}
_BEFORE_STATIC_PREFETCH = {
    "71c4839f814c5ff7881f9c8b0429a083cd12b1663b10df8bd425aa09b4464d88",
    "425e9b13a9eac617fd9f689c17780e802635a9961d9023823d599dd84990a1d1",
}
_BEFORE_ANALYTICAL_TANGENT = {
    "22a1091f3b82c2dc28fa75fba3eb071f83fbac3c7e9a82baebe1addd0aa0fdd5",
    "98a34c9cf2acc20be77941fce2170e7de248a19543426e83aa20f803fd2cdd84",
}
_BEFORE_ANALYTICAL_EQUILIBRIUM = {
    "86da01aea462b6e1f9e2f2ee5d0073508e5651c69cbeb5b28ff7f05ee25b3ae8",
    "32e88ca8b09e62b9df8d4670e94c1744116d3b14b2b8d57700e1dca7e81ec58d",
}
_BEFORE_EQUILIBRIUM_PATCH_PREPARATION = {
    "cdd3a9c791ddad08f6b36f189a99dedbaedfff2b5a5ea84bd3d014e233de0d44",
    "c4a2e58bc7713886f22098c14883a85b56dcf99d2d680e1b4a138b5539bd002f",
}
_TANGENTIAL_EQUILIBRIUM_SOLVER = "01f2c5b1e21ae65c4081f30e8bdbcf3a382850b35177015ddcd2cf68240b1310"
_BEFORE_PARALLEL_CASES = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "9d4b91f36a57d27ec32e2a086523728c747b50fcaa75939fcaf6a9d1bfa6b16c",
        "05b2be1995d38f7643ffabed15f75e9955c55449ad2a18e9f2d4794c3361f20e",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "12db0f7aef0c5dda79c437e8167c87f65f7bd86fb21f48d544236dd3c0e82fdd",
        "7f72e3763431ed93a295b6e1ebd5413b4a29a92d7d487799508d57ae05035eaf",
    },
}
_BEFORE_WARM_CACHE = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "862a86a8e70b4320d659c6e8dae2d9a5b7e43b8db2382ec9175e280deadc6b26",
        "33eb62a0686fc20a12769651147df927a2b2a50930f36fcff89b31e7a6bbe45d",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "f0152b8a24d306c281287b52dc89dba05cf08d9b0bbc1aeffdbcd5528461238f",
        "a10a525e425123cc9135be80d40a0680f5c8550dac413fd1a986dd5a7dfd1c35",
    },
}
_PRE_NATIVE_PATCH_MESH = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "de5b0cefa2efaf31aac12900deaabd890bfc5c14cf400a357dbf5589c607bdd7",
        "b5864999e29e40a7511d28c31fd0c0c8f6afbecd575851cea989cbc02f6acfa2",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "77309f26c3f231e448893e1d4999263a0b22297f12b392cae6aee228e716e91e",
        "7a1d5d40b31deca33849118859a5186894224b293f33e5afa732aaf685795004",
    },
    _PREPARATION_SOURCE: {
        "754e0a3dc7867e6cd83dd272b3561d527b603480d26ad01938954402867bd3eb",
        "b5e1781eccf6033a5c016eb318cf2c7f5ab505aa97a279ddbe4fb743673bf073",
    },
}

# The former adapters only differ in policy dispatch and reporting. Keep
# their native, V6 and source identities bound when reading previous jobs.
_PRE_CONTINUATION_ADAPTERS = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "f303bc5d4c8458341c6ea257d7524662654acafce628ab375626c96e37613ff2",
        "866f6f7226e0fca611928189f4a83d6c86fde62207cec6728b28318582429dab",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "802a5b8952614a95a21bd49f137eab918eec3e552d6a5c9a5168a06f49ed63a6",
        "8838db2e0fbc514b371d565893b1c5c7622978010a564a0269eb7837fec8b0e0",
    },
}

# Native terminal output at 3e2bc9e used the same V6 schema and physical
# state. Accept those Python revisions only with all other identity fields
# unchanged, including the original sidecar's binary and manifest digests.
_PRE_OUTPUT_REDUCTIONS = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "54423b5f63532fc5a2439ab654180a1cd6c84f80c3ca050f0fcb501752b3e3f7",
        "c340cbc9c0886cc7171fe815a34ceeb77e8c6b5acb8c00a19e6b72254ec62d4f",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "e327b25c9b407e29178fd303eefc3db56deb986f5b812bfcf91e9d9046e1559c",
        "6de47e681d84111e5b53cc3b652dc0b914265c9dd842bb1d01b78f4172c5eee0",
    },
    "tyres/tools/tyre_build_patch_terminal.py": {
        "31e8e16f1c75ef8cd196ec6a42e3928ebaa43a5c2e39d06a528b0508db22603a",
        "8873e3f3145950487866279694bfec0bddf60f7daf132af5c542e06a283e5e7b",
    },
    "tyres/tools/tyre_build_native_sidecar.py": {
        "467384810accaab1a6190a7c6f5238a6c2437d96da155701c8df46ad0f583f26",
        "b4d6b0ea727662566bfe59888dee61c1f02bbefafed67568510695508d7717cb",
    },
}

# The 6bfd944 adapters construct the same model from newly packed arrays.
# Accept their LF and CRLF source hashes while binding all other provenance.
_PRE_PACKING_ADAPTERS = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "b955f2b5da58dd5ea74b6f8e17f829e92dda7effb12b28fc8cf48e40dbe7daa1",
        "d00b05059a2f55eb59b29ce2f28184c1a129e797cfa664788473806130762d48",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "f90d7b660c78f752b3cca17ad6486b416bc3aa48796c29fac38b0ef8c173d967",
        "0cceb820da82fe028625e0eda6d9efae269f5f3dbddaa4efdb7d85abacefe294",
    },
}
_PRE_HANDOFF_ADAPTERS = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "d4ded240cb700a4be2a907e5652ea5f5dff064e6b90d80e1d0561cf3cc34fd9a",
        "a4556218c819e50c6d5fd44756d82d9563fe6160d7c703bb0272de6297216399",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "72272a08c87294b6d6c9cfbf824ef7182ff021bad13b0b09a7521345b16bb055",
        "2ea182cee072ca60c7263cf463bb7e3e7243abf70854360f3225f49eea615d8b",
    },
}
_PRE_SOLVE_MODE_ADAPTERS = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "98d84a5c2376a013e466b0e5ed46584e8d7959c99fed1a5528bf9a05118b491e",
        "ddb53a164ca8ce39b76218100e5e20b73a6762d60bce653309f9d66bb801b436",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "3fc226f20934ea2ffe08e31427ccb79473d7556a40df8af5f82d14f44762efd0",
        "82db7d2ca846487e0b4517b613d184a453a08c0c8a8e0e4edc06cec835fac017",
    },
    REPORT_SOURCE: {
        "7bdc33fd484316687f522af014cbdf0467e0bd4eaee87b84bc3013ca6fcba73f",
        "697f289ee306d8a0d99166a0a35928acd0411c82063f932f11cb454fc8d2e95b",
    },
}
_RELEASE_ADAPTERS = {
    "tyres/tools/tyre_build_grid_patch.py": {
        "7bf1d838ab9d485bb6e61af1105bd1bee5a09859b45bf40dcd4c2e5d780814b9",
        "accefc4bb9e4ec748d7da5137e83656056376db47b6651d5dff156c7c9ec2344",
    },
    "tyres/tools/tyre_build_grid_patch_resident.py": {
        "7c6c42996c17f95644ab8d2da0649e413d1c7d62bbbc360959744e506395a62c",
        "c289df598fea3154cc38297ffe6bf9b2f0c8832239682e995face95ddd51ee3c",
    },
    REPORT_SOURCE: {
        "5268d06bb2bbb362e40f3c19a48d155813b7fc3211614883a4be8ee99b8924d9",
        "8079e10e922ffd90afc58a95fb7e305f575a29606584091b8f9a6695aed98abe",
    },
}
_ARCHIVED_OBSERVERS = {
    "tyres/tools/tyre_build_patch_observation.py": {
        "7676a3b93caf282d0d8c9b71b95c02950b907f04f8b3484c68dfae9b51aeabec",
        "d8b8ced955ee087f2ff1a6049928658761b98b7a630a0d92a266c5d7e02b1f40",
    },
    # This version admitted exactly two layers. Its native observation and
    # reduction contracts are preserved for every originally admitted mesh.
    "tyres/reconstruction/qsa_multipoint.py": {
        "9576ce7c673c0c31c016ffda55a32dd53208161678feb652f7454e55decf1724",
        "c9f5be5f575ddb7c95710ab0aa01385b1183ce9bd76c0eee3bc1a4dbae6d0a0f",
    },
}
_RELEASE_PACKING_HASHES = {
    "9598ae1dc7e374a5c2a87fd2158222a60c71452f13b13b8639ea20eef0768b4d",
    "5efeef6861d9d1e5a2925a450045579ef820b618844abda284a3e2100b227c67",
}
_RELEASE_EQUILIBRIUM = {
    "tyres/tools/tyre_build_patch_equilibrium.py": {
        "26933169dbe17cea82528b9af6a4a8f93fa6048c2b0f8d5c2701c81c2b4a6602",
        "2086e54c59353c2afed19efe3736a22165be0c934dbcc342df50320c3eeabbe5",
        # The measured release preceded source formatting; its AST is identical.
        "9d175f4a1882d94d606714eb99884a349c92d420a6cc68650abc096bf969bb3f",
        "3401a862f252eb4f5f0b621f108d69e178eb051ba100d4ab57e17de9e8de18a2",
    },
}


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _dynamic(path):
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return json.load(file)


def structural_recovery(*records):
    """Require the same recovery policy in all authenticated artifacts."""
    enabled = tyre_build_grid.structural_recovery(records[0])
    if any(tyre_build_grid.structural_recovery(record) != enabled for record in records[1:]):
        raise ValueError("Structural recovery policy differs across the bound artifacts")
    return enabled


def structural_patch_time_scale(entries):
    """Carry the smallest accepted full-mesh step into contact integration."""
    return min((entry.get("structuralTimeScaleFactor", 1.) for entry in entries), default=1.)


def validate_patch_time_scale(value):
    if type(value) not in (int, float) or not 0. < value <= 1.:
        raise ValueError("patchTimeScaleFactor must be in (0, 1]")
    return float(value)


def patch_time_scale_override(identity):
    if "patchTimeScaleOverride" not in identity:
        return None
    if identity["patchTimeScaleOverride"] is not True:
        raise ValueError("Invalid explicit Patch time scale policy")
    return validate_patch_time_scale(identity.get("patchTimeScaleFactor"))


def patch_step_limit(identity, ordinal):
    if not structural_recovery(identity):
        return STEPS_PER_TEST
    if ordinal // TESTS_PER_CASE >= FIRST_TANGENTIAL_CASE:
        return TANGENTIAL_STEP_LIMIT
    return MAX_FULL_STEPS


@dataclass(frozen=True)
class GridSource:
    grid: MultipointQsaGrid
    workspace: PatchWorkspaceLibrary
    base: dict
    history: AdaptiveHistory
    identity: dict
    angles: object = None
    preparation: object = None


@trace.traced("source.admission", process_cpu=True)
def admit_structure(structural_result, library, *, start_policy="reference", short_patch_confirmation=False,
                    use_structural_time_scale=False, time_scale_override=None):
    if type(short_patch_confirmation) is not bool or (short_patch_confirmation and start_policy != "equilibrium"):
        raise ValueError("Short Patch confirmation requires the Ultra-Fast equilibrium policy")
    if start_policy not in PATCH_START_POLICIES:
        raise ValueError(f"Unknown Patch start policy: {start_policy}")
    result_path = Path(structural_result).resolve(strict=True)
    report = _read(result_path)
    if (report.get("kind") != "qsa_grid_structure" or report.get("status") != "grid_structure_complete"
            or report.get("nativeSolvedInputUsed") is not False):
        raise ValueError("A completed source-only structural grid is required before Patch")
    workspace = PatchWorkspaceLibrary(library)
    model, conditions = tyre_build_grid.source_grid(report["sourceTgm"])
    provenance = report["provenance"]
    recovery = structural_recovery(report, provenance)
    if recovery and ("structuralEquilibrium" in provenance or start_policy != "reference"):
        raise ValueError("Structural recovery requires the regular structural and Patch solvers")
    if use_structural_time_scale is None:
        use_structural_time_scale = recovery
    if (use_structural_time_scale or time_scale_override is not None) and not recovery:
        raise ValueError("A structural Patch time scale requires the regular Fast recovery policy")
    preparation = None
    if "structuralEquilibrium" in provenance:
        if start_policy == "reference":
            raise ValueError("An equilibrium structure requires an explicit candidate Patch policy")
        from tyres.tools.tyre_build_structure_equilibrium import StructureEquilibrium
        accelerator = StructureEquilibrium()
        expected = tyre_build_grid.grid_solver_identity(model, workspace, accelerator)
        if (report.get("engine") != "native_verified_equilibrium_structure" or
                report.get("structuralEquilibrium", {}).get("identity") != provenance["structuralEquilibrium"]):
            raise ValueError("Accelerated structure report or computed identity differs")
        if (start_policy == "equilibrium" and accelerator.source is not None
                and provenance["structuralEquilibrium"].get("sourcePreparation") == accelerator.source.identity):
            preparation = accelerator.source
    elif "structuralSourcePreparation" in provenance:
        from tyres.tools.tyre_build_structure_mesh import load_source_preparation
        preparation = load_source_preparation(library)
        if preparation is None:
            raise ValueError("The native structural source preparation library is required for verification")
        expected = tyre_build_grid.grid_solver_identity(model, workspace, source_preparation=preparation)
    else:
        expected = tyre_build_grid.grid_solver_identity(model, workspace)
    count = 5 * len(conditions)
    limit = tyre_build_grid.axis_limit(report)
    if limit != tyre_build_grid.CASE_LIMIT:
        expected["axisymmetricStepLimit"] = limit
    if recovery:
        expected["structuralRecovery"] = True
    if tyre_build_grid.structural_time_scale_overrides(provenance):
        expected["structuralTimeScaleOverrides"] = provenance["structuralTimeScaleOverrides"]
    if (not tyre_build_grid.matches_solver_identity(provenance, expected) or report["sourceSha256"] != model.sha256
            or report["pointCount"] != len(conditions) or report["currentTestIndex"] != count
            or report["conditions"] != list(conditions)
            or report["gridAxes"] != {axis: list(model.axes[axis]) for axis in AXES}):
        raise ValueError("Structural grid result, axes or solver identity differ")
    folder = Path(report["checkpointDirectory"]).resolve(strict=True)
    base, mass = source_controls(model)
    controls, manifest_sha = tyre_build_grid._read_resume(folder, identity=provenance, base=base, total_cases=count)
    structural_recovery(report, controls)
    entries = controls["gridTests"]
    if (controls["initialized"] or len(entries) != count or report["completedTests"] != entries
            or report["calibration"] != controls["calibration"] or report["structuralSteps"] != controls["structuralSteps"]
            or report["currentTestSteps"] != controls["currentTestSteps"]
            or report["displayCounter"] != controls["displayCounter"]):
        raise ValueError("Structural report and terminal grid checkpoint differ")
    final = _dynamic(folder / "state.json.gz")
    if (final.get("schema_version") != 1 or final.get("kind") != "dynamic_qsa_checkpoint"
            or final.get("observation_mode") != "tyre_build_fresh_structure"
            or final.get("source_sha256") != model.sha256 or final.get("settings_sha256") != controls["settingsSha256"]
            or final.get("iteration") != controls["structuralSteps"]
            or any(not math.isfinite(final[key]) or not 0. <= final[key] <= 1. for key in ("ramp", "damping"))):
        raise ValueError("Invalid terminal structural-grid checkpoint state")
    digest = dict(**{key: vectors_sha(final[key]) for key in ("positions", "velocities", "forces")},
                  ramp=final["ramp"], damping=final["damping"], adaptiveHistory=controls["adaptiveHistory"])
    if report["stateDigest"] != digest:
        raise ValueError("Structural state digest differs from its report")
    metric = completion_metric(final["forces"], total_mass=mass, full_state_count=len(final["positions"]))
    if not metric.complete or report["latestCompletion"] != asdict(metric):
        raise ValueError("Structural terminal state does not reproduce the converged final metric")
    points = []
    for i, condition in enumerate(conditions):
        rows = entries[5 * i:5 * i + 5]
        points.append(point_from_completed_tests(
            tuple(condition[key] for key in tyre_build_grid.CONDITION_KEYS),
            rows, tuple(row["steps"] for row in rows)))
    grid = MultipointQsaGrid(model, points)
    angles = load_patch_atan_table(PE)
    if angles.pe_sha256 != PE_SHA:
        raise ValueError("The verified atan table executable is required for Patch observations")
    files = ("tyres/tools/tyre_build_grid_patch.py", _RESIDENT_SOURCE,
             PACKING_SOURCE, REPORT_SOURCE,
             "tyres/tools/tyre_build_patch_observation.py",
             "tyres/tools/patch_contact_checkpoint_v6.py", "tyres/reconstruction/qsa_multipoint.py",
             "tyres/reconstruction/qsa_patch_warm_start_v1.py", "tyres/reconstruction/qsa_patch_test_record.py",
             "tyres/reconstruction/qsa_patch_preparation_cache.py",
             "tyres/reconstruction/qsa_patch_source_setup.py", "tyres/reconstruction/qsa_patch_source_setup_v2.py",
             "tyres/reconstruction/qsa_patch_force_defaults_v2.py")
    identity = dict(schema=1, tgm_sha256=model.sha256, structuralResultSha256=sha(result_path),
        structuralManifestSha256=manifest_sha, nativeLibrarySha256=workspace.binary_sha256,
        nativeManifestSha256=workspace.manifest_sha256, crtSha256=PE_SHA, structuralTests=count,
        sources={path: sha(ROOT / path) for path in files})
    if recovery:
        identity["structuralRecovery"] = True
    if time_scale_override is not None:
        time_scale_factor = validate_patch_time_scale(time_scale_override)
        identity["patchTimeScaleOverride"] = True
    else:
        time_scale_factor = structural_patch_time_scale(entries) if use_structural_time_scale else 1.
    if time_scale_factor < 1. or time_scale_override is not None:
        identity["patchTimeScaleFactor"] = time_scale_factor
    if preparation is not None:
        identity["patchSourcePreparation"] = dict(preparation.identity)
        if "structuralEquilibrium" in provenance:
            identity["patchSourcePreparationOrigin"] = "structuralEquilibrium"
    workspace.fast_io = FastPatchIO.open(library, angles)
    if workspace.fast_io is not None:
        identity["fastPatchIo"] = workspace.fast_io.identity
        identity["sources"].update({path: sha(ROOT / path) for path in _IO_MODULES})
    if start_policy != "reference":
        from tyres.tools.tyre_build_patch_equilibrium import library_versions
        identity["patchStartPolicy"] = start_policy
        identity["patchSolverLibraries"] = library_versions(
            workspace=workspace, enable_analytical=start_policy == "equilibrium")
        identity["sources"].update({path: sha(ROOT / path) for path in (_EQUILIBRIUM_SOURCE, *_FAST_MODULES)})
        if "tangentLibrarySha256" in identity["patchSolverLibraries"]:
            identity["sources"][_TANGENT_SOURCE] = sha(ROOT / _TANGENT_SOURCE)
        if start_policy == "equilibrium":
            from tyres.tools.tyre_build_patch_normal_runtime import package_fingerprint
            from tyres.tools.tyre_build_patch_static_pool import pool_library

            identity["sources"][_BINARY_CHECKPOINT_SOURCE] = sha(ROOT / _BINARY_CHECKPOINT_SOURCE)
            identity["sources"][_STATIC_PREFETCH_SOURCE] = sha(ROOT / _STATIC_PREFETCH_SOURCE)
            identity["sources"][_CANDIDATE_HANDOFF_SOURCE] = sha(ROOT / _CANDIDATE_HANDOFF_SOURCE)
            pool = pool_library(workspace)
            if pool is not None:
                identity["patchSolverLibraries"].update(staticPoolLibrarySha256=pool.binary_sha256,
                                                        staticPoolManifestSha256=pool.manifest_sha256)
                identity["sources"][_STATIC_POOL_SOURCE] = sha(ROOT / _STATIC_POOL_SOURCE)
                fingerprint = package_fingerprint()
                if fingerprint is not None:
                    identity["patchSolverLibraries"][_NORMAL_PARALLEL_RUNTIME] = fingerprint
                    identity["sources"].update({path: sha(ROOT / path) for path in _NORMAL_PARALLEL_SOURCES})
            if preparation is not None:
                identity["sources"][_FAST_BINDING_SOURCE] = sha(ROOT / _FAST_BINDING_SOURCE)
            if short_patch_confirmation and workspace.fast_io is not None and workspace.fast_io.has_reductions:
                from tyres.tools.tyre_build_short_confirmation import SOURCE, encoder_identity, load_encoder
                sidecar = load_encoder(library)
                if sidecar is not None:
                    workspace.short_encoder = sidecar
                    identity["shortPatchConfirmation"] = encoder_identity(sidecar)
                    identity["sources"][SOURCE] = sha(ROOT / SOURCE)
            if workspace.fast_io is not None:
                identity["sources"][_ULTRA_V6_SOURCE] = sha(ROOT / _ULTRA_V6_SOURCE)
        if start_policy == "continuation":
            identity["sources"][_CONTINUATION_SOURCE] = sha(ROOT / _CONTINUATION_SOURCE)
    base.update(time_scale_s=controls["calibration"]["timeScaleSeconds"] * time_scale_factor,
                ramp=final["ramp"], damping=final["damping"])
    return GridSource(grid, workspace, base, AdaptiveHistory(**controls["adaptiveHistory"]), identity, angles, preparation)


# Accept exact writer generations (with independent LF/CRLF checkout variants).
_ARCHIVE_WRITER_GENERATIONS = (
    {  # Release C20/C100 (2f3fec6)
        "tyres/tools/tyre_build_grid_patch.py": (
            "1525b787a0f67c6d5667621413aa47ed6e3cb4f2cbc731c3844d650d07829866",
            "041e54799ab803955c4f4ff9a2f89d4d6aafba9294a778cb51138defb764e73d"),
        "tyres/tools/tyre_build_patch_equilibrium.py": (
            "d87db8a77b17010eac377585742f6a16ba9c2dcf38316d2ea4405c0485964044",
            "5d91454a6af1a0b2ba1e17d4d1fb012a660ff3f8a0c00429d9c8c0268e81ee85"),
        "tyres/tools/tyre_build_ultra_prefetch.py": (
            "a59cb0f014c22af86a7f3aa79722577e4852eb0371292d4308b9b040f8e400e8",
            "377560e53c38914939e9b8855186ed5e46a7ce17f0dd27fccd78220be202cf89"),
        "tyres/tools/tyre_build_ultra_cli.py": (
            "e715785ef95b5b014384adef0f2f942c0893ac3c07d73cf87f1fcece63513f73",
            "537255fb1f2a2c93c0ab818274fa741b043ec09439f20cc428cd6878f6822b0a"),
        "tyres/tools/tyre_build_short_confirmation.py": (
            "b396b363c37c36f7676eb70f1000a698da51bd14996fef5379454b8c57f03a34",
            "59e2bad6ed956067d5a300b961a329fbf6af29d94221958b155f94fae5cca758"),
        "tyres/tools/tyre_build_patch_tangent.py": (
            "d6b7b0c9cd214bfd66000939c65272d66c7cadabffa2a16cb7e5714edb0089ae",
            "17c3cee6fafdfd41310c483dc47039438eae2bd8bc6f539354e0754ab25ee7f1"),
        "tyres/tools/tyre_build_patch_normal_parallel.py": (
            "0b7f530b82ee2078b9dba201e7e21c779a6b721c120034b452e0c9cfecb8f6b7",
            "eb4dedd4974bd8597a5b666e8f5aed62e5eab9e2b27a63b33e8d6a4dcb451cbc"),
    },
    {  # Trace-only writer (fbc55cf)
        "tyres/tools/tyre_build_grid_patch.py": (
            "7507d5e407d4b63a043d6cbab3a813697f76faf4532fd4051e95fa937427b000",
            "5e95a51083c923cdde011eff295ba117f9e40f3cfc921380ecce4eed5bc55a17"),
        "tyres/tools/tyre_build_patch_equilibrium.py": (
            "a6e5742df02054813bd251edc6519ec485405fdc005c0781b4e7e0f0279cce55",
            "4202c2563405ea89fda08a00ab32583c4a63390e27ed503ce22b363eba30752a"),
        "tyres/tools/tyre_build_ultra_prefetch.py": (
            "bbb140db03b0754739524be6a780316d89089511f826b72e9faf64f125915329",
            "ec6dba0fa2e7dc26e0cc89ff38b5c6023f60b3bd0532ccf75542f4022883330e"),
        "tyres/tools/tyre_build_ultra_cli.py": (
            "a08ec25a8e1f76287cb5570394b65e8d174a831a8c2f257cf9359b8e8c262495",
            "ae976e993a5a73f96deb9f9fdefbeb89eeba8139b4ebfa5be3a016db4b7df1dd"),
        "tyres/tools/tyre_build_short_confirmation.py": (
            "14ea4c37773df9ebdb3941d66b174575d304815536b5fd6629f576fffa3bc9c0",
            "6170ec34ab6f12666e782ce2457d0c88433622c0bd0c4cd7d6ac72d0f5f5fbad"),
        "tyres/tools/tyre_build_patch_tangent.py": (
            "53d2c4cb2639c0c4735b45bd14a0f5ab6c69bd91d65159421d27b51c46bddd52",
            "2d53e47f61e08a6d5402bebc4dc891c1052b5b960a06d8cd3ccd84911c73a1a2"),
        "tyres/tools/tyre_build_patch_normal_parallel.py": (
            "0b7f530b82ee2078b9dba201e7e21c779a6b721c120034b452e0c9cfecb8f6b7",
            "eb4dedd4974bd8597a5b666e8f5aed62e5eab9e2b27a63b33e8d6a4dcb451cbc"),
    },
    {  # Persistent prefetch writer (56bafd4)
        "tyres/tools/tyre_build_grid_patch.py": (
            "ca56e3452382a180a636587e953d2a57ed2f0f861bbd5337dc0cfb66925f021e",
            "d8cd9af7c8a99766168b9b846ade78146083b0009a94ddd98144a1661864525e"),
        "tyres/tools/tyre_build_patch_equilibrium.py": (
            "7dc08918da9501862b97bfc00c7d835b3336174a9892a1d792d5ccb767def1b3",
            "4065fa5b4f4f083b02e633a6e6364e4cf10151ca3099420ceae35e88e77232f7"),
        "tyres/tools/tyre_build_ultra_prefetch.py": (
            "ef0533837651f23f495bb52b202d80f495a274703611a5208d89bd67791b7329",
            "af1b362a4583a03807c70b32858eac4de7fcdea646645e936bb761cc6fa47002"),
        "tyres/tools/tyre_build_ultra_cli.py": (
            "ed32c91d8744b4065df505dffdad220349b0a13d6a4c62927f85979b9cf1b4e6",
            "53a47861c409fd7dc234d7a6ee521a3536211d393bb2c648dcdb4ae0c09aebee"),
        "tyres/tools/tyre_build_short_confirmation.py": (
            "14ea4c37773df9ebdb3941d66b174575d304815536b5fd6629f576fffa3bc9c0",
            "6170ec34ab6f12666e782ce2457d0c88433622c0bd0c4cd7d6ac72d0f5f5fbad"),
        "tyres/tools/tyre_build_patch_tangent.py": (
            "53d2c4cb2639c0c4735b45bd14a0f5ab6c69bd91d65159421d27b51c46bddd52",
            "2d53e47f61e08a6d5402bebc4dc891c1052b5b960a06d8cd3ccd84911c73a1a2"),
        "tyres/tools/tyre_build_patch_normal_parallel.py": (
            "0b7f530b82ee2078b9dba201e7e21c779a6b721c120034b452e0c9cfecb8f6b7",
            "eb4dedd4974bd8597a5b666e8f5aed62e5eab9e2b27a63b33e8d6a4dcb451cbc"),
    },
)

# Complete writer inventories (LF and CRLF) immediately before the optional C20/C40 policy.
_BEFORE_SHORT_CONFIRMATION = (
    {
        'tyres/tools/tyre_build_grid_patch.py': '0946f3cb74d9e8fe283b184e61adfd54f45843d61a619aa83ca3332456a301d8',
        'tyres/tools/tyre_build_grid_patch_resident.py': 'e8bd29cef209a4a22eb58948c59e9c69600ade92daeb89d76a1b077be9e61191',
        'tyres/tools/tyre_build_ultra_prefetch.py': '95338b25cc66dc81cf09fe08b7863fdc54a870c317279347e68fd6c5ac5abdcd',
        'tyres/tools/tyre_build_patch_equilibrium.py': '0de1e3099f358b406011f76319a824fca60dfd589f3165109c286948bcd7a5a5',
        'tyres/tools/tyre_build_patch_terminal.py': 'b23a925d734f263d3fdb841d29f5a5cdfd5f6e9d6d804dd6192667ce7f349c7b',
        'tyres/reconstruction/qsa_multipoint.py': '7fed4f4900da7e6ae497f9d1a4c67451a6c64bf6d01a82bb2982a90e1512188a',
        'tyres/tools/tyre_build_ultra_cli.py': 'c3e8f3f7e210f0c6c97a95222d04d212772621ddb864836aef5d2627971ea518',
    },
    {
        'tyres/tools/tyre_build_grid_patch.py': 'da9816edeabdc57d7e761268523c7975fe560f02e1f3d748c806b456373a8e81',
        'tyres/tools/tyre_build_grid_patch_resident.py': '46d57b4814fe716ad389572538568eac0dad96026f2d0288014eb301b8c87349',
        'tyres/tools/tyre_build_ultra_prefetch.py': '0df424adcc1161c35bfe9786dec69513bf0325fd84420ece90428e30ca34d948',
        'tyres/tools/tyre_build_patch_equilibrium.py': 'd03ca42be4d03d13f0bade3a50c056955e7afb0ea7d7ac58f23bf3dbe0611bef',
        'tyres/tools/tyre_build_patch_terminal.py': '0c74cf03572d5b772a866c7cc9b19a357eb0da37e5aef03bc74b3d682e87773f',
        'tyres/reconstruction/qsa_multipoint.py': '233f8b87a5bc87a42384980ff270f9ddec67180f874a06eb2cd84a09ce5f8a8e',
        'tyres/tools/tyre_build_ultra_cli.py': 'a813f5492c2dce7697726e5088f38921e6a547277442670422cc77cc0125b328',
    },
)


_PRE_RELAX_WRITERS = (
    "4243d861a678ae0520a7f58afb06f526e60833484b5092585a3d7884876d62ca",
    "306439e870090ea43eb54a001a5344e6de7982859e2b153c26fc4d4b2a76b595",
)
_PRE_RELAX_INVENTORIES = (
    "35080053c4748574c343f2bb06886cb211696ec62f9ce298022e62a9f9054c07",
    "4375b864ae9fa183b21830be118b1c536f0c02f387f163a1e3bfd873601e4ee1",
)


_PRE_SCALING_WRITERS = {
    "b20bb7e6d6783fa0e1243f947feb5a0c0a0e865e2b6ffce4e218ce5c76624459",
    "54765894737e7757d9e4abb1f5a47c22592837d51e63bfb8c85c2ce5b53490dd",
    "b55be2384f049962e167ea83926bceb472a58c8a036364bc4b04060f8d2bb7dd",
    "f282d3662dd711bad2a3f82208c41d8125be19737656482d9d7b530c651d548e",
}
_PRE_SCALING_SOURCES = {
    _INVENTORY_SOURCE: (
        "d55080c5267e6c9bd59889653e01f628fce381d37f8230377f6a860c28b1870e",
        "4c272d2df64c796d4a500ca52ab10922a7a9a8bf95f0bf07b282e0a048f57eb4",
    ),
    _RESIDENT_SOURCE: (
        "5a556a27fe93ce4131534e94f672f485948a9a7e56beb54ab086d2aa8f2743bd",
        "cd83cb26bce3dfe5db85b532b4cc2e39847e6ee0d29f3b8ab8b1c258229fff06",
    ),
    _CANDIDATE_HANDOFF_SOURCE: (
        "21dab60edd1ab355b59e4626066ac54f4dc0113b5f84d8a39e1d20021b651b24",
        "6164c120f5adcb4d1743d08e55258424b821f8bc09391630b33e28970e6896d2",
    ),
}
_SCALING_WRITERS = (
    "0a857dfd3e31d8440d4b36032c3d5e6f361e616c5467c9a6742946a7766bbdf1",
    "7f7aec79c6aa6967754ac780653f7bd529fb061e17a2d799ad8d788e07b4ab3b",
)
_SCALING_INVENTORIES = (
    "45b5f27168775af1745ce38f0ef42b36e7bcb657a69cb5a3f65e8395e8e60ec2",
    "e1f9c981bc5521dd31984ac5680d9bbbe78fa328743e774d61a8637af8b47d8f",
)
_PRE_RECOVERY_WRITERS = (
    "bb79c543a7461cff6137f88a8c21f0546dda9103178c720d00a22a1c0c0a52cc",
    "b146ee67574dba7fade6b819f40a794466d2e9ef27c98b7edd1fcffdd6f71069",
)
_PRE_RECOVERY_HANDOFFS = (
    "025c8ecb2c6ed5a2f22d481f1c6195057260cbabd5e02374743e1ddb174d3a38",
    "f29cda4d9a18851ed814da9c1685fa3e24b16b3bd52a062aa9922364d0324237",
)
_PRE_PATCH_TIME_SCALE_WRITERS = (
    "bf174de915e5c75178463a0cd19d3ac1262402cb8522eda5d336bccf39bc9f5d",
    "390ab45c25d3ae10125e9dbb1b88fe0245d06a4e9bc74d6b98f92203cbba837e",
)
_PRE_PATCH_TIME_SCALE_RESIDENTS = (
    "9a4ddf6e9d868baf1d20f3dcac19860a466232c481ca8638f326ce0d2170ffe0",
    "96907f72c4361ebeb5532d4293e0f636d7cff63e35d435a7bf6180e0f725df4d",
)
_INITIAL_PATCH_TIME_SCALE_WRITERS = (
    "298c101066275e844df076bc7c7ec3a446a38af7d1497b521a98d29e6a81beb5",
    "062a79e017184dbca11ca1e36a6f2cd36a48424b83b908962200d355cddd032e",
)
_INITIAL_PATCH_TIME_SCALE_RESIDENTS = (
    "809aeeaeb9872a01c4f62bd7b94a1098500819ff276ea126e5f1a9b25ce3fd6c",
    "d673581d1ef280faea6b7ab64d0f6133d7c6fce58fb230993414a62a463d59ca",
)
_PRE_EXTENDED_PATCH_CHECKPOINTS = {
    "tyres/tools/patch_contact_checkpoint_v6.py": (
        "5a71f7e00b8263aa933b70d7da97ac18a19c718793ee57fe939e4ea7fd11f8f7",
        "a8bc156a213fadfdf67a985ce8a9daaa287d6cb793d755ab8d24ca5b7ed2a618",
        "26eaf6d809b76ddbbddb1b0cda9d2129683d731b7a561e1a549903a3ffa2d8f9",
        "0bec186fb9aefd686a23b7182f6c2f16772c9102ced952efbd9ea200bba8d970",
    ),
    "tyres/tools/tyre_build_patch_terminal.py": (
        "a24dd05b276f260235e436ce039732523128033caa49fcdc4ecf1a74c0907fa5",
        "82c4eea7be990453ead18f41824e0e30504c2b6daa03ffe69157a70cc2a231f3",
    ),
}
_PRE_EXPLICIT_PATCH_SCALE = {
    "tyres/tools/tyre_build_grid_patch.py": (
        "3078cece3d73d9f4c4e532524f2572ca2f799a7f04cd309259bc425936bc9038",
        "f9dc45c72d36920061537bd623ec0bae60ed2dc99c77c4dc26f1db4ac118b2ea",
    ),
    _RESIDENT_SOURCE: (
        "c42a25201145f3e670451fd0a48b8efe653d74ca1d51bccefe0b8af6bae2eb30",
        "67a489d4577dcff58b64e06c58bb915b694e988150b00c325a6d2c2fa7fcc096",
    ),
}
_PRE_LONGER_TANGENTIAL_PATCH = {
    "tyres/tools/tyre_build_grid_patch.py": (
        "ba83006f3d39aff75ca0caac0e8321559000ccdccc7c9d6384b242b3ef3536a1",
        "118b11c58c57de21e2ce75254555d5ff21affc8b2566a25dfb5ab3e8b359daf3",
    ),
    _RESIDENT_SOURCE: (
        "f83dce2a214432fe6561f5dda072364417389901a3ca9705ceabfe4e6e52c986",
        "39d9ee7fad5bb700dadcfbdd9d197be1e2e46693a0e42342d2b17395f59eb408",
    ),
}
_PRE_LONGER_NORMAL_PATCH = {
    "tyres/tools/tyre_build_grid_patch.py": (
        "7b686e848a48c5402e16caf0af1112cb68ce43fecf71da27c6b4361ae1b6666e",
        "fa588499fa5755b600247e344af56113f58588875633270110ab2e92e3b56dfb",
    ),
    _RESIDENT_SOURCE: (
        "21479fa4588273d5b0f52e3242be81e74c88edd64600bf664f87aff6f5a1e826",
        "fcdce22887f2a8674ac8cc5747a74f6096452ec5dfd782184accf065ea85182f",
    ),
}


def _matches_grid(identity, expected, *, archived_equilibrium_export=False):
    if identity == expected:
        return True
    if not isinstance(identity, dict):
        return False
    sources = identity.get("sources")
    if isinstance(sources, dict):
        writer = "tyres/tools/tyre_build_grid_patch.py"
        resident = sources.get(_RESIDENT_SOURCE)
        if sources.get(writer) != expected["sources"].get(writer):
            archived = {path: sources[path] for path, hashes in _PRE_EXTENDED_PATCH_CHECKPOINTS.items()
                        if path in expected["sources"] and sources.get(path) in hashes}
            expected = dict(expected, sources={**expected["sources"], **archived})
        if (any(all(sources.get(path) in hashes for path, hashes in generation.items())
                for generation in (_PRE_LONGER_NORMAL_PATCH, _PRE_LONGER_TANGENTIAL_PATCH))
                or ("patchTimeScaleOverride" not in expected
                    and all(sources.get(path) in hashes for path, hashes in _PRE_EXPLICIT_PATCH_SCALE.items()))):
            return identity == dict(expected, sources={**expected["sources"], writer: sources[writer],
                                                       _RESIDENT_SOURCE: resident})
        if sources.get(writer) in _INITIAL_PATCH_TIME_SCALE_WRITERS and resident in _INITIAL_PATCH_TIME_SCALE_RESIDENTS:
            return identity == dict(expected, sources={**expected["sources"], writer: sources[writer],
                                                       _RESIDENT_SOURCE: resident})
        if ("patchTimeScaleFactor" not in expected and sources.get(writer) != expected["sources"].get(writer)
                and resident in _PRE_PATCH_TIME_SCALE_RESIDENTS):
            expected = dict(expected, sources={**expected["sources"], _RESIDENT_SOURCE: resident})
            if sources.get(writer) in _PRE_PATCH_TIME_SCALE_WRITERS:
                return identity == dict(expected, sources={**expected["sources"], writer: sources[writer]})
        handoff = sources.get(_CANDIDATE_HANDOFF_SOURCE)
        if (sources.get(writer) != expected["sources"].get(writer) and _CANDIDATE_HANDOFF_SOURCE in expected["sources"]
                and handoff in _PRE_RECOVERY_HANDOFFS and "structuralRecovery" not in expected):
            expected = dict(expected, sources={**expected["sources"], _CANDIDATE_HANDOFF_SOURCE: handoff})
        if sources.get(writer) in _PRE_RECOVERY_WRITERS:
            archived = {**expected["sources"], writer: sources[writer]}
            return ("structuralRecovery" not in expected
                    and (_CANDIDATE_HANDOFF_SOURCE not in archived or handoff in _PRE_RECOVERY_HANDOFFS)
                    and identity == dict(expected, sources=archived))
        # Older generations were bound to the previous native inventory.
        # Require that pair before reconstructing their exact source sets.
        if sources.get(writer) in _SCALING_WRITERS:
            archived = {**expected["sources"], writer: sources[writer]}
            if _INVENTORY_SOURCE in archived:
                inventory = sources.get(_INVENTORY_SOURCE)
                if inventory not in _SCALING_INVENTORIES:
                    return False
                archived[_INVENTORY_SOURCE] = inventory
            return identity == dict(expected, sources=archived)
        if sources.get(writer) != expected["sources"].get(writer):
            archived = dict(expected["sources"])
            paths = [path for path in _PRE_SCALING_SOURCES if path in archived]
            verified = {path: sources[path] for path in paths if sources.get(path) in _PRE_SCALING_SOURCES[path]}
            if isinstance(sources.get(writer), str) and sources[writer] in _PRE_SCALING_WRITERS:
                return (len(verified) == len(paths) and
                        identity == dict(expected, sources={**archived, **verified, writer: sources[writer]}))
            expected = dict(expected, sources={**archived, **verified})
        if sources.get(writer) != expected["sources"].get(writer):
            archived = dict(expected["sources"])
            if _INVENTORY_SOURCE in archived:
                inventory = sources.get(_INVENTORY_SOURCE)
                if inventory in _PRE_RELAX_INVENTORIES:
                    archived[_INVENTORY_SOURCE] = inventory
                elif inventory == archived[_INVENTORY_SOURCE] and inventory not in _PRE_SCALING_SOURCES[_INVENTORY_SOURCE]:
                    return False
            if sources.get(writer) in _PRE_RELAX_WRITERS:
                archived[writer] = sources[writer]
                return identity == dict(expected, sources=archived)
            expected = dict(expected, sources=archived)
        for generation in _ARCHIVE_WRITER_GENERATIONS:
            archived = dict(expected["sources"])
            for path, hashes in generation.items():
                if path in archived:
                    value = sources.get(path)
                    if not isinstance(value, str) or value not in hashes:
                        break
                    archived[path] = value
            else:
                if identity == dict(expected, sources=archived):
                    return True
    if "shortPatchConfirmation" in identity or "shortPatchConfirmation" in expected:
        return False
    if _matches_previous_grid(identity, expected, archived_equilibrium_export=archived_equilibrium_export):
        return True
    for previous in _BEFORE_SHORT_CONFIRMATION:
        sources = {key: previous.get(key, value) for key, value in expected["sources"].items()}
        if _matches_previous_grid(identity, dict(expected, sources=sources),
                                  archived_equilibrium_export=archived_equilibrium_export):
            return True
    return False


def _matches_previous_grid(identity, expected, *, archived_equilibrium_export=False):
    if identity == expected:
        return True
    sources = identity.get("sources") if isinstance(identity, dict) else None
    own_path = "tyres/tools/tyre_build_grid_patch.py"
    if isinstance(sources, dict):
        if expected["sources"].get(_RESIDENT_SOURCE) in _BINARY_CHECKPOINT_RESIDENTS:
            archived = dict(expected["sources"])
            archived.pop(_BINARY_CHECKPOINT_SOURCE, None)
            for writer, resident in _BEFORE_BINARY_CHECKPOINT:
                previous = {**archived, own_path: writer, _RESIDENT_SOURCE: resident}
                if _matches_previous_grid(identity, dict(expected, sources=previous),
                                 archived_equilibrium_export=archived_equilibrium_export):
                    return True
            return False
        old_writer = sources.get(own_path)
        if expected["sources"].get(_RESIDENT_SOURCE) in _TEMPERATURE_CACHE_RESIDENTS:
            for writer, resident in _BEFORE_TEMPERATURE_CACHE:
                # The measured cache build used the preceding writer and its new resident.
                measured = {**expected["sources"], own_path: writer}
                if identity == dict(expected, sources=measured):
                    return True
                previous = {**measured, _RESIDENT_SOURCE: resident}
                if _matches_previous_grid(identity, dict(expected, sources=previous),
                                 archived_equilibrium_export=archived_equilibrium_export):
                    return True
            return False
        if isinstance(old_writer, str) and old_writer in _BEFORE_OBSERVATION_WRITER:
            return identity == dict(expected, sources={**expected["sources"], own_path: old_writer})
        if (old_writer != expected["sources"].get(own_path)
                and not any(path in sources for path in _NORMAL_PARALLEL_SOURCES)):
            archived = {path: value for path, value in expected["sources"].items()
                        if path not in _NORMAL_PARALLEL_SOURCES}
            for path, hashes in _BEFORE_NORMAL_PARALLEL_SOURCES.items():
                previous = sources.get(path)
                if isinstance(previous, str) and previous in hashes:
                    archived[path] = previous
            expected = dict(expected, sources=archived)
            if _NORMAL_PARALLEL_RUNTIME in expected.get("patchSolverLibraries", {}):
                libraries = dict(expected["patchSolverLibraries"])
                libraries.pop(_NORMAL_PARALLEL_RUNTIME)
                expected["patchSolverLibraries"] = libraries
        if isinstance(old_writer, str) and old_writer in _BEFORE_NORMAL_PARALLEL:
            for path, hashes in _BEFORE_NORMAL_PARALLEL_SOURCES.items():
                if path in expected["sources"]:
                    previous = sources.get(path)
                    if not isinstance(previous, str) or previous not in hashes:
                        return False
            return identity == dict(expected, sources={**expected["sources"], own_path: old_writer})
        if old_writer != expected["sources"].get(own_path) and _STATIC_POOL_SOURCE not in sources:
            archived = dict(expected["sources"])
            archived.pop(_STATIC_POOL_SOURCE, None)
            for path, hashes in _BEFORE_STATIC_POOL_SOURCES.items():
                previous = sources.get(path)
                if isinstance(previous, str) and previous in hashes:
                    archived[path] = previous
            expected = dict(expected, sources=archived)
            if "patchSolverLibraries" in expected:
                libraries = dict(expected["patchSolverLibraries"])
                libraries.pop("staticPoolLibrarySha256", None)
                libraries.pop("staticPoolManifestSha256", None)
                expected["patchSolverLibraries"] = libraries
        if isinstance(old_writer, str) and old_writer in _BEFORE_STATIC_POOL:
            return identity == dict(expected, sources={**expected["sources"], own_path: old_writer})
        if old_writer != expected["sources"].get(own_path) and _CANDIDATE_HANDOFF_SOURCE not in sources:
            archived = dict(expected["sources"])
            archived.pop(_CANDIDATE_HANDOFF_SOURCE, None)
            equilibrium = sources.get(_EQUILIBRIUM_SOURCE)
            if isinstance(equilibrium, str) and equilibrium in _BEFORE_CANDIDATE_HANDOFF_EQUILIBRIUM:
                archived[_EQUILIBRIUM_SOURCE] = equilibrium
            expected = dict(expected, sources=archived)
        if isinstance(old_writer, str) and old_writer in _BEFORE_CANDIDATE_HANDOFF:
            return identity == dict(expected, sources={**expected["sources"], own_path: old_writer})
        if old_writer != expected["sources"].get(own_path) and _FAST_BINDING_SOURCE not in sources:
            archived = dict(expected["sources"])
            archived.pop(_FAST_BINDING_SOURCE, None)
            resident = sources.get(_RESIDENT_SOURCE)
            if isinstance(resident, str) and resident in _BEFORE_FAST_BINDING_RESIDENT:
                archived[_RESIDENT_SOURCE] = resident
            expected = dict(expected, sources=archived)
        if isinstance(old_writer, str) and old_writer in _BEFORE_FAST_BINDING:
            return identity == dict(expected, sources={**expected["sources"], own_path: old_writer})
        if old_writer != expected["sources"].get(own_path) and _ULTRA_V6_SOURCE not in sources:
            archived = dict(expected["sources"])
            archived.pop(_ULTRA_V6_SOURCE, None)
            expected = dict(expected, sources=archived)
        if isinstance(old_writer, str) and old_writer in _BEFORE_ULTRA_V6:
            return identity == dict(expected, sources={**expected["sources"], own_path: old_writer})
        equilibrium_archive = (archived_equilibrium_export
                               and identity.get("patchStartPolicy") == expected.get("patchStartPolicy") == "equilibrium")
        if equilibrium_archive and _STATIC_PREFETCH_SOURCE not in sources:
            archived = dict(expected["sources"])
            archived.pop(_STATIC_PREFETCH_SOURCE, None)
            expected = dict(expected, sources=archived)
        if isinstance(old_writer, str) and old_writer in _BEFORE_STATIC_PREFETCH:
            return identity == dict(expected, sources={**expected["sources"], own_path: old_writer})
        if equilibrium_archive and _TANGENT_SOURCE not in sources and _TANGENT_SOURCE in expected["sources"]:
            archived = dict(expected["sources"])
            archived.pop(_TANGENT_SOURCE)
            libraries = dict(expected["patchSolverLibraries"])
            libraries.pop("tangentLibrarySha256")
            libraries.pop("tangentManifestSha256")
            expected = dict(expected, sources=archived, patchSolverLibraries=libraries)
        if isinstance(old_writer, str) and old_writer in _BEFORE_ANALYTICAL_TANGENT:
            archived = {**expected["sources"], own_path: old_writer}
            old_solver = sources.get(_EQUILIBRIUM_SOURCE)
            continuation = identity.get("patchStartPolicy") == expected.get("patchStartPolicy") == "continuation"
            if ((equilibrium_archive or continuation) and isinstance(old_solver, str)
                    and old_solver in _BEFORE_ANALYTICAL_EQUILIBRIUM):
                archived[_EQUILIBRIUM_SOURCE] = old_solver
            return identity == dict(expected, sources=archived)
        if "patchSourcePreparationOrigin" in identity:
            return False  # Earlier writers did not publish this field.
        # Earlier equilibrium writers used Python for this specific structural
        # lineage. Reconstruct their expected inventory only at known writers.
        nested_preparation = expected.get("patchSourcePreparationOrigin") == "structuralEquilibrium"
        if nested_preparation and "patchSourcePreparation" not in identity:
            expected = dict(expected)
            expected.pop("patchSourcePreparationOrigin")
            expected.pop("patchSourcePreparation")
        if isinstance(old_writer, str) and old_writer in _BEFORE_EQUILIBRIUM_PATCH_PREPARATION:
            archived = {**expected["sources"], own_path: old_writer}
            if (equilibrium_archive and nested_preparation and "patchSourcePreparation" not in identity
                    and sources.get(_EQUILIBRIUM_SOURCE) == _TANGENTIAL_EQUILIBRIUM_SOLVER):
                archived[_EQUILIBRIUM_SOURCE] = _TANGENTIAL_EQUILIBRIUM_SOLVER
            return identity == dict(expected, sources=archived)
        for inventory in (_BEFORE_WARM_CACHE, _BEFORE_PARALLEL_CASES):
            if all(isinstance(sources.get(path), str) and sources[path] in hashes
                   for path, hashes in inventory.items()):
                archived = {path: sources[path] for path in inventory}
                return identity == dict(expected, sources={**expected["sources"], **archived})
    if not isinstance(sources, dict) or "patchSourcePreparation" in identity:
        return False
    # Older Patch jobs did not use this constructor. Keep the existing known
    # archive combinations and every other source, binary and structural hash.
    cache_hash = sources.get(_PREPARATION_SOURCE)
    if not isinstance(cache_hash, str) or cache_hash not in _PRE_NATIVE_PATCH_MESH[_PREPARATION_SOURCE]:
        return False
    expected = dict(expected, sources={**expected["sources"], _PREPARATION_SOURCE: cache_hash})
    expected.pop("patchSourcePreparation", None)
    if _INVENTORY_SOURCE in sources:
        inventory_hash = sources[_INVENTORY_SOURCE]
        if not isinstance(inventory_hash, str) or inventory_hash not in _PRE_FORCE_SECTOR_INVENTORY:
            return False
        expected["sources"][_INVENTORY_SOURCE] = inventory_hash
    if all(isinstance(sources.get(p), str) and sources[p] in hashes for p, hashes in _PRE_NATIVE_PATCH_MESH.items()):
        return identity == dict(expected, sources={**expected["sources"], **{p: sources[p] for p in _PRE_NATIVE_PATCH_MESH}})
    if expected.get("patchStartPolicy") == "continuation":
        return False
    own_sha = sources.get(own_path)
    if isinstance(own_sha, str) and own_sha in _PRE_CONTINUATION_ADAPTERS[own_path]:
        previous_sources = dict(expected["sources"])
        for path, hashes in _PRE_CONTINUATION_ADAPTERS.items():
            if not isinstance(sources.get(path), str) or sources[path] not in hashes:
                return False
            previous_sources[path] = sources[path]
        return identity == {**expected, "sources": previous_sources}
    if isinstance(sources.get(own_path), str) and sources[own_path] in _PRE_OUTPUT_REDUCTIONS[own_path]:
        previous_sources = dict(expected["sources"])
        for path, hashes in _PRE_OUTPUT_REDUCTIONS.items():
            if path in previous_sources:
                if not isinstance(sources.get(path), str) or sources[path] not in hashes:
                    return False
                previous_sources[path] = sources[path]
        previous_sources.pop(_INVENTORY_SOURCE, None)
        return identity == {**expected, "sources": previous_sources}
    previous = dict(expected)
    # Older manifest-bound adapters predate the optional I/O sidecar.
    # Only the exact source sets verified below can use that lineage.
    previous.pop("fastPatchIo", None)
    report_sha = sources.get(REPORT_SOURCE)
    if isinstance(report_sha, str) and report_sha in _RELEASE_ADAPTERS[REPORT_SOURCE]:
        archived = _RELEASE_ADAPTERS
        if "patchStartPolicy" in expected:
            archived = {**archived, **_RELEASE_EQUILIBRIUM}
            libraries = dict(previous["patchSolverLibraries"])
            libraries.pop("staticManifestSha256", None)
            libraries.pop("staticLibrarySha256", None)
            previous["patchSolverLibraries"] = libraries
    elif "patchStartPolicy" in expected:
        return False
    elif REPORT_SOURCE in sources:
        archived = _PRE_SOLVE_MODE_ADAPTERS
    elif PACKING_SOURCE in sources:
        archived = _PRE_HANDOFF_ADAPTERS
    else:
        archived = _PRE_PACKING_ADAPTERS
    archived = {**archived, **_ARCHIVED_OBSERVERS}
    for name, hashes in archived.items():
        value = sources.get(name)
        if not isinstance(value, str) or value not in hashes:
            return False
    previous_sources = dict(expected["sources"])
    for name in _FAST_MODULES:
        previous_sources.pop(name, None)
    if REPORT_SOURCE not in sources:
        previous_sources.pop(REPORT_SOURCE)
    if PACKING_SOURCE not in sources:
        previous_sources.pop(PACKING_SOURCE)
    elif (previous_sources.get(PACKING_SOURCE) in _RELEASE_PACKING_HASHES and
          isinstance(sources[PACKING_SOURCE], str) and sources[PACKING_SOURCE] in _RELEASE_PACKING_HASHES):
        # Identical released packing implementation, in its LF and CRLF forms.
        previous_sources[PACKING_SOURCE] = sources[PACKING_SOURCE]
    previous_sources.update({name: sources[name] for name in archived})
    return identity == dict(previous, sources=previous_sources)


def _checkpoint_state_file(folder, manifest):
    name = manifest.get("state_file", "state.json.gz")
    if name not in ("state.json.gz", "state.bin"):
        raise ValueError("Invalid Patch checkpoint state filename")
    return folder / name


@trace.traced("patch.authenticate")
def _read_test(path, source, *, terminal, archived_equilibrium_export=False):
    path = Path(path).resolve(strict=True)
    report = _read(path)
    provenance = report["provenance"]
    ordinal = report["ordinal"]
    matches = _matches_grid(provenance["grid"], source.identity,
                            archived_equilibrium_export=archived_equilibrium_export)
    if (report.get("kind") != KIND or not matches
            or provenance["tgm_sha256"] != source.grid.model.sha256
            or report.get("sourceOnly") is not True or report.get("nativeSolvedInputUsed") is not False
            or type(ordinal) is not int or not 0 <= ordinal < TOTAL or provenance["ordinal"] != ordinal
            or (report["case"], report["test"]) != divmod(ordinal, TESTS_PER_CASE)
            or report["complete"] is not terminal
            or (report["stopped"] == "converged_block") != terminal):
        raise ValueError("Patch report lineage, order or status differs")
    folder = Path(report["stateCheckpoint"]).resolve(strict=True)
    manifest_path = folder / "manifest.json"
    manifest = _read(manifest_path)
    manifest_sha = sha(manifest_path)
    payload = _checkpoint_state_file(folder, manifest)
    short = False
    if terminal and report["patchSteps"] in (20, 40):
        from tyres.tools.tyre_build_short_confirmation import validate_short_report
        short = validate_short_report(report)
    if payload.name == "state.bin" and (
        not terminal or (report["patchSteps"] != 100 and not short)
        or provenance["grid"].get("patchStartPolicy") != "equilibrium"
        or _BINARY_CHECKPOINT_SOURCE not in provenance["grid"]["sources"]
        or report.get("equilibrium", {}).get("selected") != "equilibrium"
        or payload.stat().st_size > _BINARY_CHECKPOINT_MAX_BYTES
    ):
        raise ValueError("Binary Patch state requires the matching confirmed Ultra test")
    if (report["checkpointManifestSha256"] != manifest_sha
            or manifest["schema"] != 1 or manifest["provenance"] != provenance
            or manifest["state_sha256"] != sha(payload)
            or manifest["control_sha256"] != sha(folder / "control.json")):
        raise ValueError("Patch checkpoint files or provenance differ")
    controls = _read(folder / "control.json")
    steps = controls["steps"]
    step_limit = provenance.get("patchStepLimit", STEPS_PER_TEST)
    if ("patchStepLimit" in provenance and (
            type(step_limit) is not int or step_limit not in (MAX_FULL_STEPS, TANGENTIAL_STEP_LIMIT)
            or step_limit > patch_step_limit(provenance["grid"], ordinal))):
        raise ValueError("Invalid extended Patch limit")
    if (type(steps) is not int or not 0 < steps <= step_limit
            or steps != report["patchSteps"] or controls["adaptive_history"] != report["adaptiveHistory"]
            or (terminal and ((steps % 100 and not short) or not report["completion"]["complete"]))):
        raise ValueError("Patch readiness or step history differs")
    return path, report, folder, controls


def _terminal_positions(row, source):
    _, report, folder, controls = row
    meta = (folder / "manifest.json").read_bytes()
    if hashlib.sha256(meta).hexdigest() != report["checkpointManifestSha256"]:
        raise ValueError("Patch checkpoint manifest changed before state read")
    manifest = json.loads(meta)
    payload = _checkpoint_state_file(folder, manifest)
    if payload.name == "state.bin":
        from tyres.tools.tyre_build_patch_binary_state import read_payload, unpack_state
        header, blocks = read_payload(payload, expected_sha=manifest["state_sha256"])
        state = unpack_state(header, blocks)
    else:
        state = _dynamic(payload)
    if (state["source_sha256"] != source.grid.model.sha256 or state["observation_mode"] != "patch_contact"
            or state["settings_sha256"] != settings_digest(report["provenance"])
            or state["iteration"] != report["patchSteps"] or state["step_counter"] != report["patchSteps"] - 1
            or tuple(state["masses"]) != tuple(source.grid.reference["masses"])
            or len(state["positions"]) != len(source.grid.reference["positions"])
            or len(controls["contact"]) != len(state["positions"])
            or any(not math.isfinite(state[key]) or not 0. <= state[key] <= 1. for key in ("ramp", "damping"))):
        raise ValueError("Invalid Patch terminal state")
    metric = completion_metric(state["forces"], total_mass=source.grid.total_mass,
                               full_state_count=len(state["positions"]))
    if not metric.complete or report["completion"] != asdict(metric):
        raise ValueError("Patch terminal residual does not reproduce the reported completion")
    return state


def _link(path, report):
    return dict(report=str(path), reportSha256=sha(path), manifestSha256=report["checkpointManifestSha256"])


@dataclass(frozen=True)
class PublishedTerminal:
    directory: Path
    progress: object
    manifest_sha256: str
    state_sha256: str
    control_sha256: str


def _publish_completed(folder, progress, provenance, *, fast_io=None, checkpoint_write=None):
    """Write all V6 files privately, then publish the complete directory."""
    folder = Path(folder).resolve()
    if folder.exists() or progress.stopped != "converged_block" or not progress.completion.complete:
        raise ValueError("A new destination and a converged Patch are required")
    with TemporaryDirectory(dir=folder.parent) as temp:
        staged = Path(temp) / folder.name
        if isinstance(progress.state, ConfirmedState):
            if fast_io is None:
                raise ValueError("Missing writer for the confirmed native Patch state")
            write = fast_io.save if checkpoint_write is None else checkpoint_write
            write(staged, progress, provenance)
        else:
            save(staged, progress, provenance=provenance)
        manifest_bytes = (staged / "manifest.json").read_bytes()
        manifest = json.loads(manifest_bytes)
        if manifest["schema"] != 1 or manifest["provenance"] != provenance:
            raise ValueError("Unexpected V6 manifest before publication")
        # save() already hashed both closed payloads. Register their actual
        # published bytes against these exact writer hashes after the report exists.
        receipt = PublishedTerminal(folder, progress, hashlib.sha256(manifest_bytes).hexdigest(),
                                    manifest["state_sha256"], manifest["control_sha256"])
        staged.rename(folder)
    return receipt


def _linked_terminal(link, source):
    if not isinstance(link, dict) or set(link) != {"report", "reportSha256", "manifestSha256"}:
        raise ValueError("A consecutive Patch predecessor link is required")
    row = _read_test(link["report"], source, terminal=True)
    if _link(*row[:2]) != link:
        raise ValueError("Patch predecessor report or manifest digest changed")
    return row


def _prepare_contact(source, previous):
    ordinal = previous[1]["ordinal"] + 1 if previous is not None else 0
    if ordinal >= TOTAL:
        raise ValueError("The final Patch test has no successor")
    case, test = divmod(ordinal, TESTS_PER_CASE)
    base, history, latest = source.base, source.history, None
    if previous is not None:
        latest = _terminal_positions(previous, source)
        history = AdaptiveHistory(**previous[3]["adaptive_history"])
        base = {**base, "ramp": latest["ramp"], "damping": latest["damping"]}
    grid = source.grid
    prepare = prepare_fixed_force_patch_source_test if case >= 7 else prepare_patch_source_test
    prepared, settings, sweep = prepare(grid.model, base, structural_records=grid.profiles,
                                        case=case, test=test, normal=PLANE_NORMAL)
    structural_count = source.identity["structuralTests"]
    cache = None
    if test:
        earlier = None
        if test >= 2:
            row = _linked_terminal(previous[1]["provenance"]["previous"], source)
            if row[1]["ordinal"] != ordinal - 2:
                raise ValueError("Warm position cache is not consecutive")
            earlier = _terminal_positions(row, source)
        cache = PatchPositionCache(structural_count + ordinal - 1, tuple(map(tuple, latest["positions"])),
            structural_count + ordinal - 2 if earlier is not None else None,
            tuple(map(tuple, earlier["positions"])) if earlier is not None else None)
    selected = select_patch_start_positions(case=case, test=test, structural_test_count=structural_count,
        fresh_positions=prepared.state.positions, cache=cache)
    provenance = dict(grid=source.identity, tgm_sha256=grid.model.sha256, ordinal=ordinal,
        previous=_link(*previous[:2]) if previous is not None else None, settingsSha256=settings_digest(settings),
        selectedPositionsSha256=selected.proof["selected_sha256"], positionBranch=selected.branch,
        initializedAdaptiveCounter=history.counter)
    return prepared, settings, sweep, replace(prepared.state, positions=selected.positions), history, provenance, selected.proof


def run_grid_patch(*, structural_result, out, library, previous_report=None, resume=None,
                   max_steps=10000, max_seconds=120., session=None, workers=1, start_policy=None,
                   checkpoint_writer=None):
    """Run one native-order test and save its V6 checkpoint and result report."""
    started = monotonic()
    if session is None:
        from tyres.tools.tyre_build_grid_patch_resident import ResidentGridPatch
        prior = Path(resume or previous_report) if resume or previous_report else None
        use_structural_time_scale = None
        time_scale_override = None
        if prior is not None and prior.is_dir():
            prior = prior.parent / "result.json"
        if prior is not None:
            identity = _read(prior)["provenance"]["grid"]
            use_structural_time_scale = "patchTimeScaleFactor" in identity
            time_scale_override = patch_time_scale_override(identity)
        with ResidentGridPatch(structural_result, library, workers=workers,
                               start_policy="reference" if start_policy is None else start_policy,
                               use_structural_time_scale=use_structural_time_scale,
                               time_scale_override=time_scale_override) as session:
            return _run_resident_patch(session, out, previous_report, resume, max_steps, max_seconds,
                                       started, checkpoint_writer)
    if (start_policy is not None and start_policy != session.start_policy) or (
            session.source.identity["structuralResultSha256"] != sha(Path(structural_result))
            or session.source.workspace.path != Path(library).resolve(strict=True)):
        raise ValueError("The resident Patch session belongs to a different grid result or library")
    return _run_resident_patch(session, out, previous_report, resume, max_steps, max_seconds,
                               started, checkpoint_writer)


def _run_resident_patch(session, out, previous_report, resume, max_steps, max_seconds, started,
                        checkpoint_writer):
    out = Path(out).resolve()
    if out.exists():
        raise FileExistsError(out)
    with trace.span("patch.prepare"):
        admitted = session.prepare(previous_report=previous_report, resume=resume)
    provenance = admitted.provenance
    position_selection = admitted.position_proof
    solver_start = monotonic()
    with trace.span("patch.solver", process_cpu=True, workers=session.workers):
        progress = None
        diagnostics = None
        trial_seconds = 0.
        reference_budget = max_seconds
        if (session.equilibrium is not None and not admitted.steps
                and max_steps >= 100 and max_seconds > 2.):
            attempt = session.equilibrium.try_candidate(session, admitted,
                max_seconds=max_seconds - 1., max_steps=max_steps)
            diagnostics = attempt.diagnostics
            trial_seconds = monotonic() - solver_start
            reference_budget = max(1., max_seconds - trial_seconds)
            if attempt.progress is not None:
                progress = attempt.progress
                seed_digest = positions_sha256(attempt.bundle.positions)
                if progress.steps in (20, 40):
                    provenance = dict(provenance, shortGateEvidence=diagnostics["shortGate"])
                provenance = dict(provenance, positionBranch="certified_patch_equilibrium",
                                  selectedPositionsSha256=seed_digest)
                position_selection = dict(position_selection, branch="certified_patch_equilibrium",
                                          selected_sha256=seed_digest)
        accepted_candidate = progress is not None
        if progress is None:
            with trace.span("native.fallback_binding"):
                session.open_test(admitted)
            solver_start = monotonic() - trial_seconds
            try:
                with trace.span("native.regular_solver"):
                    progress = session.advance(max_steps=max_steps, max_seconds=reference_budget, for_publication=True)
                total_getters = session.total_getter_calls
            finally:
                session.close_test()
        else:
            total_getters = progress.getter_calls
    solver_seconds = monotonic() - solver_start
    return _publish_progress(session, out, admitted, progress, total_getters=total_getters,
        setup_seconds=solver_start - started, solver_seconds=solver_seconds, provenance=provenance,
        position_selection=position_selection, diagnostics=diagnostics, accepted_candidate=accepted_candidate,
        checkpoint_writer=checkpoint_writer)


def publish_resident_patch_progress(session, out, admitted, progress, *, total_getters,
                                    setup_seconds, solver_seconds):
    """Publish ordinary C progress after the caller has verified its initial state against admitted.

    The receiving session must have prepared the canonical predecessor and resume
    state. Timings are durations for this segment, even when work overlapped.
    """
    if session.start_policy != "reference" or admitted is not session._prepared:
        raise ValueError("Publishing regular progress requires the session's current canonical preparation")
    session._check_source()
    limit = admitted.provenance.get("patchStepLimit", STEPS_PER_TEST)
    if (type(progress.steps) is not int or not admitted.steps < progress.steps <= limit
            or progress.state.step_counter != progress.steps - 1
            or type(progress.getter_calls) is not int or progress.getter_calls < 0
            or type(total_getters) is not int or total_getters != admitted.previous_getters + progress.getter_calls
            or any(type(t) not in (int, float) or not math.isfinite(t) or t < 0
                   for t in (setup_seconds, solver_seconds))):
        raise ValueError("Invalid regular Patch counters, getter accounting or segment duration")
    complete = progress.stopped == "converged_block"
    if (progress.stopped not in ("converged_block", "step_limit", "wall_time_limit")
            or complete != bool(progress.completion and progress.completion.complete)
            or (complete and progress.steps % 100)):
        raise ValueError("Invalid regular Patch completion boundary")
    return _publish_progress(session, Path(out).resolve(), admitted, progress, total_getters=total_getters,
        setup_seconds=setup_seconds, solver_seconds=solver_seconds, provenance=admitted.provenance,
        position_selection=admitted.position_proof, diagnostics=None, accepted_candidate=False)


@trace.traced("patch.observation_write")
def _write_observation(path, ordinal, manifest_sha, record, completion, *, confirmed_ultra):
    payload = dict(ordinal=ordinal, checkpointManifestSha256=manifest_sha)
    if (not confirmed_ultra or sys.implementation.name != "cpython" or sys.version_info < (3, 14)
            or type(record) is not SolvedPatchTest or type(completion) is not Completed):
        payload.update(record=asdict(record), completion=asdict(completion))
        write_report(path, payload)
        return sha(path)

    # These two frozen observation records contain only tuples and JSON scalars.
    # Their field order is also the order produced by asdict in the V6 report.
    payload.update(record={f.name: getattr(record, f.name) for f in fields(record)},
                   completion={f.name: getattr(completion, f.name) for f in fields(completion)})
    if path.exists():
        raise FileExistsError("Refusing to overwrite an existing report")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("x+b") as output:
        text = json.dumps(payload, indent=2, allow_nan=False) + "\n"
        # Match write_report's UTF-8 text stream and platform newline conversion.
        raw = text.replace("\n", os.linesep).encode("utf-8")
        if output.write(raw) != len(raw):
            raise OSError("Incomplete Patch observation write")
        output.seek(0)
        digest = hashlib.file_digest(output, "sha256").digest()
        if digest != hashlib.sha256(raw).digest():
            raise OSError("Temporary Patch observation differs from its encoded data")
    temporary.replace(path)
    return digest.hex()


def _publish_progress(session, out, admitted, progress, *, total_getters, setup_seconds, solver_seconds,
                      provenance, position_selection, diagnostics, accepted_candidate, checkpoint_writer=None):
    checkpoint_start = monotonic()
    prepared, settings, sweep = admitted.prepared, admitted.settings, admitted.sweep
    ordinal = provenance["ordinal"]
    case, test = divmod(ordinal, TESTS_PER_CASE)
    out.mkdir(parents=True, exist_ok=False)
    folder = out / "state.checkpoint"
    complete = progress.stopped == "converged_block"
    fast_io = getattr(session.source.workspace, "fast_io", None)
    if complete:
        checkpoint_write = None
        if checkpoint_writer is not None and session.start_policy == "equilibrium" and session.workers >= 4:
            checkpoint_write = partial(checkpoint_writer.save, workers=min(session.workers, checkpoint_writer.workers))
        if session.start_policy == "equilibrium" and accepted_candidate and progress.steps in (20, 40, 100):
            from tyres.tools.tyre_build_patch_binary_state import fits, save as save_binary
            if isinstance(progress.state, ConfirmedState) and fits(progress.state):
                checkpoint_write = save_binary
        with trace.span("patch.checkpoint"):
            receipt = _publish_completed(folder, progress, provenance, fast_io=fast_io,
                                         checkpoint_write=checkpoint_write)
    else:
        with trace.span("patch.checkpoint"):
            save(folder, progress, provenance=provenance)
    report = dict(kind=KIND, schemaVersion=1, sourceOnly=True, nativeSolvedInputUsed=False,
        ordinal=ordinal, case=case, test=test, complete=complete, stopped=progress.stopped,
        status="patch_test_complete" if complete else (
            "patch_test_unconverged" if progress.steps == provenance.get("patchStepLimit", STEPS_PER_TEST)
            else "bounded_partial"),
        patchSteps=progress.steps, invocationSteps=progress.steps - admitted.steps,
        completion=asdict(progress.completion) if progress.completion is not None else None,
        adaptiveHistory=asdict(progress.history), getterCalls=progress.getter_calls,
        totalGetterCalls=total_getters, stateCheckpoint=str(folder),
        checkpointManifestSha256=sha(folder / "manifest.json"), provenance=provenance,
        resumedFromManifestSha256=admitted.resumed_manifest_sha256,
        positionSelection=position_selection, planeOffsetM=settings["plane_offset"],
        nominalDeflectionStepM=sweep["nominal_deflection_step_m"], runtimeReady=False)
    if diagnostics is not None:
        report["equilibrium"] = diagnostics
    if session.start_policy == "continuation":
        pilot_steps = diagnostics.get("pilotSteps", 0) if diagnostics is not None else 0
        if (type(pilot_steps) is not int or pilot_steps < 0 or
                (accepted_candidate and pilot_steps < report["invocationSteps"])):
            raise ValueError("Continuation candidate returned inconsistent native step accounting")
        report["nativeWorkSteps"] = pilot_steps + (0 if accepted_candidate else report["invocationSteps"])
    observation_start = monotonic()
    if complete:
        angles = session.source.angles or load_patch_atan_table(PE)
        actual = progress.state
        with trace.span("patch.observation"):
            record, completion = observe(session.source.grid.model, prepared, settings, sweep,
                dict(positions=actual.positions, masses=actual.masses, patch_force=actual.patch_force,
                     plane_offset=actual.plane_offset, target_x=settings["target_x"], target_z=settings["target_z"]),
                dict(contact=progress.contact), report, atan2_fn=lambda y, x: atan2_observed(y, x, angles),
                summary_fn=fast_io.summary if fast_io is not None else None)
        observed = out / "observation.json"
        report["observationSha256"] = _write_observation(observed, ordinal,
            report["checkpointManifestSha256"], record, completion,
            confirmed_ultra=(accepted_candidate and session.start_policy == "equilibrium"
                             and isinstance(actual, ConfirmedState)))
    finished = monotonic()
    report["elapsedSeconds"] = setup_seconds + solver_seconds + (finished - checkpoint_start)
    report["timing"] = dict(setupSeconds=setup_seconds, solverSeconds=solver_seconds,
        checkpointSeconds=observation_start - checkpoint_start, observationSeconds=finished - observation_start)
    path = out / "result.json"
    with trace.span("patch.report"):
        report_sha = write_report(path, report, return_sha256=complete)
    if complete:
        with trace.span("patch.publication", process_cpu=True):
            session.remember_published(receipt, path, report, report_sha)
    return report


@trace.traced("patch.export", process_cpu=True)
def export_grid_patch(*, structural_result, latest, out, library, start_policy="reference"):
    """Assemble LookupV2/PatchV1 only after all 110 checkpoints converge."""
    # The tip identifies the archived encoder. Admission rechecks its actual sources and hashes.
    tip_identity = _read(Path(latest))["provenance"]["grid"]
    source = admit_structure(structural_result, library, start_policy=start_policy,
                             short_patch_confirmation="shortPatchConfirmation" in tip_identity,
                             use_structural_time_scale="patchTimeScaleFactor" in tip_identity,
                             time_scale_override=patch_time_scale_override(tip_identity))
    row = _read_test(latest, source, terminal=True, archived_equilibrium_export=True)
    # The export records the final writer's authenticated identity. Earlier
    # terminals must belong to that same chain or one of its exact predecessors.
    source = replace(source, identity=row[1]["provenance"]["grid"])
    observations = []
    for ordinal in range(TOTAL - 1, -1, -1):
        path, report, _, _ = row
        if report["ordinal"] != ordinal:
            raise ValueError("All 110 consecutive completed Patch tests are required")
        observation_path = path.with_name("observation.json")
        if sha(observation_path) != report["observationSha256"]:
            raise ValueError("Stored Patch observation digest differs")
        observation = _read(observation_path)
        if (observation["ordinal"] != ordinal
                or observation["checkpointManifestSha256"] != report["checkpointManifestSha256"]):
            raise ValueError("Patch observation does not match the terminal checkpoint")
        completion = Completed(**observation["completion"])
        if completion != Completed(report["patchSteps"], report["completion"]["combined_error"],
                                    report["completion"]["threshold"]):
            raise ValueError("Patch observation convergence differs from the report")
        observations.append((SolvedPatchTest(**observation["record"]), completion, _link(path, report)))
        link = report["provenance"]["previous"]
        if ordinal:
            row = _linked_terminal(link, source)
        elif link is not None:
            raise ValueError("The first Patch test unexpectedly has a predecessor")
    observations.reverse()
    cases = []
    for case in range(PATCH_CASES):
        subset = observations[TESTS_PER_CASE * case:TESTS_PER_CASE * (case + 1)]
        cases.append(CompletedPatchCase(case, tuple(r[0] for r in subset), tuple(r[1] for r in subset)))
    encoder = CalculatedTgmEncoder(library, archived_source=source.grid.model.source,
                                  short_encoder=getattr(source.workspace, "short_encoder", None))
    with trace.span("patch.render"):
        result = source.grid.render(encoder, cases)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    with trace.span("patch.export_files"):
        (out / "calculated.tgm").write_bytes(result.tgm)
        (out / "runtime52.f32le").write_bytes(result.runtime52_f32le)
    report = dict(kind="qsa_grid_calculated", sourceOnly=True, nativeSolvedInputUsed=False,
        axes=result.axes, midDeflectionStepM=result.deflection_step, completedPatchTests=TOTAL,
        structuralIdentity=source.identity, patchAncestry=[row[2] for row in observations],
        files={name: sha(out / name) for name in ("calculated.tgm", "runtime52.f32le")},
        calculatedTgm=str((out / "calculated.tgm").resolve()), lookupReady=True,
        runtimeReady=False)
    write_report(out / "result.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("structural-result", "out", "library"):
        parser.add_argument("--" + name, type=Path, required=True)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--previous-report", type=Path)
    action.add_argument("--resume", type=Path, help="Partial result.json or its V6 checkpoint directory")
    action.add_argument("--export-latest", type=Path, help="Final Test 10/9 result.json")
    parser.add_argument("--max-steps", type=int, default=10000)
    parser.add_argument("--max-seconds", type=float, default=120.)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--start-policy", choices=PATCH_START_POLICIES, default="reference")
    args = parser.parse_args()
    common = dict(structural_result=args.structural_result, out=args.out, library=args.library,
                  start_policy=args.start_policy)
    if args.export_latest is not None:
        report = export_grid_patch(**common, latest=args.export_latest)
        print(json.dumps({key: report[key] for key in ("kind", "calculatedTgm", "completedPatchTests")}))
    else:
        report = run_grid_patch(**common, previous_report=args.previous_report, resume=args.resume,
                                max_steps=args.max_steps, max_seconds=args.max_seconds, workers=args.workers)
        print(json.dumps({key: report[key] for key in ("kind", "status", "case", "test", "patchSteps")}))
