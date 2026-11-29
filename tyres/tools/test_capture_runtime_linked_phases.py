import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture_runtime_linked_phases import RANGES,validate_payload,validate_directory,atomic_json,force_phase_extension


class LinkedCaptureTests(unittest.TestCase):
    def test_force_extension_reuses_bounded_reader_without_another_hook(self):
        source=force_phase_extension()
        self.assertIn('504*0x108',source)
        self.assertIn("kind:'force_snapshot'",source)
        self.assertIn('thread:owner,boundary_sequence:serial-1',source)
        self.assertNotIn('Interceptor.attach',source)
    def payload(self,sequence=0,phase='caller',edge='enter'):
        offset=0;rows=[]
        for address,size in RANGES:
            rows.append(dict(address=hex(0x10000+address),size=size,offset=offset));offset+=size
        return dict(kind='barrier',sequence=sequence,phase=phase,edge=edge,runtime='0x10000',thread=1,
                    total_bytes=offset,ranges=rows),bytes(offset)

    def test_named_ranges_exact(self):
        m,raw=self.payload();self.assertEqual(len(validate_payload(m,raw,'0x10000',0)),64)
        m['ranges'][0]['address']='0x10000'
        with self.assertRaises(ValueError):validate_payload(m,raw,'0x10000',0)

    def test_short_raw_rejected(self):
        m,raw=self.payload()
        with self.assertRaises(ValueError):validate_payload(m,raw[:-1],'0x10000',0)

    def test_completed_sequence(self):
        events=[('caller','enter')]
        for phase in ('collision','sector','contacts','gas','coupling','frame'):
            events.extend(((phase,'enter'),(phase,'leave')))
        events.append(('caller','leave'))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for i,(phase,edge) in enumerate(events):
                m,raw=self.payload(i,phase,edge);(p/f'{i:03d}.bin').write_bytes(raw)
                atomic_json(p/f'{i:03d}-ranges.json',m)
            atomic_json(p/'bridge-complete.json',dict(barriers=len(events),runtime='0x10000',thread=1))
            records,thread=validate_directory(p,'0x10000')
            self.assertEqual((len(records),thread),(14,1))
            m=json.loads((p/'003-ranges.json').read_text());m['thread']=2
            (p/'003-ranges.json').write_text(json.dumps(m))
            with self.assertRaises(ValueError):validate_directory(p,'0x10000')

    def test_atomic_fresh_output(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.json';atomic_json(p,dict(ok=True))
            self.assertFalse(p.with_name('x.json.tmp').exists())
            with self.assertRaises(ValueError):atomic_json(p,{})


if __name__=='__main__':unittest.main()
