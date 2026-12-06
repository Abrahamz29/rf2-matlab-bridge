"""Recognize published tyreBuild revisions with the same stored state format."""

import hashlib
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
_PRE_GENERIC_PROFILE_SOURCE = 'tyres/reconstruction/qsa_lookup_profile_direction.py'
_PRE_GENERIC_PROFILE = {
    _PRE_GENERIC_PROFILE_SOURCE: {
        '582ffd6e786896afe1de46a8b89ad063c09ca207721d519bd9ec0b4256217d4e',
        'b5b492c28d2107520e01ba23832ca2b1e11c40711b75aa70d992cfe97087148f',
    },
}


def matches_structure_provenance(actual, expected):
    if not isinstance(actual, dict):
        return False
    physics = actual.get('physics')
    expected_physics = expected['physics']
    if not isinstance(physics, dict) or not _matches_fingerprints(
            physics.get('source_files'), expected_physics['source_files'], _PRE_GENERIC_PROFILE):
        return False
    if physics != {**expected_physics, 'source_files': physics['source_files']}:
        return False
    return _matches_fingerprints(actual, {**expected, 'physics': physics}, _PRE_GENERIC_STRUCTURE)


def matches_legacy_physics_digest(physics, expected_sha):
    """The outer-layer index is unchanged for the original two-layer mesh."""
    sources = physics['source_files']
    revisions = (sources, *({**sources, _PRE_GENERIC_PROFILE_SOURCE: revision}
                            for revision in _PRE_GENERIC_PROFILE[_PRE_GENERIC_PROFILE_SOURCE]))
    return any(hashlib.sha256(json.dumps({**physics, 'source_files': entries}, sort_keys=True,
                        separators=(',', ':')).encode()).hexdigest() == expected_sha for entries in revisions)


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
