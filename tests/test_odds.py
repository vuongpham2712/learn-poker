"""Test cho toán pot odds & implied odds (tất định, không mô phỏng)."""

import math
import unittest

from poker.odds import implied_odds, pot_odds_breakeven


class TestPotOdds(unittest.TestCase):
    def test_breakeven(self):
        self.assertAlmostEqual(pot_odds_breakeven(150, 50), 0.25)
        self.assertAlmostEqual(pot_odds_breakeven(100, 60), 0.375)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            pot_odds_breakeven(0, 0)


class TestImpliedOdds(unittest.TestCase):
    def test_exact_breakeven(self):
        # equity = pot odds breakeven -> EV0 = 0, profitable, không cần implied.
        o = implied_odds(0.25, pot=150, call=50)
        self.assertAlmostEqual(o.breakeven, 0.25)
        self.assertAlmostEqual(o.ev_pot_odds, 0.0)
        self.assertTrue(o.profitable_now)
        self.assertAlmostEqual(o.extra_needed, 0.0)

    def test_below_breakeven_needs_implied(self):
        # equity 20% < 25% -> -EV theo pot odds, cần móc thêm 50 chip để hòa vốn.
        o = implied_odds(0.20, pot=150, call=50)
        self.assertFalse(o.profitable_now)
        self.assertAlmostEqual(o.ev_pot_odds, -10.0)   # .2*150 - .8*50
        self.assertAlmostEqual(o.extra_needed, 50.0)   # (.8/.2)*50 - 150
        # Kiểm chứng: đúng 50 chip implied thì EV về 0.
        o2 = implied_odds(0.20, pot=150, call=50, implied=50)
        self.assertAlmostEqual(o2.ev_with_implied, 0.0)

    def test_above_breakeven_no_extra(self):
        o = implied_odds(0.40, pot=150, call=50)
        self.assertTrue(o.profitable_now)
        self.assertAlmostEqual(o.ev_pot_odds, 30.0)    # .4*150 - .6*50
        self.assertEqual(o.extra_needed, 0.0)

    def test_zero_equity_needs_infinite(self):
        o = implied_odds(0.0, pot=100, call=20)
        self.assertFalse(o.profitable_now)
        self.assertTrue(math.isinf(o.extra_needed))

    def test_equity_out_of_range_rejected(self):
        with self.assertRaises(ValueError):
            implied_odds(1.5, pot=100, call=20)


if __name__ == "__main__":
    unittest.main()
