import csv
import json
from pathlib import Path
import tempfile
import unittest
from analyze_rf2_lateral_velocity import analyze, CHANNELS


class LateralTests(unittest.TestCase):
    def test_mapping_symmetry_and_mismatch_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);prefix=root/'prefix.csv';source=root/'source.csv';manifest=root/'manifest.json'
            fields=list(CHANNELS.values())+['Goal Load (N)','Long Vel (m/s)','Lat Vel (m/s)','Realtime Test Index','Bristle Sliding Power (W)']
            zero={key:'0' for key in fields}
            def write(path,rows):
                with path.open('w',newline='') as handle:
                    writer=csv.DictWriter(handle,fields);writer.writeheader();writer.writerows(rows)
            before=[dict(zero) for _ in range(12)];write(prefix,before)
            tail=[];cases=[]
            for i,vy in enumerate(range(-3,4)):
                row=dict(zero);row.update({'Goal Load (N)':'3725','Long Vel (m/s)':'20','Lat Vel (m/s)':str(vy),
                    'Vertical Force (N)':'3725','Lat Force (N)':str(vy*100),'Aligning Torque (Nm)':str(vy*10),'Realtime Test Index':f'{i}.8863300700','Bristle Sliding Power (W)':str(vy*vy)})
                tail.append(row);cases.append({'ordinal':i,'lat_vel_ms':vy,'inputs':{'Load':'3725','LongVel':'20','LatVel':str(vy)}})
            write(source,before+tail);manifest.write_text(json.dumps({'cases':cases}))
            result=analyze(source,prefix,manifest)
            self.assertEqual(result['observations'][0]['source_row_ordinal'],12)
            self.assertEqual(result['observations'][0]['test_index_raw'],'0.8863300700')
            self.assertEqual(result['symmetry'][0]['channels']['fy_n']['signed_residual'],0)
            self.assertEqual(result['observations'][0]['thermal_export_channels']['Bristle Sliding Power (W)'],9)
            tail[0]['Lat Vel (m/s)']='-2.5';write(source,before+tail)
            with self.assertRaisesRegex(ValueError,'LatVel'):analyze(source,prefix,manifest)
            write(source,before[:-1]+tail)
            with self.assertRaises(ValueError):analyze(source,prefix,manifest)


if __name__=='__main__':unittest.main()
