import math,struct,unittest
from tyres.tools.rf2_automatic_history_snapshot import read_automatic_history,FIELDS
class HistoryReaderTests(unittest.TestCase):
    def test_only_named_fields_bounded_and_typed(self):
        base=0x140000000;controller=0x20000000;calls=[]
        memory={base+rva:struct.pack(fmt,value) for (name,rva,fmt),value in zip(FIELDS,(1.25,2.5,3.75,4,5))}
        memory[controller+0x169c]=struct.pack('<I',8)
        def read(address,size,label):calls.append((address,size));return memory[address]
        result=read_automatic_history(read,module_base=base,image_size=0x5000000,controller=controller)
        self.assertEqual(len(calls),6);self.assertEqual(sum(x[1] for x in calls),36)
        self.assertEqual(result['adaptive_history']['counter'],4);self.assertEqual(result['display_counter'],8)
        self.assertIn('unknown',result['rounding_policy'])
        with self.assertRaises(ValueError):read_automatic_history(read,module_base=base,image_size=0x1000,controller=controller)
    def test_partial_and_nonfinite_rejected(self):
        with self.assertRaises(ValueError):read_automatic_history(lambda *args:b'',module_base=0x140000000,image_size=0x5000000,controller=0x20000000)
        with self.assertRaises(ValueError):read_automatic_history(lambda a,n,l:struct.pack('<d',math.nan),module_base=0x140000000,image_size=0x5000000,controller=0x20000000)
if __name__=='__main__':unittest.main()
