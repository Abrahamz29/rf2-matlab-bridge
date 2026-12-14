"""Verify QSA sources as a complete current or released inventory."""
import hashlib


# The pre-sector-worker release. These are the exact on-disk sources of the
# verified regular core and standalone QSA kernels. A loader requests only
# its compiled dependencies. Every dependency must belong to the same set.
_PREVIOUS = {
    "rf2_qsa_fast.c": "f7eba3a7bef736fc6ffcfa73edaba43790dfdc1dc5cda84324b6c927ff882352",
    "rf2_qsa_stages.c": "77f668c52a41cf29dad0d91ca2dc46a372eafb346231e015a242ca2ec2eef2c8",
    "rf2_bulk_windows_workers.h": "7398aee2e62200702a6ec25e5cf2365bf304dbff0975b98294a237b0fea70e9f",
    "rf2_bulk_batch.c": "c3bfb6da70e6687c8e828871695533aa2df8ca612b30d0078173a3321b550f7d",
    "rf2_bulk.c": "a94da8f824fd1afac3a8390fde45ebfc5fae2d445a7e1f567cb5e99a81d8f987",
    "rf2_qsa_fast_block_v3.c": "c1fcde7c7939db9ab20af316f7f2a6cbace46229dc536a721a06ad1a76405a78",
    "rf2_qsa_fast_block_v4.c": "78cafb631efd29c78cfe56d8e83e25a3b7255db06406b9b231b93fc280af7b38",
    "rf2_qsa_patch_workspace.c": "8360d121c7ef31856545ec9a647bf7e04a7da7bf7ff05d1c55ffcecdb1889109",
    "rf2_qsa_patch_workspace.h": "18dce868fc605c46aef4cdf7faecea1c2175b5dd81a2449b63a1902b95897735",
    "rf2_qsa_structural_schedule.c": "331578e55fdc91d3cd7557f91895eb88be737d16832e1a849120c987cd3af323",
    "rf2_qsa_structural_schedule.h": "5b4d04fa0361bb31d01f4cdbceee2d41c2dd1b8f8aca4459a59045ba2e8eafa9",
    "rf2_qsa_axisymmetric.c": "d327aa4684d73b800524fa616756ee5e0cc71c9258677e6ab2b94f319b0c6591",
    "rf2_qsa_axisymmetric.h": "75a4e2800edc96181a4435a1033c49a9d48bd17da2e83e914c0b96560cd43608",
    "rf2_qsa_patch_static.c": "1c23cc7f19d4de584d611e72cab3aa6193a2aefe2ced3f1ddec672c24b7b9dd0",
}

# The complete 3e3534b release inventory. The force passes and the worker
# context changed together; never combine either with an earlier revision.
_BEFORE_FORCE_SECTORS = {
    **_PREVIOUS,
    "rf2_qsa_fast.c": "02a8eaa0cfaceb74fa7bdc21543ab38c13bae4c76f5a5e40bcd71bb2dd3e42f4",
    "rf2_qsa_stages.c": "1f36245ece29a08ca6f582f469601b2583b19ce6f12cfcfa7cdb0a45633bf7ce",
    "rf2_bulk_windows_workers.h": "65bbb65f8f98e1ccc7012eba63a0edf910afe0631ece242ac168700f3c8bc54a",
    "rf2_qsa_axisymmetric.c": "d7b92e7a450106490810173220e8f84083c18f55424898d5aa96de4ac2aa79c4",
}


# The last sector-worker release before parallel node integration. Keep
# the entire source set together when verifying its DLLs and archives.
_BEFORE_PARALLEL_RELAX = {
    **_BEFORE_FORCE_SECTORS,
    "rf2_qsa_fast.c": "558a59d63ff1157a13e3205178a1110a9680b839d97a76ec64005f4b5de68a3d",
    "rf2_bulk_windows_workers.h": "29702b72fb187dcb5d1efe5ab6c5b1fff4772b915d062ca53705010d327dd613",
    "rf2_qsa_patch_workspace.c": "cc52b992c42741d7c54ffba6c4b152edab8343da1acc9fca60eeec988805fb20",
}


_BEFORE_WORKER_SCALING = {
    **_BEFORE_PARALLEL_RELAX,
    "rf2_qsa_fast.c": "acba9c779e8d26683d6cbfd2386b3f38fd8a31c59a398c22c4b485226d911f40",
    "rf2_qsa_patch_workspace.c": "d1e96ea36399cef9a58bf38654bcb8ce1efd4b7f448c94c2caeb7fd1a50eb170",
    "rf2_bulk_windows_workers.h": "aadee99759f3ac913fd5a28f975f97cb2e1bb9c29e7ccf3af003f54d271f49f0",
    "rf2_qsa_patch_static_pool.c": "2747d0929c3c1055ba4e58515c8d6a3f539300cfd2f7b68b91af8aafbf3ff92d",
}


def matches_native_sources(recorded, source_dir, names):
    """Caller still verifies the actual DLL hash and any manifest key-set contract."""
    if not isinstance(recorded, dict):
        return False
    expected = {name: hashlib.sha256((source_dir / name).read_bytes()).hexdigest() for name in names}
    actual = {name: recorded.get(name) for name in expected}
    if expected == actual:
        return True
    return bool(actual) and any(
        all(name in inventory and value == inventory[name] for name, value in actual.items())
        for inventory in (_BEFORE_WORKER_SCALING, _BEFORE_PARALLEL_RELAX, _BEFORE_FORCE_SECTORS, _PREVIOUS)
    )
