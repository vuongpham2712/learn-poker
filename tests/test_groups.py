"""Test cho phân loại tay khởi đầu và phân tích nhóm."""

import unittest
from itertools import combinations

from poker.card import Card, SUITS, parse_cards
from poker.groups import HAND_GROUPS, analyze_groups, classify_hand


class TestClassify(unittest.TestCase):
    def test_known_examples(self):
        cases = {
            "As Ad": "premium_pair", "Qs Qh": "premium_pair",
            "Js Jd": "medium_pair", "8h 8c": "medium_pair",
            "7s 7h": "low_pair", "2c 2d": "low_pair",
            "As Ks": "suited_broadway", "Js Ts": "suited_broadway",
            "Ah Kd": "offsuit_broadway", "Qh Jc": "offsuit_broadway",
            "9s 8s": "suited_connector", "5h 4h": "suited_connector",
            "As 5s": "suited_ace", "Ad 2d": "suited_ace",
            "Ks 7s": "suited_other",
            "9h 8c": "offsuit_connector",
            "Kd 7c": "trash", "Qc 7d": "trash",
        }
        for hand, expected in cases.items():
            with self.subTest(hand=hand):
                self.assertEqual(classify_hand(parse_cards(hand)), expected)

    def test_every_two_card_combo_is_classified(self):
        # Mọi tay trong 1326 tổ hợp 2 lá phải rơi vào đúng một nhóm hợp lệ.
        valid_keys = {k for k, _ in HAND_GROUPS}
        deck = [Card(rank, suit) for suit in SUITS for rank in range(2, 15)]
        total = 0
        for c1, c2 in combinations(deck, 2):
            self.assertIn(classify_hand([c1, c2]), valid_keys)
            total += 1
        self.assertEqual(total, 1326)


class TestAnalyzeGroups(unittest.TestCase):
    def test_structure(self):
        res = analyze_groups(categories=["premium_pair", "trash"], hands_per_group=4,
                             num_players=8, trials=200, seed=1, workers=1)
        self.assertEqual(res.categories, ["premium_pair", "trash"])
        for key in res.categories:
            self.assertEqual(len(res.stats[key]), 4)  # 4 street
            self.assertEqual([s.street for s in res.stats[key]],
                             ["preflop", "flop", "turn", "river"])
            self.assertTrue(all(s.n == 4 for s in res.stats[key]))

    def test_premium_beats_trash_preflop(self):
        res = analyze_groups(categories=["premium_pair", "trash"], hands_per_group=5,
                             num_players=8, trials=300, seed=2, workers=1)
        premium_preflop = res.stats["premium_pair"][0].mean
        trash_preflop = res.stats["trash"][0].mean
        self.assertGreater(premium_preflop, trash_preflop)


if __name__ == "__main__":
    unittest.main()
