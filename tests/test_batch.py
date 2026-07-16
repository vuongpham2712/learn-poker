"""Test cho run_batch (chạy tuần tự workers=1 để test nhanh, không cần đa tiến trình)."""

import unittest

from poker.batch import run_batch
from poker.simulate import STREETS


class TestBatch(unittest.TestCase):
    def test_structure_and_counts(self):
        batch = run_batch(num_hands=6, num_players=8, trials=200, seed=1, workers=1)
        self.assertEqual(batch.num_hands, 6)
        # Có đúng 4 street, đúng thứ tự.
        self.assertEqual([s.street for s in batch.stats], [n for n, _ in STREETS])
        for st in batch.stats:
            self.assertEqual(st.n, 6)
            self.assertEqual(len(batch.equities[st.street]), 6)
            # Histogram có 10 ô, tổng count = số ván.
            self.assertEqual(len(st.histogram), 10)
            self.assertEqual(sum(cnt for _, _, cnt in st.histogram), 6)
            self.assertTrue(0.0 <= st.mean <= 1.0)
            self.assertLessEqual(st.minimum, st.maximum)

    def test_reproducible_with_seed(self):
        a = run_batch(num_hands=5, num_players=8, trials=200, seed=42, workers=1)
        b = run_batch(num_hands=5, num_players=8, trials=200, seed=42, workers=1)
        self.assertEqual([s.mean for s in a.stats], [s.mean for s in b.stats])

    def test_preflop_average_near_fair_share(self):
        # Trung bình equity preflop của các tay random xấp xỉ 1/num_players.
        batch = run_batch(num_hands=40, num_players=8, trials=500, seed=7, workers=1)
        preflop = batch.stats[0]
        self.assertAlmostEqual(preflop.mean, 1 / 8, delta=0.04)


if __name__ == "__main__":
    unittest.main()
