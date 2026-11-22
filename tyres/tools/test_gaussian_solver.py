import unittest
from tyres.reconstruction.gaussian_solver import solve_augmented


class GaussianTests(unittest.TestCase):
    def test_asymmetric_six_by_six(self):
        a = [[0,2,0,0,0,1], [5,1,1,0,0,0], [0,3,8,1,0,0],
             [0,0,2,9,1,0], [1,0,0,3,10,1], [0,1,0,0,2,11]]
        x = (1,-2,3,-4,5,-6)
        rows = [row + [sum(v*w for v,w in zip(row,x))] for row in a]
        r = solve_augmented(rows)
        self.assertEqual(r.status, 0)
        self.assertEqual(r.pivot_rows[0], 1)
        for actual, expected in zip(r.solution,x): self.assertAlmostEqual(actual,expected)
        self.assertEqual(rows[0], a[0]+[-10])

    def test_ties_retain_first_and_stale_diagonal(self):
        r = solve_augmented([[2,1,4],[-2,2,2]])
        self.assertEqual(r.pivot_rows,(0,1))
        self.assertEqual(r.solution,(1,2))
        self.assertEqual(r.augmented,((2,.5,1),(-2,3,2)))

    def test_tail_swap_preserves_eliminated_column(self):
        r = solve_augmented([[4,0,0,4],[1,0,1,4],[2,3,0,8]])
        self.assertEqual(r.pivot_rows,(0,2,2))
        self.assertEqual(r.solution,(1,2,3))
        self.assertEqual(r.augmented[1][0],1)
        self.assertEqual(r.augmented[2][0],2)

    def test_singular_exact_and_small_nonzero(self):
        r = solve_augmented([[1,2,3],[2,4,6]])
        self.assertEqual(r.status,-1)
        self.assertIsNone(r.solution)
        self.assertEqual(r.augmented[1][1],0)
        self.assertEqual(solve_augmented([[1e-200,1e-200]]).solution,(1,))

    def test_backsub_sequential_rounding(self):
        r = solve_augmented([[1,1,1,1,1e16],[0,1,0,0,1e16],
                             [0,0,1,0,1],[0,0,0,1,-1e16]])
        self.assertEqual(r.solution[0],1e16)

    def test_empty_and_validation(self):
        self.assertEqual(solve_augmented([]).solution,())
        for rows in ([[1]], [[1,float('nan')]], [[1,float('inf')]]):
            with self.assertRaises(ValueError): solve_augmented(rows)


if __name__ == '__main__': unittest.main()
