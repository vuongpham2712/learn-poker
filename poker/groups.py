"""Phân loại tay khởi đầu (2 lá hole) thành các NHÓM và so sánh phân phối equity.

Trong poker, sức mạnh một tay phụ thuộc nhiều vào "loại" tay khởi đầu. Module này:
  1. classify_hand(): gán mỗi tay 2 lá vào đúng MỘT nhóm theo thứ tự ưu tiên.
  2. analyze_groups(): với mỗi nhóm, sinh K tay đại diện (lấy mẫu ngẫu nhiên có loại trừ)
     rồi mô phỏng (board random) để thu equity qua 4 street, tổng hợp thống kê từng nhóm.

Nhờ cho mỗi nhóm SỐ MẪU BẰNG NHAU, ta so sánh các nhóm công bằng (khác với batch ngẫu
nhiên thuần — ở đó "rác" áp đảo còn "đôi cao" rất hiếm).
"""

from __future__ import annotations

import os
import random
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

from .batch import _SEED_STRIDE, StreetStats, _street_stats
from .card import SUITS, Card
from .simulate import STREETS, simulate_hand

# (key, nhãn hiển thị). Thứ tự này cũng là thứ tự ưu tiên khi phân loại.
HAND_GROUPS: list[tuple[str, str]] = [
    ("premium_pair", "Đôi cao (AA-QQ)"),
    ("medium_pair", "Đôi trung (JJ-88)"),
    ("low_pair", "Đôi thấp (77-22)"),
    ("suited_broadway", "Broadway suited"),
    ("offsuit_broadway", "Broadway offsuit"),
    ("suited_connector", "Suited connector"),
    ("suited_ace", "Ace suited (Axs)"),
    ("suited_other", "Suited khác"),
    ("offsuit_connector", "Connector offsuit"),
    ("trash", "Rác (trash)"),
]
_LABELS = dict(HAND_GROUPS)


def group_label(key: str) -> str:
    return _LABELS.get(key, key)


def classify_hand(cards: list[Card]) -> str:
    """Gán tay 2 lá vào đúng một nhóm. 'Broadway' = cả hai lá >= 10 (T,J,Q,K,A)."""
    if len(cards) != 2:
        raise ValueError("Tay khởi đầu phải có đúng 2 lá")
    hi, lo = sorted((cards[0].rank, cards[1].rank), reverse=True)
    suited = cards[0].suit == cards[1].suit
    gap = hi - lo

    if hi == lo:  # đôi (pocket pair)
        if hi >= 12:
            return "premium_pair"
        if hi >= 8:
            return "medium_pair"
        return "low_pair"

    if lo >= 10:  # cả hai lá là broadway
        return "suited_broadway" if suited else "offsuit_broadway"

    if suited:
        if gap == 1:
            return "suited_connector"
        if hi == 14:  # Ace + lá nhỏ, cùng chất
            return "suited_ace"
        return "suited_other"

    if gap == 1:
        return "offsuit_connector"
    return "trash"


@dataclass
class GroupResult:
    hands_per_group: int
    num_players: int
    trials: int
    seed: int | None
    categories: list[str]
    # key nhóm -> danh sách StreetStats (đúng 4 phần tử, theo thứ tự STREETS)
    stats: dict[str, list[StreetStats]]


_FULL_DECK = [Card(rank, suit) for suit in SUITS for rank in range(2, 15)]


def _sample_hand_of(key: str, rng: random.Random, max_tries: int = 100_000) -> list[Card]:
    """Lấy mẫu (rejection sampling) một tay 2 lá thuộc nhóm `key`."""
    for _ in range(max_tries):
        cards = rng.sample(_FULL_DECK, 2)
        if classify_hand(cards) == key:
            return cards
    raise RuntimeError(f"Không sinh được tay cho nhóm {key!r}")


def _run_hero(arg: tuple[str, list[Card], int, int, int | None]) -> tuple[str, dict[str, float]]:
    """Worker: mô phỏng 1 ván với hero cho trước, board random. Trả về (nhóm, {street: equity})."""
    cat, hero, num_players, trials, seed = arg
    sim = simulate_hand(num_players=num_players, hero=hero, trials=trials, seed=seed)
    return cat, {s.street: s.result.equity for s in sim.streets}


def analyze_groups(
    categories: list[str] | None = None,
    hands_per_group: int = 12,
    num_players: int = 8,
    trials: int = 600,
    seed: int | None = None,
    workers: int | None = None,
) -> GroupResult:
    """So sánh các nhóm tay khởi đầu: mỗi nhóm `hands_per_group` tay, mô phỏng song song."""
    keys = categories or [k for k, _ in HAND_GROUPS]
    if hands_per_group < 1:
        raise ValueError("hands_per_group phải >= 1")
    workers = workers or os.cpu_count() or 1

    rng = random.Random(seed)
    tasks: list[tuple[str, list[Card], int, int, int | None]] = []
    for gidx_key, key in enumerate(keys):
        for k in range(hands_per_group):
            hero = _sample_hand_of(key, rng)
            global_idx = gidx_key * hands_per_group + k
            task_seed = None if seed is None else seed + global_idx * _SEED_STRIDE + 1
            tasks.append((key, hero, num_players, trials, task_seed))

    if workers == 1:
        rows = [_run_hero(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(_run_hero, tasks))

    per_cat: dict[str, dict[str, list[float]]] = {
        key: {name: [] for name, _ in STREETS} for key in keys
    }
    for cat, row in rows:
        for name, _ in STREETS:
            per_cat[cat][name].append(row[name])

    stats = {
        key: [_street_stats(name, per_cat[key][name]) for name, _ in STREETS]
        for key in keys
    }
    return GroupResult(
        hands_per_group=hands_per_group,
        num_players=num_players,
        trials=trials,
        seed=seed,
        categories=keys,
        stats=stats,
    )
