"""Pot odds & implied odds — toán quyết định call/fold.

Ký hiệu:
    P = pot hiện tại (trước khi mình call)
    C = số tiền phải bỏ ra để call
    p = equity = xác suất mình thắng nếu theo tới cùng

EV của việc call (chỉ tính pot hiện tại, KHÔNG tính tiền ăn thêm sau này):
    EV0 = p·P − (1−p)·C
Hòa vốn khi EV0 = 0  ⇔  p = C / (P + C)   (đây chính là "pot odds").

IMPLIED ODDS: khi p chưa đủ để call theo pot odds, ta vẫn có thể call có lời nếu kỳ vọng
MÓC THÊM được tiền của đối thủ ở các street sau. Gọi X = số chip thắng thêm (net) khi
mình ăn bài. EV trở thành:
    EV = p·(P + X) − (1−p)·C
Hòa vốn  ⇔  X = (1−p)/p · C − P
=> Đây là lượng tiền tối thiểu phải móc thêm được để biến cú call thành hòa vốn.
Nếu X ≤ 0 nghĩa là call ĐÃ có lời chỉ với pot odds, không cần implied odds.

Module này chỉ chứa toán thuần (không mô phỏng) nên test được tất định.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class ImpliedOdds:
    equity: float          # p
    pot: float             # P
    call: float            # C
    breakeven: float       # equity cần để hòa vốn theo pot odds = C/(P+C)
    ev_pot_odds: float     # EV0, chỉ tính pot hiện tại
    profitable_now: bool   # call đã +EV chưa (chỉ pot odds)
    extra_needed: float    # X: cần móc thêm tối thiểu (chip); 0 nếu đã +EV
    implied: float | None  # số chip kỳ vọng móc thêm (nếu người dùng đưa vào)
    ev_with_implied: float | None  # EV khi tính cả `implied`


def pot_odds_breakeven(pot: float, call: float) -> float:
    """Equity tối thiểu để call hòa vốn theo pot odds: C / (P + C)."""
    if call < 0 or pot < 0:
        raise ValueError("pot và call phải >= 0")
    total = pot + call
    if total == 0:
        raise ValueError("pot + call phải > 0")
    return call / total


def implied_odds(
    equity: float,
    pot: float,
    call: float,
    implied: float | None = None,
) -> ImpliedOdds:
    """Tính pot odds + implied odds cho một quyết định call.

    - equity: xác suất thắng (0..1), thường lấy từ equity_vs_field.
    - implied: nếu đưa vào, tính luôn EV khi kỳ vọng móc thêm `implied` chip lúc ăn bài.
    """
    if not (0.0 <= equity <= 1.0):
        raise ValueError("equity phải trong [0, 1]")
    if call < 0 or pot < 0:
        raise ValueError("pot và call phải >= 0")

    breakeven = pot_odds_breakeven(pot, call)
    ev0 = equity * pot - (1 - equity) * call
    profitable = equity >= breakeven

    if equity == 0:
        extra = math.inf  # không bao giờ thắng -> cần vô hạn, coi như không call được
    else:
        extra = (1 - equity) / equity * call - pot
    extra_needed = max(0.0, extra)

    ev_with_implied = None
    if implied is not None:
        ev_with_implied = equity * (pot + implied) - (1 - equity) * call

    return ImpliedOdds(
        equity=equity,
        pot=pot,
        call=call,
        breakeven=breakeven,
        ev_pot_odds=ev0,
        profitable_now=profitable,
        extra_needed=extra_needed,
        implied=implied,
        ev_with_implied=ev_with_implied,
    )
