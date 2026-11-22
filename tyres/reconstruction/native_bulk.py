"""Hash-bound optional C acceleration of the existing ordered hex force kernel."""
import ctypes,hashlib,json,math
from collections import OrderedDict
from pathlib import Path
from .qsa_bulk import _vectors,TetraRecord

class NativeHexForce:
    def __init__(self,path,*,cache_limit=32768):
        path=Path(path).resolve();report=json.loads(path.with_suffix('.build.json').read_text())
        if hashlib.sha256(path.read_bytes()).hexdigest()!=report['output_sha256']:raise ValueError('Bulk DLL hash mismatch')
        source=Path(__file__).resolve().parents[1]/'tools/native/rf2_bulk.c'
        if hashlib.sha256(source.read_bytes()).hexdigest()!=report['source_sha256']:
            raise ValueError('Bulk build source differs from shipped kernel source; rebuild required')
        if type(cache_limit) is not int or cache_limit<1:raise ValueError('Positive cache limit required')
        self.library=ctypes.CDLL(str(path));self.function=self.library.rf2_hex_force
        pointer=ctypes.POINTER(ctypes.c_double)
        self.function.argtypes=[pointer,pointer,ctypes.c_double,pointer,pointer,pointer];self.function.restype=ctypes.c_int
        self.build_report=report;self.cache=OrderedDict();self.cache_limit=cache_limit
    def __call__(self,positions,reference_positions,thermal_scale,tetra_records,initial_forces=None):
        p=_vectors(positions,8);old=_vectors(initial_forces,8) if initial_forces is not None else ((0.,0.,0.),)*8
        if not math.isfinite(thermal_scale):raise ValueError('Finite thermal scale required')
        # Cache only immutable source/record containers, retain strong refs to
        # prevent id reuse. Mutable inputs are always packed and validated anew.
        cacheable=(type(reference_positions) is tuple and all(type(row) is tuple for row in reference_positions)
            and type(tetra_records) is tuple and all(type(r) is TetraRecord and type(r.rotation) is tuple
                and type(r.gradients) is tuple and all(type(g) is tuple for g in r.gradients) for r in tetra_records))
        key=(id(reference_positions),id(tetra_records))
        entry=self.cache.get(key) if cacheable else None
        if entry is None:
            ref=_vectors(reference_positions,8)
            if len(tetra_records)!=10:raise ValueError('Ten records required')
            flat=[]
            for record in tetra_records:
                if len(record.rotation)!=9 or len(record.gradients)!=4 or any(len(g)!=3 for g in record.gradients):raise ValueError('Invalid record layout')
                flat.extend((*record.rotation,*(x for row in record.gradients for x in row),record.lambda_scaled,record.mu_scaled))
            if not all(map(math.isfinite,flat)):raise ValueError('Nonfinite record')
            entry=(reference_positions,tetra_records,(ctypes.c_double*24)(*(x for row in ref for x in row)),(ctypes.c_double*230)(*flat))
            if cacheable:
                self.cache[key]=entry
                if len(self.cache)>self.cache_limit:self.cache.popitem(last=False)
        elif cacheable:self.cache.move_to_end(key)
        a=(ctypes.c_double*24)(*(x for row in p for x in row));b=(ctypes.c_double*24)(*(x for row in old for x in row));out=(ctypes.c_double*24)()
        if self.function(a,entry[2],thermal_scale,entry[3],b,out):raise ValueError('Nonfinite compiled hex-force result')
        return tuple(tuple(out[3*i+c] for c in range(3)) for i in range(8))
