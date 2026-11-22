import json
from pathlib import Path
import tempfile
import unittest
from analyze_rf2_load_settling import analyze


class SettlingTests(unittest.TestCase):
    def test_prefix_and_pair_mapping(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            header='Realtime Test Index,Goal Load (N),Vertical Force (N),Deflection (m),Dynamic Unloaded Radius (m)\n'
            baseline=root/'baseline.csv'; baseline.write_text(header+'0.7,-1,0,-2,0.3\n')
            source=root/'run.csv'; source.write_text(baseline.read_text()+'0.7,1000,999,0.01,0.3\n1.8,1000,1000,0.011,0.3\n')
            manifest=root/'manifest.json';manifest.write_text(json.dumps({'cases':[{'ordinal':i,'load_n':1000,'duration':duration,'inputs':{'FirstStep':'7200','LastStep':'13200'}} for i,duration in enumerate(['standard','extended'])]}))
            result=analyze(source,baseline,manifest)
            self.assertEqual(result['baseline_prefix_rows'],1)
            self.assertEqual(result['observations'][0]['source_row_ordinal'],1)
            self.assertEqual(result['observations'][1]['test_index_raw'],'1.8')
            self.assertEqual(result['pairs'][0]['fz_extended_minus_standard_n'],1)
            source.write_text(source.read_text().replace('0.7,-1,0','0.7,-1,1'))
            with self.assertRaises(ValueError):analyze(source,baseline,manifest)


if __name__=='__main__':unittest.main()
