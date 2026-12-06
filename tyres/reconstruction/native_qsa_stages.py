"""Optional hash-bound batch evaluation of reference full-state links/pressure."""
import ctypes,hashlib,json,math
from pathlib import Path
from .qsa_native_inventory import matches_native_sources

class NativeQsaStages:
    def __init__(self,path):
        path=Path(path).resolve();report=json.loads(path.with_suffix('.build.json').read_text())
        if hashlib.sha256(path.read_bytes()).hexdigest()!=report['output_sha256']:raise ValueError('Stage DLL hash mismatch')
        source=Path(__file__).resolve().parents[1]/'tools/native/rf2_qsa_stages.c'
        if not matches_native_sources({source.name: report['source_sha256']}, source.parent, (source.name,)):
            raise ValueError('Stage source mismatch; rebuild required')
        self.library=ctypes.CDLL(str(path));self.build_report=report
        ptr=ctypes.POINTER(ctypes.c_double);integer=ctypes.c_int
        self.link_function=self.library.rf2_link_stage;self.link_function.argtypes=[ptr,ptr,ptr,ptr,integer,integer,integer];self.link_function.restype=integer
        self.pressure_function=self.library.rf2_pressure_stage;self.pressure_function.argtypes=[ptr,ptr,integer,integer,integer,ctypes.c_double,ctypes.c_double];self.pressure_function.restype=integer
    @staticmethod
    def _size(count,layers,sections):
        if any(type(x) is not int for x in (count,layers,sections)) or count<2 or layers<2 or sections<4 or sections%2:
            raise ValueError('Full mesh requires profiles>=2, layers>=2, even sections>=4')
        size=count*layers*sections
        if size>0x7fffffff//3:raise ValueError('Native index range exceeded')
        return size
    @staticmethod
    def _pack(values,size):
        if len(values)!=size or any(len(row)!=3 or not all(map(math.isfinite,row)) for row in values):
            raise ValueError('Matching finite 3-vectors required')
        return (ctypes.c_double*(size*3))(*(x for row in values for x in row))
    @staticmethod
    def _unpack(values,size):
        return [tuple(values[3*i+c] for c in range(3)) for i in range(size)]
    def links(self,positions,velocities,forces,coefficients,*,count,layers,sections):
        size=self._size(count,layers,sections)
        if len(coefficients)!=count or any(len(row)!=4 for row in coefficients):raise ValueError('Four link slots per profile required')
        flat=[]
        names=('rest_length','tension_stiffness','compression_stiffness','tension_fraction','compression_fraction','blend','bypass_transition','damping')
        for node,row in enumerate(coefficients):
            for slot,c in enumerate(row):
                if node==count-1 and slot!=0:flat.extend((0.,)*8);continue
                if c is None:raise ValueError('Missing prepared link coefficient')
                if set(c)-set(names):raise ValueError('Unknown link coefficient')
                defaults=dict(tension_fraction=0.,compression_fraction=0.,blend=.5,bypass_transition=False,damping=0.)
                defaults.update(c)
                try:values=[float(defaults[name]) for name in names]
                except (KeyError,TypeError,ValueError) as exc:raise ValueError('Invalid link coefficients') from exc
                if not all(map(math.isfinite,values)) or values[0]<=0 or min(values[1],values[2],values[7])<0 or values[3]<0 or values[4]>0:
                    raise ValueError('Invalid link coefficient domain')
                values[6]=float(bool(defaults['bypass_transition']));flat.extend(values)
        p=self._pack(positions,size);v=self._pack(velocities,size);f=self._pack(forces,size);q=(ctypes.c_double*len(flat))(*flat)
        if self.link_function(p,v,f,q,count,layers,sections):raise ValueError('Invalid compiled link result/domain')
        return self._unpack(f,size)
    def pressure(self,positions,forces,*,count,layers,sections,inner_pressure,outer_pressure):
        size=self._size(count,layers,sections)
        if not math.isfinite(inner_pressure) or not math.isfinite(outer_pressure):raise ValueError('Finite pressures required')
        p=self._pack(positions,size);f=self._pack(forces,size)
        if self.pressure_function(p,f,count,layers,sections,inner_pressure,outer_pressure):raise ValueError('Nonfinite compiled pressure result')
        return self._unpack(f,size)
