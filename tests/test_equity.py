"""Test cho equity Monte Carlo.

Dùng seed cố định + biên độ sai số để test ổn định (không flaky).
Các con số tham chiếu là kết quả đã biết của poker.
"""

import unittest

from poker.card import parse_cards
from poker.equity import equity


class TestEquity(unittest.TestCase):
    def test_sums_to_one(self):
        # Tổng equity của tất cả các tay phải xấp xỉ 100%.
        res = equity([parse_cards("As Kh"), parse_cards("Qd Qc")], trials=5000, seed=1)
        self.assertAlmostEqual(sum(r.equity for r in res), 1.0, places=6)

    def test_ak_vs_qq_coinflip(self):
        # Kèo kinh điển: AKo vs QQ ~ 43% / 57%. Cho biên ±3%.
        res = equity([parse_cards("As Kh"), parse_cards("Qd Qc")], trials=40000, seed=7)
        self.assertAlmostEqual(res[0].equity, 0.43, delta=0.03)
        self.assertAlmostEqual(res[1].equity, 0.57, delta=0.03)

    def test_dominant_hand(self):
        # AA áp đảo KK preflop (~82% / 18%).
        res = equity([parse_cards("Ah As"), parse_cards("Kh Ks")], trials=40000, seed=3)
        self.assertGreater(res[0].equity, 0.78)

    def test_board_reduces_unknowns(self):
        # Với board gần đủ, kết quả phải ổn định. Set over set: tay có set cao thắng gần như chắc.
        res = equity(
            [parse_cards("8h 8s"), parse_cards("5h 5s")],
            board=parse_cards("8d 5c 2h Kd"),
            trials=10000,
            seed=5,
        )
        # 888 (set 8) thắng 555 (set 5) gần như 100% (chỉ thua nếu river ra con 5 chót).
        self.assertGreater(res[0].equity, 0.95)


if __name__ == "__main__":
    unittest.main()
