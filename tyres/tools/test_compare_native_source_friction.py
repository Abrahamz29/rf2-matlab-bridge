import json
from pathlib import Path
import tempfile
import unittest
from tyres.tools.compare_native_source_friction import compare

SOURCE=Path(__file__).resolve().parents[1]/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'


class CompareAdmissionTests(unittest.TestCase):
    def test_identity_and_idle_gates_before_field_access(self):
        with tempfile.TemporaryDirectory() as folder:
            capture=Path(folder)/'snapshot.json'
            capture.write_text(json.dumps({'tgm_sha256':'wrong'}))
            with self.assertRaisesRegex(ValueError,'identity'):compare(SOURCE,capture)
            import hashlib
            capture.write_text(json.dumps({'tgm_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(), 'ui_flags':{'run_physics':True}}))
            with self.assertRaisesRegex(ValueError,'Idle'):compare(SOURCE,capture)


if __name__=='__main__':unittest.main()
