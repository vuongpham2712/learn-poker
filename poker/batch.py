"""Chạy hàng loạt N ván RANDOM rồi thống kê equity của hero theo từng street.

Mục đích nghiên cứu: thay vì xem 1 ván, ta lấy mẫu nhiều ván ngẫu nhiên (hero + board
đều random) để trả lời các câu hỏi kiểu:
  - Trung bình một tay bài bất kỳ có equity bao nhiêu ở preflop/flop/turn/river?
  - Phân phối equity trông thế nào (đa số dồn về thấp, hay trải đều)?

Mỗi ván là độc lập -> chạy SONG SONG nhiều tiến trình (ProcessPoolExecutor) cho nhanh.
Để kết quả tái lập được dù chạy song song, mỗi ván dùng seed riêng = base_seed + idx*1000
(không phụ thuộc thứ tự worker hoàn thành).
"""

from __future__ import annotations

import os
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

from .simulate import STREETS, HandSimulation, simulate_hand

_SEED_STRIDE = 1000  # khoảng cách seed giữa các ván để stream RNG không chồng nhau


@dataclass
class StreetStats:
    street: str
    n: int
    mean: float
    std: float
    minimum: float
    p25: float
    median: float
    p75: float
    maximum: float
    # histogram: danh sách (lo, hi, count) cho 10 ô [0,0.1),...,[0.9,1.0]
    histogram: list[tuple[float, float, int]] = field(default_factory=list)


@dataclass
class BatchResult:
    num_hands: int
    num_players: int
    trials: int
    seed: int | None
    # equity của từng ván theo street: {"preflop": [...], "flop": [...], ...}
    equities: dict[str, list[float]]
    stats: list[StreetStats]


def _run_one(arg: tuple[int, int, int, int | None]) -> dict[str, float]:
    """Worker: chạy 1 ván random, trả về {street: equity}. Phải ở cấp module để pickle được."""
    idx, num_players, trials, base_seed = arg
    seed = None if base_seed is None else base_seed + idx * _SEED_STRIDE
    sim: HandSimulation = simulate_hand(num_players=num_players, trials=trials, seed=seed)
    return {s.street: s.result.equity for s in sim.streets}


def _street_stats(street: str, values: list[float]) -> StreetStats:
    n = len(values)
    mean = statistics.fmean(values)
    std = statistics.pstdev(values) if n > 1 else 0.0
    if n >= 2:
        p25, median, p75 = statistics.quantiles(values, n=4, method="inclusive")
    else:
        p25 = median = p75 = values[0]

    buckets = [0] * 10
    for v in values:
        buckets[min(int(v * 10), 9)] += 1  # gom vào ô 10%, gộp 100% vào ô cuối
    histogram = [(i / 10, (i + 1) / 10, buckets[i]) for i in range(10)]

    return StreetStats(street, n, mean, std, min(values), p25, median, p75, max(values), histogram)


def run_batch(
    num_hands: int = 50,
    num_players: int = 8,
    trials: int = 1_000,
    seed: int | None = None,
    workers: int | None = None,
) -> BatchResult:
    """Chạy `num_hands` ván random và tổng hợp thống kê theo street.

    - trials: số mô phỏng mỗi street MỖI ván. Trong batch nên để vừa phải (vd 1000-2000)
      vì độ chính xác tổng thể đến từ số ván lớn, không cần mỗi ván quá mịn.
    - workers: số tiến trình song song (mặc định = số CPU). workers=1 -> chạy tuần tự.
    """
    if num_hands < 1:
        raise ValueError("num_hands phải >= 1")
    workers = workers or os.cpu_count() or 1

    tasks = [(idx, num_players, trials, seed) for idx in range(num_hands)]
    if workers == 1:
        rows = [_run_one(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(_run_one, tasks))

    equities: dict[str, list[float]] = {name: [] for name, _ in STREETS}
    for row in rows:
        for name, _ in STREETS:
            equities[name].append(row[name])

    stats = [_street_stats(name, equities[name]) for name, _ in STREETS]
    return BatchResult(
        num_hands=num_hands,
        num_players=num_players,
        trials=trials,
        seed=seed,
        equities=equities,
        stats=stats,
    )
