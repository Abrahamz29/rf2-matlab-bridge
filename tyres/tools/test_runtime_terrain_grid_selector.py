from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reconstruction"))
from runtime_terrain_grid_selector import select_grid_cell


class GridSelectorTests(unittest.TestCase):
    def setUp(self):
        self.pointers = list(range(1, 50))
        self.vertices = [(float(i % 7), 100.0 + i, float(i // 7)) for i in range(49)]

    def test_difference_branch_and_triangle_order_at_every_cell(self):
        for row in range(6):
            for column in range(6):
                j = row * 7 + column
                with self.subTest(row=row, column=column):
                    selected = select_grid_cell(row, column, self.pointers, self.vertices)
                    self.assertFalse(selected.diagonal_sum)
                    self.assertEqual(selected.diagonal_threshold, float(column - row))
                    self.assertEqual(selected.triangles, ((j, j + 7, j + 8), (j, j + 8, j + 1)))

    def test_equal_pointer_sum_branch_uses_right_top_corner(self):
        j = 2 * 7 + 3
        self.pointers[j + 7] = self.pointers[j + 1]
        selected = select_grid_cell(2, 3, self.pointers, self.vertices)
        self.assertTrue(selected.diagonal_sum)
        self.assertEqual(selected.diagonal_threshold, 6.0)  # vertex j+1: X=4, Z=2
        self.assertEqual(selected.triangles, ((j + 1, j, j + 7), (j + 1, j + 7, j + 8)))
        self.assertTrue(selected.contains_diagonal_side(3.0, 3.0, 0))
        self.assertTrue(selected.contains_diagonal_side(3.0, 3.0, 1))
        self.assertFalse(selected.contains_diagonal_side(4.0, 3.0, 0))
        self.assertFalse(selected.contains_diagonal_side(2.0, 3.0, 1))

    def test_difference_branch_inclusive_and_reversed(self):
        selected = select_grid_cell(2, 3, self.pointers, self.vertices)
        self.assertEqual(selected.diagonal_threshold, 1.0)
        for triangle in (0, 1):
            self.assertTrue(selected.contains_diagonal_side(3.0, 2.0, triangle))
        self.assertTrue(selected.contains_diagonal_side(4.0, 2.0, 0))
        self.assertFalse(selected.contains_diagonal_side(4.0, 2.0, 1))
        self.assertFalse(selected.contains_diagonal_side(2.0, 2.0, 0))
        self.assertTrue(selected.contains_diagonal_side(2.0, 2.0, 1))

    def test_opaque_null_pointers_compare_equal(self):
        self.pointers[1] = self.pointers[7] = 0
        self.assertTrue(select_grid_cell(0, 0, self.pointers, self.vertices).diagonal_sum)

    def test_bounds_and_nonfinite_coordinates(self):
        with self.assertRaises(ValueError):
            select_grid_cell(6, 0, self.pointers, self.vertices)
        with self.assertRaises(ValueError):
            select_grid_cell(0, 0, self.pointers[:-1], self.vertices)
        self.vertices[0] = (float("nan"), 0.0, 0.0)
        with self.assertRaises(ValueError):
            select_grid_cell(0, 0, self.pointers, self.vertices)


if __name__ == "__main__":
    unittest.main()
