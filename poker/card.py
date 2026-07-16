"""Biểu diễn lá bài (Card) và bộ bài (Deck).

Quy ước:
- Rank (hạng): 2..10, J, Q, K, A  ->  số nguyên 2..14 (A = 14, cao nhất).
- Suit (chất): s (spades/bích), h (hearts/cơ), d (diamonds/rô), c (clubs/tép).

Một lá bài viết dạng chuỗi 2 ký tự, ví dụ: "As" (Át bích), "Td" (10 rô), "9c".
"""

from __future__ import annotations

import random
from dataclasses import dataclass

# Map ký tự rank -> giá trị số. 'T' = 10 để mỗi rank luôn là 1 ký tự.
RANKS: dict[str, int] = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
    "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}
RANK_CHARS: dict[int, str] = {v: k for k, v in RANKS.items()}

SUITS: tuple[str, ...] = ("s", "h", "d", "c")
SUIT_SYMBOLS: dict[str, str] = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}


@dataclass(frozen=True, order=True)
class Card:
    """Một lá bài bất biến. So sánh theo (rank, suit)."""

    rank: int  # 2..14
    suit: str  # 's','h','d','c'

    @classmethod
    def parse(cls, text: str) -> "Card":
        """Tạo Card từ chuỗi như "As", "Td". Không phân biệt hoa/thường rank."""
        text = text.strip()
        if len(text) != 2:
            raise ValueError(f"Lá bài không hợp lệ: {text!r} (cần đúng 2 ký tự)")
        rank_char, suit_char = text[0].upper(), text[1].lower()
        if rank_char not in RANKS:
            raise ValueError(f"Rank không hợp lệ: {rank_char!r}")
        if suit_char not in SUITS:
            raise ValueError(f"Suit không hợp lệ: {suit_char!r}")
        return cls(RANKS[rank_char], suit_char)

    def __str__(self) -> str:
        return f"{RANK_CHARS[self.rank]}{SUIT_SYMBOLS[self.suit]}"

    def __repr__(self) -> str:
        return f"Card({RANK_CHARS[self.rank]}{self.suit})"


def parse_cards(text: str) -> list[Card]:
    """Phân tích chuỗi nhiều lá, cách nhau bởi khoảng trắng: "As Kd 9c"."""
    return [Card.parse(token) for token in text.split()]


class Deck:
    """Bộ 52 lá. Hỗ trợ rút bài và loại bỏ những lá đã biết (đã chia ra ngoài)."""

    def __init__(self, exclude: list[Card] | None = None, rng: random.Random | None = None):
        excluded = set(exclude or [])
        self.cards: list[Card] = [
            Card(rank, suit)
            for suit in SUITS
            for rank in range(2, 15)
            if Card(rank, suit) not in excluded
        ]
        self._rng = rng or random.Random()

    def shuffle(self) -> None:
        self._rng.shuffle(self.cards)

    def deal(self, n: int) -> list[Card]:
        """Rút n lá từ đỉnh bộ bài (đã được trộn)."""
        if n > len(self.cards):
            raise ValueError("Không đủ bài để chia")
        drawn, self.cards = self.cards[:n], self.cards[n:]
        return drawn

    def __len__(self) -> int:
        return len(self.cards)
