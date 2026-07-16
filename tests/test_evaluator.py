"""Test cho hand evaluator.

Chạy: python -m pytest   (hoặc python -m unittest)
File này dùng unittest để không cần cài thêm thư viện; pytest vẫn chạy được.
"""

import unittest

from poker.card import parse_cards
from poker.evaluator import (
    FLUSH,
    FOUR_OF_A_KIND,
    FULL_HOUSE,
    HIGH_CARD,
    PAIR,
    STRAIGHT,
    STRAIGHT_FLUSH,
    THREE_OF_A_KIND,
    TWO_PAIR,
    evaluate,
)


def rank_of(text: str) -> int:
    return evaluate(parse_cards(text))[0]


class TestCategories(unittest.TestCase):
    def test_each_category_detected(self):
        cases = {
            "As Ks Qs Js Ts": STRAIGHT_FLUSH,   # royal flush là một dạng straight flush
            "9h 9s 9d 9c 2h": FOUR_OF_A_KIND,
            "8h 8s 8d Kc Kh": FULL_HOUSE,
            "2h 7h 9h Jh Kh": FLUSH,
            "5c 6d 7h 8s 9c": STRAIGHT,
            "Qh Qs Qd 4c 9h": THREE_OF_A_KIND,
            "Jh Js 4d 4c 9h": TWO_PAIR,
            "Th Ts 4d 8c 9h": PAIR,
            "Ah Kd 9s 7c 2h": HIGH_CARD,
        }
        for hand, expected in cases.items():
            with self.subTest(hand=hand):
                self.assertEqual(rank_of(hand), expected)

    def test_wheel_straight(self):
        # A-2-3-4-5: sảnh thấp nhất, A đóng vai 1.
        self.assertEqual(rank_of("Ah 2d 3s 4c 5h"), STRAIGHT)
        # Rank cao của wheel là 5, nên thua sảnh 2-3-4-5-6.
        self.assertLess(evaluate(parse_cards("Ah 2d 3s 4c 5h")),
                        evaluate(parse_cards("2h 3d 4s 5c 6h")))


class TestComparisons(unittest.TestCase):
    def test_ordering(self):
        # Một loạt tay theo thứ tự mạnh dần; mỗi tay phải mạnh hơn tay trước.
        ladder = [
            "Ah Kd 9s 7c 2h",   # high card
            "Th Ts 4d 8c 9h",   # pair
            "Jh Js 4d 4c 9h",   # two pair
            "Qh Qs Qd 4c 9h",   # trips
            "5c 6d 7h 8s 9c",   # straight
            "2h 7h 9h Jh Kh",   # flush
            "8h 8s 8d Kc Kh",   # full house
            "9h 9s 9d 9c 2h",   # quads
            "As Ks Qs Js Ts",   # straight flush
        ]
        scores = [evaluate(parse_cards(h)) for h in ladder]
        for lower, higher in zip(scores, scores[1:]):
            self.assertLess(lower, higher)

    def test_kicker_decides(self):
        # Cùng đôi A, kicker K thắng kicker Q.
        self.assertGreater(
            evaluate(parse_cards("Ah Ad Kc 5s 2h")),
            evaluate(parse_cards("As Ac Qc 5s 2h")),
        )

    def test_seven_card_picks_best_five(self):
        # 7 lá chứa flush; evaluator phải tìm ra flush dù có lá thừa.
        score = evaluate(parse_cards("2h 7h 9h Jh Kh As 3d"))
        self.assertEqual(score[0], FLUSH)


if __name__ == "__main__":
    unittest.main()
