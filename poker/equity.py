"""Tính EQUITY (xác suất thắng) bằng mô phỏng Monte Carlo.

Equity = tỉ lệ phần trăm của pot mà một tay bài kỳ vọng giành được, tính trung
bình trên mọi diễn biến tương lai có thể xảy ra.

Vì số trường hợp board còn lại rất lớn, ta KHÔNG duyệt hết mà LẤY MẪU ngẫu nhiên:
chia ngẫu nhiên phần board còn thiếu hàng nghìn/triệu lần, đếm số lần mỗi tay thắng.
Càng nhiều lần mô phỏng (trials) thì ước lượng càng sát thực tế.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .card import Card, Deck
from .evaluator import evaluate


@dataclass
class EquityResult:
    """Kết quả equity cho một tay bài."""

    win: float   # tỉ lệ thắng tuyệt đối (không tính hòa)
    tie: float   # tỉ lệ hòa
    equity: float  # equity = win + tie/(số người cùng hòa). Đây là con số "quan trọng".

    def __str__(self) -> str:
        return f"equity={self.equity:6.2%}  (win={self.win:6.2%}, tie={self.tie:6.2%})"


def equity(
    hands: list[list[Card]],
    board: list[Card] | None = None,
    trials: int = 20_000,
    seed: int | None = None,
) -> list[EquityResult]:
    """Tính equity cho từng tay trong `hands` (mỗi tay là 2 lá - Texas Hold'em).

    - board: các lá chung đã lật (0..5 lá). Phần còn thiếu sẽ được mô phỏng.
    - trials: số ván mô phỏng. Càng lớn càng chính xác, càng chậm.
    - seed: cố định để kết quả lặp lại được (hữu ích khi viết test).

    Trả về danh sách EquityResult tương ứng từng tay.
    """
    board = board or []
    if not hands:
        raise ValueError("Cần ít nhất một tay bài")

    known = [card for hand in hands for card in hand] + board
    if len(known) != len(set(known)):
        raise ValueError("Có lá bài bị trùng giữa các tay/board")

    rng = random.Random(seed)
    need = 5 - len(board)  # số lá board còn cần lật

    win_count = [0.0] * len(hands)
    tie_count = [0.0] * len(hands)
    equity_sum = [0.0] * len(hands)

    for _ in range(trials):
        # Bộ bài loại bỏ những lá đã biết, trộn, rút phần board còn thiếu.
        deck = Deck(exclude=known, rng=rng)
        deck.shuffle()
        full_board = board + deck.deal(need)

        scores = [evaluate(hand + full_board) for hand in hands]
        best = max(scores)
        winners = [i for i, s in enumerate(scores) if s == best]

        if len(winners) == 1:
            win_count[winners[0]] += 1
            equity_sum[winners[0]] += 1.0
        else:
            # Hòa: chia đều phần pot cho những người cùng tay mạnh nhất.
            share = 1.0 / len(winners)
            for i in winners:
                tie_count[i] += 1
                equity_sum[i] += share

    return [
        EquityResult(
            win=win_count[i] / trials,
            tie=tie_count[i] / trials,
            equity=equity_sum[i] / trials,
        )
        for i in range(len(hands))
    ]


def equity_vs_field(
    hero: list[Card],
    board: list[Card] | None = None,
    num_opponents: int = 7,
    trials: int = 10_000,
    seed: int | None = None,
) -> EquityResult:
    """Equity của HERO khi đấu với `num_opponents` đối thủ có bài ẨN (ngẫu nhiên).

    Khác với equity(): ở đây ta KHÔNG biết bài đối thủ. Mỗi ván mô phỏng, ta chia
    ngẫu nhiên bài cho từng đối thủ và lật nốt board còn thiếu, rồi xem hero có thắng
    cả bàn không. Đây là cách đo "tỉ lệ thắng chống cả bàn" tại một thời điểm.

    - board: phần board đã lật (0=preflop, 3=flop, 4=turn, 5=river).
    - num_opponents: số đối thủ (bàn 8 người -> hero + 7 đối thủ).
    """
    if len(hero) != 2:
        raise ValueError("Tay hero phải có đúng 2 lá")
    board = board or []
    known = hero + board
    if len(known) != len(set(known)):
        raise ValueError("Có lá bài bị trùng giữa hero và board")
    if num_opponents < 1:
        raise ValueError("Cần ít nhất 1 đối thủ")

    rng = random.Random(seed)
    need = 5 - len(board)
    wins = ties = eq = 0.0

    for _ in range(trials):
        deck = Deck(exclude=known, rng=rng)
        deck.shuffle()
        opp_cards = deck.deal(num_opponents * 2)
        full_board = board + deck.deal(need)

        hero_score = evaluate(hero + full_board)
        opp_scores = [
            evaluate(opp_cards[2 * i : 2 * i + 2] + full_board)
            for i in range(num_opponents)
        ]
        best_opp = max(opp_scores)

        if hero_score > best_opp:
            wins += 1
            eq += 1.0
        elif hero_score == best_opp:
            # Hòa với 1+ đối thủ: chia đều pot cho những người cùng tay mạnh nhất.
            num_tied = 1 + sum(1 for s in opp_scores if s == hero_score)
            ties += 1
            eq += 1.0 / num_tied
        # else: thua, không cộng gì.

    return EquityResult(win=wins / trials, tie=ties / trials, equity=eq / trials)
