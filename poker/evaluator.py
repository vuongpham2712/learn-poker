"""Đánh giá tay bài: cho 5..7 lá, tìm tay 5 lá tốt nhất và trả về "điểm" so sánh được.

Cách tiếp cận ở đây ưu tiên DỄ HIỂU hơn là nhanh nhất (không dùng lookup table).
Ý tưởng: với 7 lá, ta thử tất cả tổ hợp 5 lá (C(7,5) = 21 tổ hợp), chấm điểm
từng tổ hợp rồi lấy tay cao nhất.

"Điểm" của một tay 5 lá là một tuple so sánh được trực tiếp bằng toán tử > :
    (HẠNG, tie-breaker-1, tie-breaker-2, ...)
HẠNG càng lớn càng mạnh. Khi cùng hạng thì so các tie-breaker theo thứ tự.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations

from .card import Card

# Các hạng tay bài, từ yếu đến mạnh.
HIGH_CARD = 0
PAIR = 1
TWO_PAIR = 2
THREE_OF_A_KIND = 3
STRAIGHT = 4
FLUSH = 5
FULL_HOUSE = 6
FOUR_OF_A_KIND = 7
STRAIGHT_FLUSH = 8

_RANK_NAMES = {
    HIGH_CARD: "High Card",
    PAIR: "Pair",
    TWO_PAIR: "Two Pair",
    THREE_OF_A_KIND: "Three of a Kind",
    STRAIGHT: "Straight",
    FLUSH: "Flush",
    FULL_HOUSE: "Full House",
    FOUR_OF_A_KIND: "Four of a Kind",
    STRAIGHT_FLUSH: "Straight Flush",
}


def hand_rank_name(score: tuple) -> str:
    """Tên hạng tay bài (tiếng Anh chuẩn poker) từ score trả về bởi evaluate()."""
    return _RANK_NAMES[score[0]]


def _straight_high(ranks: set[int]) -> int | None:
    """Trả về rank cao nhất của một sảnh (straight) nếu có, ngược lại None.

    Lưu ý A có thể đứng thấp: A-2-3-4-5 ("wheel"), khi đó rank cao của sảnh là 5.
    """
    # Cho phép A (14) đóng vai 1 để tạo sảnh A-2-3-4-5.
    if 14 in ranks:
        ranks = ranks | {1}
    ordered = sorted(ranks, reverse=True)
    for high in ordered:
        # Kiểm tra 5 giá trị liên tiếp high, high-1, ..., high-4 đều có mặt.
        if all((high - offset) in ranks for offset in range(5)):
            return high
    return None


def _score_5(cards: list[Card]) -> tuple:
    """Chấm điểm chính xác 5 lá -> tuple so sánh được."""
    ranks = sorted((c.rank for c in cards), reverse=True)
    rank_counts = Counter(ranks)
    is_flush = len({c.suit for c in cards}) == 1
    straight_high = _straight_high(set(ranks))

    # Sắp các rank theo (số lần xuất hiện, giá trị) giảm dần.
    # Ví dụ với full house 7-7-7-K-K -> [(3,7),(2,K)] -> tie-breakers (7, K).
    by_count = sorted(rank_counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    counts = [count for _, count in by_count]
    tiebreak = tuple(rank for rank, _ in by_count)

    if straight_high and is_flush:
        return (STRAIGHT_FLUSH, straight_high)
    if counts[0] == 4:
        return (FOUR_OF_A_KIND, *tiebreak)
    if counts[0] == 3 and counts[1] == 2:
        return (FULL_HOUSE, *tiebreak)
    if is_flush:
        return (FLUSH, *ranks)
    if straight_high:
        return (STRAIGHT, straight_high)
    if counts[0] == 3:
        return (THREE_OF_A_KIND, *tiebreak)
    if counts[0] == 2 and counts[1] == 2:
        return (TWO_PAIR, *tiebreak)
    if counts[0] == 2:
        return (PAIR, *tiebreak)
    return (HIGH_CARD, *ranks)


def evaluate(cards: list[Card]) -> tuple:
    """Đánh giá 5, 6 hoặc 7 lá. Trả về score của tay 5 lá TỐT NHẤT.

    Score là tuple so sánh được: score_a > score_b nghĩa là tay a mạnh hơn.
    """
    n = len(cards)
    if n < 5 or n > 7:
        raise ValueError(f"Cần 5..7 lá, nhận được {n}")
    if n == 5:
        return _score_5(cards)
    # 6 hoặc 7 lá: thử mọi tổ hợp 5 lá, lấy max.
    return max(_score_5(list(combo)) for combo in combinations(cards, 5))
