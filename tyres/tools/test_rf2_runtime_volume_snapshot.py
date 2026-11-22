import struct
import unittest
from rf2_runtime_volume_snapshot import read_runtime_volume_lookup


class Memory:
    def __init__(self):
        self.runtime=0x10000;self.data={};self.calls=[]
        self.put(self.runtime+0x11a8,struct.pack('<I',7))
        self.put(self.runtime+0x11b0,struct.pack('<Q',0x50000))
        for i,offset in enumerate((0x1130,0x1158,0x1180)):
            begin=0x20000+i*0x1000;count=(3,4,5)[i]
            self.put(self.runtime+offset,struct.pack('<3Q4f',begin,begin+count*16,begin+count*16,1.,-100.,1.,100.))
            self.put(begin,b''.join(struct.pack('<2d',float(j),1. if j<count-1 else 0.) for j in range(count)))
        self.put(0x50000,struct.pack('<3120f',*(float(i) for i in range(3120))))
    def put(self,address,data):
        for i,b in enumerate(data):self.data[address+i]=b
    def read(self,address,size,label):
        self.calls.append((address,size,label))
        return bytes(self.data[address+i] for i in range(size))


class VolumeReaderTests(unittest.TestCase):
    def test_full60x52_and_revalidation(self):
        mem=Memory();r=read_runtime_volume_lookup(mem.read,mem.runtime)
        self.assertEqual((r['condition_count'],r['node_count'],r['stride_bytes']),(60,7,208))
        self.assertEqual(len(r['table']),60);self.assertEqual(r['table'][-1][-1],3119.)
        self.assertEqual([len(a['records']) for a in r['axes']],[3,4,5])
        self.assertEqual(sum(address==0x50000 for address,_,_ in mem.calls),2)

    def test_reject_count_before_following_pointer(self):
        mem=Memory();mem.put(mem.runtime+0x11a8,struct.pack('<I',8))
        with self.assertRaises(ValueError):read_runtime_volume_lookup(mem.read,mem.runtime)
        self.assertEqual(len(mem.calls),1)

    def test_reject_capacity_overflow(self):
        mem=Memory();mem.put(mem.runtime+0x1130+16,struct.pack('<Q',0x20000+4097*16))
        with self.assertRaises(ValueError):read_runtime_volume_lookup(mem.read,mem.runtime)
        self.assertFalse(any(address==0x20000 for address,_,_ in mem.calls))

    def test_short_read(self):
        mem=Memory()
        with self.assertRaises(ValueError):read_runtime_volume_lookup(lambda a,s,l:mem.read(a,s,l)[:-1],mem.runtime)

    def test_nonfinite_axis_and_table(self):
        for address in (0x20000,0x50000):
            mem=Memory();mem.put(address,struct.pack('<d' if address==0x20000 else '<f',float('nan')))
            with self.assertRaises(ValueError):read_runtime_volume_lookup(mem.read,mem.runtime)

    def test_pointer_mutation_rejected(self):
        mem=Memory()
        def read(a,s,l):
            if l=='volume pointer revalidation':return struct.pack('<Q',0x60000)
            return mem.read(a,s,l)
        with self.assertRaises(RuntimeError):read_runtime_volume_lookup(read,mem.runtime)

    def test_payload_mutation_rejected(self):
        mem=Memory()
        def read(a,s,l):
            raw=mem.read(a,s,l)
            return bytes([raw[0]^1])+raw[1:] if l=='volume table revalidation' else raw
        with self.assertRaises(RuntimeError):read_runtime_volume_lookup(read,mem.runtime)


if __name__=='__main__':unittest.main()
