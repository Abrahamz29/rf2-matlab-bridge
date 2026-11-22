"""Range integrity checks for the offline captured-code analysis artifact."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from reconstruct_rf2_analysis_pe import main


class AnalysisPeTests(unittest.TestCase):
    def test_exact_range_and_source_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.pe';out=root/'analysis.pe'
            data=bytearray(1024);data[:2]=b'MZ';struct.pack_into('<I',data,60,128)
            data[128:132]=b'PE\0\0';struct.pack_into('<H',data,134,1)
            struct.pack_into('<H',data,148,240);struct.pack_into('<H',data,152,0x20b)
            struct.pack_into('<Q',data,176,0x140000000)
            data[392:400]=b'.text\0\0\0';struct.pack_into('<IIII',data,400,16,4096,16,512)
            source.write_bytes(data);code=bytes(range(16));(root/'loaded-text.bin').write_bytes(code)
            meta={'source':str(source),'source_sha256':hashlib.sha256(data).hexdigest(),
                  'text_sha256':hashlib.sha256(code).hexdigest(),'text_rva':'0x1000',
                  'loaded_image_base':'0x140000000','preferred_image_base':'0x140000000',
                  'text_raw_offset':512,'text_bytes':16}
            (root/'capture.json').write_text(json.dumps(meta))
            with patch('sys.argv',['reconstruct',str(root),'--out',str(out)]):main()
            expected=bytearray(data);expected[512:528]=code
            self.assertEqual(out.read_bytes(),expected)
            self.assertEqual(source.read_bytes(),data)
            with patch('sys.argv',['reconstruct',str(root),'--out',str(out)]):
                with self.assertRaises(FileExistsError):main()
            # A hash-consistent partial capture must not become a purported full .text.
            code=code[:-1];(root/'loaded-text.bin').write_bytes(code)
            meta['text_sha256']=hashlib.sha256(code).hexdigest();meta['text_bytes']=len(code)
            (root/'capture.json').write_text(json.dumps(meta))
            with patch('sys.argv',['reconstruct',str(root),'--out',str(root/'partial.pe')]):
                with self.assertRaisesRegex(ValueError,'complete declared'):main()
            self.assertFalse((root/'partial.pe').exists())


if __name__=='__main__':unittest.main()
