"""Recognize published tyreBuild revisions with the same stored state format."""

import hashlib
from itertools import product
import json
from pathlib import Path


_PRE_GENERIC_STRUCTURE = {
    'backendSha256': {
        '8518463077fe891008505eecd68356c548acd2e27bb196aadd9ef606fe1f8f6f',
        '4b329a093f6b2394e4217639c3dc958c7f328345e3e591f5cbca81bf9c26856b',
    },
    'checkpointImplementationSha256': {
        'a854ce4fb4e4362e2efa2ca2f4d9381cf92dbac89d6d2bc3c3973421ddcb4945',
        '476955c42e7fcc4fa116422ab63251813ca64bd72e60b1c09771ba8fbcf24828',
    },
}
_PRE_GENERIC_SINGLETON_PATCH = {
    'tyre_build_patch_start.py': {
        '8d243def7aa19ce517168e7f65c752cad6e05d45ce940bfcb53116587f49d11e',
        '1f91002f992a83736d938840d959f9cf653b98f4c3417cbd0cc3eaca8fc383a6',
    },
    'tyre_build_patch_warm.py': {
        '8a221791d36381c57b72b6f2d2bd978053c97c03a28555520419b0b19c5b6495',
        'a4648dcd68f3c5e72d6a5682460015f66f801f6b96a7412e98ddbdcc427d3578',
    },
}
_PREVIOUS_PHYSICS_SOURCES = {
    'tyres/reconstruction/qsa_source_init.py': {
        '5fa2843f297dd731dfa06826a826e81a7df33d9723006c95bd7a7578ec7c670d',
        'a231d8cc1c1802e94e7e9ac81ee881a0bfe05556ea1b2994a67454e52b1022cf',
    },
    'tyres/reconstruction/qsa_lookup_profile_direction.py': {
        '582ffd6e786896afe1de46a8b89ad063c09ca207721d519bd9ec0b4256217d4e',
        'b5b492c28d2107520e01ba23832ca2b1e11c40711b75aa70d992cfe97087148f',
    },
    'tyres/reconstruction/qsa_fast_backend.py': {
        '552ba613f732d27552e9e01a1bd0e8768c1e6ef1a8915daf91b4c7abe8371bed',
        '5766908ec919bcc00eb6827984f521019cb398c95eae601e3e211acefbc68cb3',
    },
    'tyres/tools/native/rf2_qsa_fast.c': {
        '558a59d63ff1157a13e3205178a1110a9680b839d97a76ec64005f4b5de68a3d',
        'f583d389e13855cda3381a6a30ae14fc1a8ddc081af026226170ef5f38f98737',
        '02a8eaa0cfaceb74fa7bdc21543ab38c13bae4c76f5a5e40bcd71bb2dd3e42f4',
        'b7d5124705e703875672fe239d557bcee1d7e901b96c0217e60de6c36935631b',
        'e7b47de58bd3b73ed7bf4a70e691bca78a45a897629b30ba677f686629b9b1fc',
        'f7eba3a7bef736fc6ffcfa73edaba43790dfdc1dc5cda84324b6c927ff882352',
    },
    'tyres/tools/native/rf2_qsa_stages.c': {
        '6671e5e9a1109c89168ba45c007f1694ba0ff8c019dbc10c2d9a2556c4685389',
        '77f668c52a41cf29dad0d91ca2dc46a372eafb346231e015a242ca2ec2eef2c8',
    },
}
_PREVIOUS_ENGINE_ADAPTERS = {
    'axisymmetricAdapter': {
        'f49b6c5282d8042279ba13f3de1b0f65b078ddd2294d0e27b49d628d0c556fb9',
        'fc1a4a13e296caafdb74090bcec217b008a5c10f616b5d0cabe95caeec6cfe27',
    },
    'fullStructuralAdapter': {
        'c821358825916e586f40f9db024e7f7dfbea5ab055eb2b183ef4c2f5fcd03d5f',
        '8d22e78333413252598fb27fb71d8cb69291b869ad53b0661d148014099c99e8',
    },
}
_PREVIOUS_PREPARATION_LOADER = {
    'loaderSha256': {
        '467384810accaab1a6190a7c6f5238a6c2437d96da155701c8df46ad0f583f26',
        'b4d6b0ea727662566bfe59888dee61c1f02bbefafed67568510695508d7717cb',
    },
}


def matches_structure_provenance(actual, expected):
    if not isinstance(actual, dict):
        return False
    physics = actual.get('physics')
    expected_physics = expected['physics']
    if not isinstance(physics, dict) or not _matches_fingerprints(
            physics.get('source_files'), expected_physics['source_files'], _PREVIOUS_PHYSICS_SOURCES):
        return False
    if physics != {**expected_physics, 'source_files': physics['source_files']}:
        return False
    previous = {**expected, 'physics': physics}
    for engine, hashes in _PREVIOUS_ENGINE_ADAPTERS.items():
        adapter = actual.get(engine)
        if not _matches_fingerprints(adapter, expected[engine], {'adapterSha256': hashes}):
            return False
        previous[engine] = adapter
    return _matches_fingerprints(actual, previous, _PRE_GENERIC_STRUCTURE)


def matches_legacy_physics_digest(physics, expected_sha):
    """Compare schema-one evidence using the known earlier source revisions."""
    sources = physics['source_files']
    changes = {name: {sources[name], *hashes} for name, hashes in _PREVIOUS_PHYSICS_SOURCES.items()
               if name in sources}
    revisions = ({**sources, **dict(zip(changes, selected, strict=True))}
                 for selected in product(*changes.values()))
    return any(hashlib.sha256(json.dumps({**physics, 'source_files': entries}, sort_keys=True,
                        separators=(',', ':')).encode()).hexdigest() == expected_sha for entries in revisions)


def matches_source_preparation(actual, expected):
    return _matches_fingerprints(actual, expected, _PREVIOUS_PREPARATION_LOADER)


def matches_singleton_patch_sources(actual, expected):
    return _matches_fingerprints(actual, expected, _PRE_GENERIC_SINGLETON_PATCH)


def _matches_fingerprints(actual, expected, previous):
    if actual == expected:
        return True
    if not isinstance(actual, dict) or not isinstance(expected, dict) or actual.keys() != expected.keys():
        return False
    return all(value == expected[key] or
               (isinstance(value, str) and value in previous.get(key, ()))
               for key, value in actual.items())


def singleton_patch_checkpoint_provenance(folder, expected):
    """Keep the exact manifest identity when restoring an older V6 checkpoint."""
    manifest = json.loads((Path(folder) / 'manifest.json').read_bytes())
    actual = manifest.get('provenance')
    if actual == expected:
        return expected
    if (not isinstance(actual, dict) or
            not matches_singleton_patch_sources(actual.get('source_files'), expected['source_files']) or
            actual != {**expected, 'source_files': actual['source_files']}):
        raise ValueError('Patch contact provenance mismatch')
    return actual
