"""Source-order checks for the bounded 98f150 first collision branch."""
import unittest

from tyres.reconstruction.runtime_grid_candidate_schedule import grid_candidate_schedule
from tyres.reconstruction.runtime_grid_row_broadphase import RowQuery


class GridCandidateScheduleTests(unittest.TestCase):
    def fixture(self):
        vertices = tuple((float(c), 0.0, float(r))
                         for r in range(7) for c in range(7))
        pointers = list(range(49))
        # Cell (0,0) uses the alternate NE-SW diagonal.
        pointers[7] = pointers[1]
        buckets = (((3, 1), (), (), (), (), ()),
                   ((), (), (), (), (), (2,)))
        rows = [RowQuery(r, (0., 0., 0.), (1., 0., 1.),
                         (3, 1) if r == 0 else ((2,) if r == 1 else ()),
                         buckets[r] if r < 2 else ((),) * 6)
                for r in range(6)]
        inverse = tuple((i + 17) % 504 for i in range(504))
        return rows, pointers, vertices, inverse

    def test_order_diagonal_and_inverse_mapping(self):
        rows, pointers, vertices, inverse = self.fixture()
        schedule = grid_candidate_schedule(rows, pointers, vertices, inverse)
        self.assertEqual(len(schedule), 6)
        self.assertEqual([(x.row, x.column, x.triangle_index, x.segment_index)
                          for x in schedule],
                         [(0, 0, 0, 3), (0, 0, 0, 1),
                          (0, 0, 1, 3), (0, 0, 1, 1),
                          (1, 5, 0, 2), (1, 5, 1, 2)])
        self.assertEqual(schedule[0].triangle_vertices, (1, 0, 7))
        self.assertEqual(schedule[2].triangle_vertices, (1, 7, 8))
        self.assertEqual(schedule[4].triangle_vertices, (12, 19, 20))
        self.assertTrue(schedule[0].diagonal_sum)
        self.assertFalse(schedule[4].diagonal_sum)
        self.assertEqual(schedule[0].pool_index, inverse[3])
        self.assertEqual(schedule[4].pool_index, inverse[2])

    def test_rejects_mixed_or_invalid_prepared_inputs(self):
        rows, pointers, vertices, inverse = self.fixture()
        rows[1] = RowQuery(0, rows[1].low, rows[1].high,
                           rows[1].segment_indices, rows[1].buckets)
        with self.assertRaisesRegex(ValueError, "Row-query order"):
            grid_candidate_schedule(rows, pointers, vertices, inverse)
        rows[1] = RowQuery(1, rows[1].low, rows[1].high, (),
                           ((), (), (), (), (), (504,)))
        with self.assertRaisesRegex(ValueError, "Segment index"):
            grid_candidate_schedule(rows, pointers, vertices, inverse)
        rows[1] = RowQuery(1, rows[1].low, rows[1].high, (2,),
                           ((), (), (), (), (), (3,)))
        with self.assertRaisesRegex(ValueError, "unreturned"):
            grid_candidate_schedule(rows, pointers, vertices, inverse)


if __name__ == "__main__":
    unittest.main()
