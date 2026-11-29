from pathlib import Path
import struct
import unittest
from tgm_container_writer import encoded_lines,lookup_section,patch_section,PatchCase
from tgm_container_schema import native_bytes,checksum,patch_checksum
from tgm_lookup_extract import parse_sections,decode_lookup_v2,decode_star85,split_assignment


class WriterTests(unittest.TestCase):
    def test_word_order_and_wrapping(self):
        payload=struct.pack('<26I',*range(26))
        lines=encoded_lines('P',payload)
        self.assertEqual([len(line)-2 for line in lines],[125,5])
        self.assertEqual(lines[0][:7],'P=*****')
        self.assertEqual(native_bytes(decode_star85(''.join(line[2:] for line in lines))),payload)

    def test_lookup_roundtrip(self):
        payload=struct.pack('<64d',*range(64))
        text=lookup_section(payload,nodes=2,axis_counts=(1,1,2))
        parsed=decode_lookup_v2(parse_sections(text)['LookupV2'])
        self.assertEqual(native_bytes(parsed['payload']),payload)
        self.assertEqual(parsed['checksum'],checksum(payload))
        with self.assertRaises(ValueError):lookup_section(payload,nodes=3,axis_counts=(1,1,2))

    def test_patch_order_and_guards(self):
        r=bytes(128);d=bytes(2*12*7*4)
        text=patch_section([PatchCase('PFZ',r,d),PatchCase('MID',r,d)],nodes=2,deflection_step=.001)
        self.assertLess(text.index('MID:'),text.index('PFZ:'))
        self.assertIn(f'C=({patch_checksum(r)},{patch_checksum(d)})',text)
        with self.assertRaises(ValueError):patch_section([PatchCase('MID',r,d[:-4])],nodes=2,deflection_step=.001)

    def test_current_modmode_thirteen_sample_patch_roundtrip(self):
        r=bytes(128)
        d=struct.pack('<'+str(2*12*13)+'f',*(float(i) for i in range(2*12*13)))
        text=patch_section([PatchCase('MID',r,d)],nodes=2,deflection_step=.001)
        section=parse_sections(text)['PatchV1']
        self.assertIn('Version=1.103',section)
        encoded=''.join(value for line in section for key,value in [split_assignment(line)] if key=='D')
        self.assertEqual(native_bytes(decode_star85(encoded)),d)
        self.assertIn(f'C=({patch_checksum(r)},{patch_checksum(d)})',text)

    def test_real_r1_lookup_native_payload(self):
        path=Path(__file__).resolve().parents[1]/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
        if not path.exists():self.skipTest('Local R1 not available')
        sections=parse_sections(path.read_text())
        original=decode_lookup_v2(sections['LookupV2'])
        output=lookup_section(native_bytes(original['payload']),nodes=69,axis_counts=(5,3,4))
        rebuilt=decode_lookup_v2(parse_sections(output)['LookupV2'])
        self.assertEqual(rebuilt['payload'],original['payload'])
        self.assertEqual(rebuilt['checksum'],original['checksum'])
        cases=[];current=None;streams={}
        for line in sections['PatchV1']:
            if line.strip().endswith(':') and '=' not in line:
                current=line.strip()[:-1];streams[current]={'R':'','D':''}
            elif current:
                key,value=split_assignment(line)
                if key in ('R','D'):streams[current][key]+=value
        cases=[PatchCase(name,*(native_bytes(decode_star85(s[key])) for key in ('R','D'))) for name,s in streams.items()]
        rebuilt=patch_section(cases,nodes=69,deflection_step=.0027637505405607695)
        original_chunks=[line for line in sections['PatchV1'] if line.startswith(('R=','D=','C='))]
        self.assertEqual([line for line in rebuilt.splitlines() if line.startswith(('R=','D=','C='))],original_chunks)


if __name__=='__main__':unittest.main()
