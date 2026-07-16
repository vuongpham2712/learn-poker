"""Game engine cho MỘT ván Texas Hold'em No-Limit.

Bao gồm: chia bài, đặt blinds, các vòng cược (preflop/flop/turn/river), all-in,
chia SIDE-POT khi nhiều người all-in mức khác nhau, và showdown.

Thiết kế:
- `Player` giữ trạng thái một ghế (stack, bài, đã cược...).
- `Agent` (trong agents.py) quyết định hành động dựa trên `PlayerView` (ảnh chụp
  read-only — KHÔNG thấy bài người khác).
- `play_hand(...)` điều phối toàn bộ một ván, trả về `HandResult` (payout, log...).

Đơn giản hóa có chủ ý (cho mục đích học): mọi lần raise/all-in đều "mở lại" lượt cược
cho người khác, kể cả all-in thiếu hơn một min-raise đầy đủ (luật thật có ngoại lệ
"incomplete raise" không mở lại). Việc này không ảnh hưởng tính đúng của kế toán chip.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

from .card import Card, Deck
from .evaluator import evaluate, hand_rank_name


class ActionType(Enum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"      # cược khi chưa ai cược (current_bet == 0)
    RAISE = "raise"  # tăng cược khi đã có người cược


@dataclass
class Action:
    """Hành động của người chơi. Với BET/RAISE: `amount` = tổng street_bet muốn đạt tới
    (kiểu "raise to"), engine sẽ tự kẹp về mức hợp lệ / all-in nếu cần."""

    type: ActionType
    amount: int = 0


@dataclass
class Player:
    name: str
    stack: int
    hole: list[Card] = field(default_factory=list)
    folded: bool = False
    all_in: bool = False
    street_bet: int = 0       # đã cược trong street hiện tại
    total_committed: int = 0  # tổng đã bỏ vào pot trong cả ván

    def reset_for_hand(self) -> None:
        self.hole = []
        self.folded = False
        self.all_in = False
        self.street_bet = 0
        self.total_committed = 0


@dataclass
class PlayerView:
    """Những gì một agent được phép thấy khi tới lượt."""

    seat: int
    street: str
    hole: list[Card]
    board: list[Card]
    stack: int
    street_bet: int
    to_call: int
    current_bet: int
    min_raise: int
    pot: int
    num_active: int   # số người chưa fold
    big_blind: int

    @property
    def min_raise_to(self) -> int:
        """Mức 'raise to' tối thiểu hợp lệ."""
        return self.current_bet + self.min_raise

    @property
    def max_raise_to(self) -> int:
        """Mức 'raise to' tối đa = all-in."""
        return self.street_bet + self.stack


@dataclass
class HandResult:
    board: list[Card]
    payouts: list[int]        # số chip mỗi ghế ĐƯỢC NHẬN từ pot (gross)
    net: list[int]            # thay đổi stack ròng so với đầu ván (payout - committed)
    final_stacks: list[int]
    log: list[str]


@dataclass
class _State:
    players: list[Player]
    button: int
    small_blind: int
    big_blind: int
    board: list[Card]
    log: list[str]


def _can_act(p: Player) -> bool:
    return (not p.folded) and (not p.all_in) and p.stack > 0


def _num_unfolded(players: list[Player]) -> int:
    return sum(1 for p in players if not p.folded)


def _order_from(start: int, n: int) -> list[int]:
    return [(start + k) % n for k in range(n)]


def _rotate_after(i: int, n: int) -> list[int]:
    return [(i + 1 + k) % n for k in range(n - 1)]


def _commit(p: Player, amount: int) -> int:
    """Bỏ `amount` chip vào pot (kẹp theo stack). Trả về số chip thực sự bỏ vào."""
    actual = min(amount, p.stack)
    p.stack -= actual
    p.street_bet += actual
    p.total_committed += actual
    if p.stack == 0:
        p.all_in = True
    return actual


def _pot_total(players: list[Player]) -> int:
    return sum(p.total_committed for p in players)


class _AgentProto:
    """Chỉ để gợi ý kiểu; agent thật ở agents.py cần có .name và .act(view)."""

    name: str

    def act(self, view: PlayerView) -> Action:  # pragma: no cover - protocol
        raise NotImplementedError


def _make_view(state: _State, i: int, street: str, current_bet: int, min_raise: int) -> PlayerView:
    p = state.players[i]
    return PlayerView(
        seat=i,
        street=street,
        hole=list(p.hole),
        board=list(state.board),
        stack=p.stack,
        street_bet=p.street_bet,
        to_call=current_bet - p.street_bet,
        current_bet=current_bet,
        min_raise=min_raise,
        pot=_pot_total(state.players),
        num_active=_num_unfolded(state.players),
        big_blind=state.big_blind,
    )


def _apply_action(state: _State, i: int, action: Action, current_bet: int,
                  min_raise: int, street: str) -> tuple[int, int, bool]:
    """Áp dụng hành động (đã được engine kẹp về hợp lệ). Trả về (current_bet, min_raise, raised)."""
    players = state.players
    p = players[i]
    to_call = current_bet - p.street_bet
    name = p.name

    atype = action.type
    # Chuẩn hóa cho bền: fold/call khi không có gì để theo -> check; check khi đang nợ -> call.
    if atype == ActionType.FOLD and to_call == 0:
        atype = ActionType.CHECK
    if atype == ActionType.CHECK and to_call > 0:
        atype = ActionType.CALL
    if atype == ActionType.CALL and to_call == 0:
        atype = ActionType.CHECK

    if atype == ActionType.FOLD:
        p.folded = True
        state.log.append(f"  {name} bỏ bài (fold)")
        return current_bet, min_raise, False

    if atype == ActionType.CHECK:
        state.log.append(f"  {name} check")
        return current_bet, min_raise, False

    if atype == ActionType.CALL:
        paid = _commit(p, to_call)
        tag = " (all-in)" if p.all_in else ""
        state.log.append(f"  {name} theo {paid}{tag}")
        return current_bet, min_raise, False

    # BET hoặc RAISE: amount = 'raise to' (tổng street_bet muốn đạt).
    target = action.amount
    max_to = p.street_bet + p.stack          # all-in
    min_to = current_bet + min_raise          # raise hợp lệ tối thiểu
    target = min(target, max_to)              # không vượt quá all-in
    if target < min_to:
        # Không đủ để raise đầy đủ. Nếu all-in thì cho phép (raise thiếu), nếu không -> chỉ call.
        if target >= max_to and max_to > current_bet:
            target = max_to                   # all-in thiếu, vẫn tăng cược
        else:
            paid = _commit(p, to_call)
            tag = " (all-in)" if p.all_in else ""
            state.log.append(f"  {name} theo {paid}{tag}")
            return current_bet, min_raise, False

    raise_size = target - current_bet
    paid = _commit(p, target - p.street_bet)
    new_current = p.street_bet                # = target (trừ khi all-in làm lệch, vẫn đúng vì commit kẹp)
    new_min_raise = max(min_raise, raise_size)
    verb = "cược" if current_bet == 0 else "tố lên"
    tag = " (all-in)" if p.all_in else ""
    state.log.append(f"  {name} {verb} tới {new_current} (+{paid}){tag}")
    return new_current, new_min_raise, True


def _run_betting(state: _State, agents: list, order: list[int],
                 current_bet: int, min_raise: int, street: str) -> None:
    """Chạy một vòng cược. Mutate state. current_bet/min_raise là cục bộ của street."""
    n = len(state.players)
    to_act = deque(i for i in order if _can_act(state.players[i]))

    while to_act:
        if _num_unfolded(state.players) == 1:
            break
        i = to_act.popleft()
        if not _can_act(state.players[i]):
            continue
        view = _make_view(state, i, street, current_bet, min_raise)
        action = agents[i].act(view)
        current_bet, min_raise, raised = _apply_action(
            state, i, action, current_bet, min_raise, street
        )
        if raised:
            # Mọi người còn hành động được (trừ người vừa tố) phải đáp lại.
            to_act = deque(j for j in _rotate_after(i, n) if _can_act(state.players[j]))


def _build_pots(players: list[Player]) -> tuple[list[tuple[int, list[int], list[int]]], dict[int, int]]:
    """Chia tổng đóng góp thành các lớp pot. Trả về (pots, refunds).

    pots: danh sách (amount, contributors, eligible) — eligible = contributor chưa fold.
    refunds: chip trả lại do cược thừa không ai theo (lớp chỉ có 1 người đóng).
    """
    n = len(players)
    levels = sorted({p.total_committed for p in players if p.total_committed > 0})
    pots: list[tuple[int, list[int], list[int]]] = []
    refunds: dict[int, int] = {}
    prev = 0
    for level in levels:
        contributors = [i for i in range(n) if players[i].total_committed >= level]
        amount = (level - prev) * len(contributors)
        if len(contributors) == 1:
            refunds[contributors[0]] = refunds.get(contributors[0], 0) + amount
        else:
            eligible = [i for i in contributors if not players[i].folded]
            pots.append((amount, contributors, eligible))
        prev = level
    return pots, refunds


def _settle(state: _State) -> list[int]:
    """Phân chia pot (gồm side-pot) cho người thắng. Trả về payout từng ghế."""
    players = state.players
    n = len(players)
    payouts = [0] * n

    pots, refunds = _build_pots(players)
    for i, amt in refunds.items():
        payouts[i] += amt
        if amt > 0:
            state.log.append(f"  Trả lại cược thừa cho {players[i].name}: {amt}")

    for amount, contributors, eligible in pots:
        if not eligible:
            # Cả lớp này đều fold -> trả lại đều cho người đóng góp (bảo toàn chip).
            share, rem = divmod(amount, len(contributors))
            for k, i in enumerate(contributors):
                payouts[i] += share + (1 if k < rem else 0)
            continue
        if len(eligible) == 1:
            winners = eligible
        else:
            scores = {i: evaluate(players[i].hole + state.board) for i in eligible}
            best = max(scores.values())
            winners = [i for i in eligible if scores[i] == best]
        share, rem = divmod(amount, len(winners))
        # Chip lẻ chia cho người thắng đầu tiên (gần button bên trái trước — đơn giản hóa).
        for k, i in enumerate(winners):
            payouts[i] += share + (1 if k < rem else 0)
        names = ", ".join(players[i].name for i in winners)
        if len(eligible) > 1:
            best_name = hand_rank_name(max(evaluate(players[i].hole + state.board) for i in eligible))
            state.log.append(f"  Pot {amount} -> {names} thắng ({best_name})")
        else:
            state.log.append(f"  Pot {amount} -> {names}")
    return payouts


def _blind_positions(button: int, n: int) -> tuple[int, int]:
    """(small_blind_pos, big_blind_pos). Heads-up: button chính là small blind."""
    if n == 2:
        return button, (button + 1) % n
    return (button + 1) % n, (button + 2) % n


def play_hand(
    players: list[Player],
    button: int,
    small_blind: int,
    big_blind: int,
    agents: list,
    rng: random.Random | None = None,
    verbose: bool = False,
) -> HandResult:
    """Chơi một ván Hold'em. Mutate `players` (stack thay đổi). Trả về HandResult.

    Chỉ những ghế có stack > 0 mới được chia bài và tham gia.
    """
    n = len(players)
    if n < 2:
        raise ValueError("Cần ít nhất 2 người chơi")
    rng = rng or random.Random()

    start_stacks = [p.stack for p in players]
    for p in players:
        p.reset_for_hand()

    state = _State(players, button, small_blind, big_blind, board=[], log=[])

    # Ai có chip mới được chơi.
    in_hand = [i for i in range(n) if players[i].stack > 0]
    if len(in_hand) < 2:
        raise ValueError("Cần ít nhất 2 người còn chip")

    # Chia 2 lá cho từng người tham gia.
    deck = Deck(rng=rng)
    deck.shuffle()
    for i in in_hand:
        players[i].hole = deck.deal(2)

    # Đặt blinds.
    sb_pos, bb_pos = _blind_positions(button, n)
    state.log.append(f"-- Ván mới | button=ghế{button} | SB={small_blind} BB={big_blind} --")
    _commit(players[sb_pos], small_blind)
    state.log.append(f"  {players[sb_pos].name} đặt small blind {players[sb_pos].street_bet}")
    _commit(players[bb_pos], big_blind)
    state.log.append(f"  {players[bb_pos].name} đặt big blind {players[bb_pos].street_bet}")

    current_bet = max(p.street_bet for p in players)
    min_raise = big_blind

    # --- PREFLOP ---
    preflop_start = button if n == 2 else (button + 3) % n
    _run_betting(state, agents, _order_from(preflop_start, n), current_bet, min_raise, "preflop")

    # --- FLOP, TURN, RIVER ---
    streets = [("flop", 3), ("turn", 1), ("river", 1)]
    postflop_start = (button + 1) % n
    for name, num_cards in streets:
        if _num_unfolded(players) <= 1:
            break
        state.board += deck.deal(num_cards)
        for p in players:
            p.street_bet = 0
        board_str = " ".join(str(c) for c in state.board)
        state.log.append(f"-- {name.upper()}: {board_str} --")
        # Nếu <=1 người còn có thể hành động (còn lại đều all-in) thì khỏi cược.
        if sum(1 for p in players if _can_act(p)) >= 2:
            _run_betting(state, agents, _order_from(postflop_start, n), 0, big_blind, name)

    # Nếu còn >1 người chưa fold mà board chưa đủ 5 lá (tất cả all-in sớm) -> lật nốt.
    if _num_unfolded(players) > 1 and len(state.board) < 5:
        state.board += deck.deal(5 - len(state.board))
        state.log.append(f"-- Lật nốt board: {' '.join(str(c) for c in state.board)} --")

    payouts = _settle(state)

    net = [payouts[i] - players[i].total_committed for i in range(n)]
    final_stacks = [players[i].stack + payouts[i] for i in range(n)]
    for i in range(n):
        players[i].stack = final_stacks[i]

    if verbose:
        for line in state.log:
            print(line)

    return HandResult(
        board=state.board,
        payouts=payouts,
        net=net,
        final_stacks=final_stacks,
        log=state.log,
    )
