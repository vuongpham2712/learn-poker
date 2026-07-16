"""Các chiến lược ra quyết định (agent) cho game engine.

Mỗi agent có thuộc tính `.name` và phương thức `.act(view) -> Action`. Agent chỉ nhìn
thấy `PlayerView` (bài mình + thông tin công khai), không thấy bài người khác.

Giai đoạn 2 cung cấp các agent đơn giản để chạy/test engine và chơi tay:
- CallStation : luôn check/call, không bao giờ fold hay tố. Dùng để test engine.
- RandomAgent : hành động ngẫu nhiên hợp lệ. Dùng để fuzz/test bảo toàn chip.
- HumanAgent  : hỏi người chơi qua bàn phím (chơi tay ở terminal).
(Bot dựa trên equity/pot-odds sẽ làm ở Giai đoạn 3.)
"""

from __future__ import annotations

import random

from .engine import Action, ActionType, PlayerView


class CallStation:
    def __init__(self, name: str = "CallStation"):
        self.name = name

    def act(self, view: PlayerView) -> Action:
        if view.to_call == 0:
            return Action(ActionType.CHECK)
        return Action(ActionType.CALL)


class RandomAgent:
    def __init__(self, name: str = "Random", rng: random.Random | None = None,
                 fold_prob: float = 0.15, raise_prob: float = 0.25):
        self.name = name
        self._rng = rng or random.Random()
        self.fold_prob = fold_prob
        self.raise_prob = raise_prob

    def act(self, view: PlayerView) -> Action:
        r = self._rng.random()
        can_raise = view.max_raise_to > view.current_bet and view.stack > 0

        if can_raise and r < self.raise_prob:
            # Tố tới mức ngẫu nhiên giữa min hợp lệ và all-in.
            lo, hi = view.min_raise_to, view.max_raise_to
            target = lo if lo >= hi else self._rng.randint(lo, hi)
            return Action(ActionType.RAISE if view.current_bet > 0 else ActionType.BET, target)

        if view.to_call == 0:
            return Action(ActionType.CHECK)
        # Có nợ: đôi khi fold, còn lại call.
        if r < self.fold_prob:
            return Action(ActionType.FOLD)
        return Action(ActionType.CALL)


class HumanAgent:
    """Hỏi người chơi qua input(). Cú pháp: f=fold, c=check/call, r<amount>=raise tới amount."""

    def __init__(self, name: str = "You", input_fn=input, output_fn=print):
        self.name = name
        self._input = input_fn
        self._print = output_fn

    def act(self, view: PlayerView) -> Action:
        hole = " ".join(str(c) for c in view.hole)
        board = " ".join(str(c) for c in view.board) or "—"
        self._print(
            f"\n[{view.street}] Bài bạn: {hole} | board: {board} | pot: {view.pot} "
            f"| stack: {view.stack}"
        )
        if view.to_call == 0:
            hint = "(c=check, r<amount>=cược"
        else:
            hint = f"(c=theo {view.to_call}, f=fold, r<amount>=tố"
        if view.max_raise_to > view.current_bet:
            hint += f"; raise {view.min_raise_to}..{view.max_raise_to})"
        else:
            hint += ")"

        while True:
            raw = self._input(f"Hành động {hint}: ").strip().lower()
            if not raw:
                continue
            cmd = raw[0]
            if cmd == "f":
                return Action(ActionType.FOLD)
            if cmd == "c":
                return Action(ActionType.CHECK if view.to_call == 0 else ActionType.CALL)
            if cmd == "r":
                parts = raw.split()
                try:
                    amount = int(parts[1]) if len(parts) > 1 else view.min_raise_to
                except ValueError:
                    self._print("  Số không hợp lệ.")
                    continue
                atype = ActionType.RAISE if view.current_bet > 0 else ActionType.BET
                return Action(atype, amount)
            self._print("  Không hiểu. Dùng f / c / r<amount>.")
