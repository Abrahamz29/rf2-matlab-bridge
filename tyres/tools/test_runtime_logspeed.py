from pathlib import Path
import sys
import math
import struct
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_logspeed import log_speed_coordinate,load_native_table


class LogSpeedTests(unittest.TestCase):
    def call(self,v0,v1=0,**options):
        args=dict(contact_temperature=300,terrain_temperature=300,temperature_mix=.5,
                  reference_temperature=300,shift_numerator=-8.86,shift_denominator=101.5)
        args.update(options)
        return log_speed_coordinate(v0,v1,**args)

    def test_table_identity_and_zero_floor(self):
        self.assertEqual(len(load_native_table()),64)
        result=self.call(0)
        self.assertEqual(result.speed_word,0x00800000)
        self.assertEqual(result.mantissa_word,0x3f800000)
        self.assertEqual(result.exponent,-126)
        self.assertTrue(math.isfinite(result.coordinate))

    def test_all_segment_bit_boundaries(self):
        for segment in range(16):
            word=0x3f800000+segment*0x80000
            value=struct.unpack('<f',struct.pack('<I',word))[0]
            result=self.call(math.sqrt(value))
            self.assertEqual(result.speed_word,word)
            self.assertEqual(result.segment,segment)
            if segment:
                previous=struct.unpack('<f',struct.pack('<I',word-1))[0]
                self.assertEqual(self.call(math.sqrt(previous)).segment,segment-1)

    def test_power_of_two_exponents_and_temperature_shift(self):
        for exponent in (-10,0,10):
            result=self.call(2.**exponent)
            self.assertEqual(result.exponent,2*exponent)
            self.assertEqual(result.segment,0)
        result=self.call(1,contact_temperature=300,terrain_temperature=320,temperature_mix=.25)
        self.assertEqual(result.mixed_temperature,305)
        self.assertEqual(result.shift,(5*-8.86)/(5+101.5))
        self.assertEqual(result.coordinate,result.log_speed+result.shift)
        self.assertEqual(len(result.float32_stages),6)

    def test_exceptional_domain_rejected(self):
        with self.assertRaises(ValueError):self.call(1e300)
        with self.assertRaises(ValueError):self.call(1,shift_denominator=0)


if __name__=='__main__':unittest.main()
