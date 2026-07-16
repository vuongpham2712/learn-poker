"""Test cho equity_vs_field và simulate_hand (không cần MySQL)."""

import unittest

from poker.card import parse_cards
from poker.equity import equity_vs_field
from poker.simulate import simulate_hand


class TestEquityVsField(unittest.TestCase):
    def test_in_range_and_premium_beats_average(self):
        # AA chống 7 đối thủ: equity phải > tỉ lệ "công bằng" 1/8 = 12.5%.
        res = equity_vs_field(parse_cards("As Ah"), num_opponents=7, trials=5000, seed=1)
        self.assertGreater(res.equity, 0.125)
        self.assertLessEqual(res.equity, 1.0)

    def test_reproducible_with_seed(self):
        a = equity_vs_field(parse_cards("As Ah"), num_opponents=7, trials=2000, seed=11)
        b = equity_vs_field(parse_cards("As Ah"), num_opponents=7, trials=2000, seed=11)
        self.assertEqual(a.equity, b.equity)

    def test_nuts_on_river_wins_almost_always(self):
        # Hero có straight flush trên board đủ 5 lá: gần như không thể thua.
        res = equity_vs_field(
            parse_cards("Qs Js"),
            board=parse_cards("Ks Ts 9s 2h 3d"),  # hero = KQJT9 đồng chất bích
            num_opponents=7,
            trials=4000,
            seed=2,
        )
        self.assertGreater(res.equity, 0.99)


class TestSimulateHand(unittest.TestCase):
    def test_four_streets_with_growing_board(self):
        sim = simulate_hand(num_players=8, hero=parse_cards("As Ah"),
                            board=parse_cards("Kd 7c 2s Jh 9d"), trials=1000, seed=42)
        self.assertEqual([s.street for s in sim.streets], ["preflop", "flop", "turn", "river"])
        self.assertEqual([len(s.board_shown) for s in sim.streets], [0, 3, 4, 5])
        for s in sim.streets:
            self.assertTrue(0.0 <= s.result.equity <= 1.0)

    def test_partial_board_fills_runout(self):
        # Đưa flop 3 lá, turn+river được random -> runout đủ 5 lá, giữ nguyên flop.
        flop = parse_cards("Kd 7c 2s")
        sim = simulate_hand(num_players=8, hero=parse_cards("As Ah"),
                            board=flop, trials=500, seed=7)
        self.assertEqual(len(sim.board), 5)
        self.assertEqual(sim.board[:3], flop)  # flop được giữ nguyên
        all_cards = sim.hero + sim.board
        self.assertEqual(len(all_cards), len(set(all_cards)))  # không trùng lá

    def test_too_many_board_cards_rejected(self):
        with self.assertRaises(ValueError):
            simulate_hand(hero=parse_cards("As Ah"),
                          board=parse_cards("Kd 7c 2s Jh 9d 3c"), trials=10)

    def test_random_deal_has_no_duplicate_cards(self):
        sim = simulate_hand(num_players=8, trials=200, seed=99)
        all_cards = sim.hero + sim.board
        self.assertEqual(len(all_cards), len(set(all_cards)))
        self.assertEqual(len(sim.hero), 2)
        self.assertEqual(len(sim.board), 5)


if __name__ == "__main__":
    unittest.main()
