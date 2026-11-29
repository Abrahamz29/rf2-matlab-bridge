import unittest
from .runtime_collision_buckets import segment_row_buckets


class CollisionBucketTests(unittest.TestCase):
    def test_native_order_and_inclusive_upper_boundary(self):
        segments=((0.,0.,.2,0.,0.,1.),(0.,0.,.5,0.,0.,2.4))
        self.assertEqual(segment_row_buckets(segments,(1,0),row_origin_z=0.,inverse_spacing=1.),
                         ((1,0),(1,0),(1,),(),(),()))

    def test_negative_fraction_truncates_toward_zero(self):
        # A negative end coordinate in(-1,0) still truncates to row0 natively.
        self.assertEqual(segment_row_buckets(((0.,0.,-.8,0.,0.,-.2),),(0,),row_origin_z=0.,inverse_spacing=1.)[0],(0,))

    def test_reverse_segment_same_bins_and_upper_clamp(self):
        segments=((0.,0.,9.,0.,0.,4.5),(0.,0.,4.5,0.,0.,9.))
        b=segment_row_buckets(segments,(0,1),row_origin_z=0.,inverse_spacing=1.)
        self.assertEqual(b,((),(),(),(),(0,1),(0,1)))

    def test_no_overlap_and_invalid_conversion(self):
        self.assertEqual(segment_row_buckets(((0.,0.,6.,0.,0.,7.),),(0,),row_origin_z=0.,inverse_spacing=1.),((),)*6)
        with self.assertRaises(ValueError):segment_row_buckets(((0.,0.,1e100,0.,0.,1e100),),(0,),row_origin_z=0.,inverse_spacing=1.)


if __name__=='__main__':unittest.main()
