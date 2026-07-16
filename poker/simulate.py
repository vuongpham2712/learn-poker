"""Mô phỏng MỘT ván bài và theo dõi equity của hero qua 4 street.

Ý tưởng: cố định một "kịch bản" gồm bài hero + đúng 5 lá board sẽ lật ra. Sau đó
lật dần board theo từng street và mỗi lần tính lại equity của hero chống lại cả bàn
(các đối thủ luôn có bài ẩn ngẫu nhiên):

    preflop : board 0 lá  -> equity trung bình trên MỌI board tương lai
    flop    : board 3 lá  -> đã biết flop, mô phỏng turn+river
    turn    : board 4 lá  -> đã biết turn, mô phỏng river
    river   : board 5 lá  -> board đầy đủ; bất định chỉ còn ở bài đối thủ

Nhờ vậy ta thấy được equity của một tay bài "tiến hóa" thế nào khi board mở dần.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .card import Card, Deck
from .equity import EquityResult, equity_vs_field

# (tên street, số lá board được lật tại street đó)
STREETS: list[tuple[str, int]] = [
    ("preflop", 0),
    ("flop", 3),
    ("turn", 4),
    ("river", 5),
]


@dataclass
class StreetEquity:
    street: str
    board_shown: list[Card]
    result: EquityResult


@dataclass
class HandSimulation:
    num_players: int
    hero: list[Card]
    board: list[Card]  # đủ 5 lá — kịch bản runout của ván này
    trials: int
    seed: int | None
    streets: list[StreetEquity]

    def cards_str(self, cards: list[Card]) -> str:
        return " ".join(str(c) for c in cards)


def simulate_hand(
    num_players: int = 8,
    hero: list[Card] | None = None,
    board: list[Card] | None = None,
    trials: int = 10_000,
    seed: int | None = None,
) -> HandSimulation:
    """Chạy mô phỏng một ván cho bàn `num_players` người.

    - hero: bỏ trống -> chia ngẫu nhiên 2 lá.
    - board: có thể đưa 0..5 lá; phần CÒN THIẾU sẽ được random để tạo runout đủ 5 lá.
      Ví dụ chỉ đưa flop "Kd 7c 2s" thì turn + river sẽ random.
    - trials: số ván mô phỏng tại MỖI street. Càng lớn càng chính xác, càng chậm.
    - seed: cố định để tái lập (chia bài + mô phỏng đều theo seed).
    """
    if not (2 <= num_players <= 10):
        raise ValueError("Số người chơi phải trong khoảng 2..10")
    if hero is not None and len(hero) != 2:
        raise ValueError("Tay hero phải có đúng 2 lá")
    if board is not None and len(board) > 5:
        raise ValueError("Board không được quá 5 lá")

    rng = random.Random(seed)

    # Bộ bài loại bỏ những lá đã biết (hero + board được chỉ định), tránh trùng lá.
    fixed = list(hero or []) + list(board or [])
    if len(fixed) != len(set(fixed)):
        raise ValueError("Có lá bài bị trùng giữa hero và board")
    deck = Deck(exclude=fixed, rng=rng)
    deck.shuffle()

    if hero is None:
        hero = deck.deal(2)
    # Random phần board còn thiếu để runout luôn đủ 5 lá.
    board = list(board or [])
    if len(board) < 5:
        board = board + deck.deal(5 - len(board))

    num_opponents = num_players - 1
    streets: list[StreetEquity] = []
    for idx, (name, n) in enumerate(STREETS):
        # Mỗi street dùng seed riêng (độc lập) để các ước lượng không "dính" nhau.
        street_seed = None if seed is None else seed + 1 + idx
        res = equity_vs_field(
            hero,
            board[:n],
            num_opponents=num_opponents,
            trials=trials,
            seed=street_seed,
        )
        streets.append(StreetEquity(name, board[:n], res))

    return HandSimulation(
        num_players=num_players,
        hero=hero,
        board=board,
        trials=trials,
        seed=seed,
        streets=streets,
    )
