"""learn_poker — thư viện học cách chơi poker bằng code.

Giai đoạn 1 (hiện tại): biểu diễn bài, đánh giá tay bài, tính equity.
Xem README.md để biết lộ trình đầy đủ.
"""

from .card import Card, Deck, RANKS, SUITS
from .evaluator import evaluate, hand_rank_name
from .equity import equity, equity_vs_field
from .simulate import simulate_hand, HandSimulation, StreetEquity, STREETS
from .batch import run_batch, BatchResult, StreetStats
from .groups import classify_hand, analyze_groups, GroupResult, HAND_GROUPS, group_label
from .odds import implied_odds, pot_odds_breakeven, ImpliedOdds

__all__ = [
    "Card",
    "Deck",
    "RANKS",
    "SUITS",
    "evaluate",
    "hand_rank_name",
    "equity",
    "equity_vs_field",
    "simulate_hand",
    "HandSimulation",
    "StreetEquity",
    "STREETS",
    "run_batch",
    "BatchResult",
    "StreetStats",
    "classify_hand",
    "analyze_groups",
    "GroupResult",
    "HAND_GROUPS",
    "group_label",
    "implied_odds",
    "pot_odds_breakeven",
    "ImpliedOdds",
]
