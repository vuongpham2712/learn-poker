"""Test cho game engine: bảo toàn chip, side-pot, refund, fold-out, split pot."""

import random
import unittest

from poker.agents import CallStation, RandomAgent
from poker.card import parse_cards
from poker.engine import Player, _build_pots, _settle, _State, play_hand


def make_state(players, board_str=""):
    return _State(players, button=0, small_blind=5, big_blind=10,
                  board=parse_cards(board_str) if board_str else [], log=[])


class TestSidePots(unittest.TestCase):
    def test_three_way_allin_side_pot(self):
        # A all-in 50 (bài mạnh nhất), B all-in 100 (nhì), C theo 100 (bét).
        a = Player("A", 0, hole=parse_cards("As Ad")); a.total_committed = 50
        b = Player("B", 0, hole=parse_cards("Ks Kh")); b.total_committed = 100
        c = Player("C", 0, hole=parse_cards("Js Jh")); c.total_committed = 100
        state = make_state([a, b, c], "Qd 7c 2s 9h 4d")
        payouts = _settle(state)
        # Main pot 150 -> A (AA). Side pot 100 -> B (KK).
        self.assertEqual(payouts, [150, 100, 0])
        self.assertEqual(sum(payouts), 250)  # = tổng đóng góp

    def test_uncalled_bet_refunded(self):
        # A bỏ 100 nhưng B (đã fold) chỉ bỏ 30 -> 70 thừa phải trả lại A; A thắng phần còn lại.
        a = Player("A", 0, hole=parse_cards("As Ad")); a.total_committed = 100
        b = Player("B", 0, folded=True); b.total_committed = 30
        state = make_state([a, b])
        payouts = _settle(state)
        self.assertEqual(payouts[0], 130)   # 60 (pot 30+30) + 70 (refund)
        self.assertEqual(payouts[1], 0)
        self.assertEqual(sum(payouts), 130)  # bảo toàn

    def test_split_pot(self):
        # Hai người cùng tay mạnh nhất -> chia đôi pot.
        a = Player("A", 0, hole=parse_cards("As Ks")); a.total_committed = 100
        b = Player("B", 0, hole=parse_cards("Ah Kh")); b.total_committed = 100
        state = make_state([a, b], "Ad Kd 2c 7h 9s")  # cả hai đều hai đôi A-K, kicker giống
        payouts = _settle(state)
        self.assertEqual(payouts, [100, 100])

    def test_fold_out_no_showdown(self):
        # Một người còn lại, người kia fold -> thắng toàn bộ không cần lật bài.
        a = Player("A", 0, hole=parse_cards("7c 2d")); a.total_committed = 40
        b = Player("B", 0, folded=True); b.total_committed = 40
        state = make_state([a, b])  # board rỗng, không cần evaluate
        payouts = _settle(state)
        self.assertEqual(payouts, [80, 0])


class TestPotLayers(unittest.TestCase):
    def test_build_pots_levels(self):
        a = Player("A", 0); a.total_committed = 50
        b = Player("B", 0); b.total_committed = 100
        c = Player("C", 0); c.total_committed = 100
        pots, refunds = _build_pots([a, b, c])
        # Hai lớp: 150 (cả 3), 100 (B,C). Không refund vì lớp trên có 2 người.
        amounts = [amt for amt, _, _ in pots]
        self.assertEqual(amounts, [150, 100])
        self.assertEqual(refunds, {})


class TestPlayHand(unittest.TestCase):
    def test_chip_conservation_fuzz(self):
        # Random agents, nhiều bàn kích cỡ khác nhau: tổng chip không đổi, không stack âm.
        for trial in range(60):
            rng = random.Random(trial)
            n = rng.randint(2, 8)
            players = [Player(f"P{i}", rng.randint(20, 500)) for i in range(n)]
            agents = [RandomAgent(f"P{i}", rng=rng) for i in range(n)]
            before = sum(p.stack for p in players)
            play_hand(players, rng.randrange(n), 5, 10, agents, rng=rng)
            after = sum(p.stack for p in players)
            self.assertEqual(before, after, f"chip leak ở trial {trial}")
            self.assertTrue(all(p.stack >= 0 for p in players), f"stack âm ở trial {trial}")

    def test_headsup_callstation_runs_to_showdown(self):
        players = [Player("A", 1000), Player("B", 1000)]
        agents = [CallStation("A"), CallStation("B")]
        result = play_hand(players, button=0, small_blind=5, big_blind=10,
                           agents=agents, rng=random.Random(3))
        self.assertEqual(len(result.board), 5)         # đi tới showdown
        self.assertEqual(sum(result.final_stacks), 2000)
        self.assertEqual(sum(result.net), 0)


if __name__ == "__main__":
    unittest.main()
