"""Giao diện dòng lệnh (CLI) cho learn_poker.

Ví dụ:
    # Tính equity heads-up giữa AK và QQ
    python -m poker equity --hands "As Kh" "Qd Qc"

    # Có board flop sẵn, mô phỏng 100k ván
    python -m poker equity --hands "As Kh" "Qd Qc" --board "2d 7h Tc" --trials 100000

    # Đánh giá hạng một tay 7 lá
    python -m poker eval "As Ks Qs Js Ts 2h 3d"
"""

from __future__ import annotations

import argparse
import sys

from .batch import run_batch
from .card import parse_cards
from .equity import equity, equity_vs_field
from .evaluator import evaluate, hand_rank_name
from .groups import HAND_GROUPS, analyze_groups, group_label
from .odds import implied_odds
from .simulate import simulate_hand


def _cmd_equity(args: argparse.Namespace) -> int:
    hands = [parse_cards(h) for h in args.hands]
    for i, hand in enumerate(hands):
        if len(hand) != 2:
            print(f"Tay #{i + 1} phải có đúng 2 lá", file=sys.stderr)
            return 1
    board = parse_cards(args.board) if args.board else []

    results = equity(hands, board=board, trials=args.trials, seed=args.seed)
    print(f"Mô phỏng {args.trials:,} ván" + (f"  | board: {args.board}" if args.board else ""))
    for hand, hand_str, res in zip(hands, args.hands, results):
        cards = " ".join(str(c) for c in hand)
        print(f"  {hand_str:<10} {cards:<10}  ->  {res}")
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    cards = parse_cards(args.cards)
    score = evaluate(cards)
    cards_str = " ".join(str(c) for c in cards)
    print(f"{cards_str}  ->  {hand_rank_name(score)}  (score={score})")
    return 0


def _cmd_simulate(args: argparse.Namespace) -> int:
    hero = parse_cards(args.hero) if args.hero else None
    board = parse_cards(args.board) if args.board else None

    sim = simulate_hand(
        num_players=args.players,
        hero=hero,
        board=board,
        trials=args.trials,
        seed=args.seed,
    )

    print(f"Bàn {sim.num_players} người | hero: {sim.cards_str(sim.hero)} "
          f"| runout board: {sim.cards_str(sim.board)} | {sim.trials:,} ván/street")
    print(f"  {'street':<8} {'board':<14} {'equity':>8} {'win':>8} {'tie':>7}")
    for s in sim.streets:
        board_str = sim.cards_str(s.board_shown) or "—"
        print(f"  {s.street:<8} {board_str:<14} "
              f"{s.result.equity:>7.2%} {s.result.win:>7.2%} {s.result.tie:>6.2%}")

    if args.no_save:
        return 0

    # Lưu vào MySQL. Nếu DB chưa chạy thì báo lỗi rõ ràng thay vì stack trace.
    try:
        from . import db
        conn = db.connect()
        try:
            db.init_schema(conn)
            sim_id = db.save_simulation(conn, sim)
            print(f"\nĐã lưu vào MySQL: hand_simulations.id = {sim_id}")
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 — gom mọi lỗi kết nối/driver để báo thân thiện
        print(f"\n[!] Không lưu được vào DB: {exc}", file=sys.stderr)
        print("    Khởi động DB bằng:  docker compose up -d   "
              "(hoặc thêm --no-save để bỏ qua lưu)", file=sys.stderr)
        return 2
    return 0


def _cmd_batch(args: argparse.Namespace) -> int:
    batch = run_batch(
        num_hands=args.hands,
        num_players=args.players,
        trials=args.trials,
        seed=args.seed,
        workers=args.workers,
    )

    print(f"Batch: {batch.num_hands:,} ván random | bàn {batch.num_players} người "
          f"| {batch.trials:,} trials/street")

    # Bảng thống kê equity theo street.
    print(f"\n  {'street':<8} {'mean':>7} {'std':>6} {'min':>7} {'p25':>7} "
          f"{'median':>7} {'p75':>7} {'max':>7}")
    for st in batch.stats:
        print(f"  {st.street:<8} {st.mean:>6.2%} {st.std:>5.2%} {st.minimum:>6.2%} "
              f"{st.p25:>6.2%} {st.median:>6.2%} {st.p75:>6.2%} {st.maximum:>6.2%}")

    # Histogram phân phối equity cho mỗi street.
    print("\nPhân phối equity (mỗi █ ~ số ván trong khoảng):")
    for st in batch.stats:
        peak = max((cnt for _, _, cnt in st.histogram), default=1) or 1
        print(f"\n  ── {st.street} ──  mean={st.mean:.2%}  n={st.n}")
        for lo, hi, cnt in st.histogram:
            bar = "█" * round(cnt / peak * 30)
            print(f"    {lo:>4.0%}-{hi:<4.0%} | {bar} {cnt}")

    if args.no_save:
        return 0

    try:
        from . import db
        conn = db.connect()
        try:
            db.init_schema(conn)
            batch_id = db.save_batch(conn, batch)
            print(f"\nĐã lưu vào MySQL: batch_runs.id = {batch_id}")
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        print(f"\n[!] Không lưu được vào DB: {exc}", file=sys.stderr)
        print("    Khởi động DB bằng:  docker compose up -d   "
              "(hoặc thêm --no-save để bỏ qua lưu)", file=sys.stderr)
        return 2
    return 0


def _cmd_groups(args: argparse.Namespace) -> int:
    result = analyze_groups(
        hands_per_group=args.per_group,
        num_players=args.players,
        trials=args.trials,
        seed=args.seed,
        workers=args.workers,
    )

    print(f"So sánh nhóm tay khởi đầu | {args.per_group} tay/nhóm | bàn {args.players} người "
          f"| {args.trials:,} trials/street")

    streets = ["preflop", "flop", "turn", "river"]
    # Gom StreetStats theo street cho từng nhóm; xếp các nhóm theo equity preflop giảm dần.
    rows = [(key, {s.street: s for s in result.stats[key]}) for key in result.categories]
    rows.sort(key=lambda r: r[1]["preflop"].mean, reverse=True)

    header = f"  {'nhóm':<22}" + "".join(f"{n:>9}" for n in streets) + f"{'river σ':>9}"
    print("\n" + header)
    for key, st in rows:
        means = "".join(f"{st[n].mean:>9.2%}" for n in streets)
        print(f"  {group_label(key):<22}{means}{st['river'].std:>9.2%}")

    print("\n  (river σ = độ lệch chuẩn ở river: càng lớn -> equity càng phân tán / nhiều biến động)")

    if args.no_save:
        return 0

    try:
        from . import db
        conn = db.connect()
        try:
            db.init_schema(conn)
            run_id = db.save_groups(conn, result)
            print(f"\nĐã lưu vào MySQL: group_runs.id = {run_id}")
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        print(f"\n[!] Không lưu được vào DB: {exc}", file=sys.stderr)
        print("    Khởi động DB bằng:  docker compose up -d   "
              "(hoặc thêm --no-save để bỏ qua lưu)", file=sys.stderr)
        return 2
    return 0


def _cmd_implied(args: argparse.Namespace) -> int:
    hero = parse_cards(args.hero)
    if len(hero) != 2:
        print("Hero phải có đúng 2 lá", file=sys.stderr)
        return 1
    board = parse_cards(args.board) if args.board else []
    opponents = args.opponents if args.opponents is not None else args.players - 1
    if opponents < 1:
        print("Cần ít nhất 1 đối thủ", file=sys.stderr)
        return 1

    eq = equity_vs_field(hero, board, num_opponents=opponents,
                         trials=args.trials, seed=args.seed)
    odds = implied_odds(eq.equity, args.pot, args.call, implied=args.implied)

    board_str = " ".join(str(c) for c in board) or "—"
    hero_str = " ".join(str(c) for c in hero)
    print(f"Hero: {hero_str} | board: {board_str} | đối thủ: {opponents} "
          f"| {args.trials:,} trials")
    print(f"  Equity (xác suất thắng):     {odds.equity:7.2%}")
    print(f"  Pot odds (bỏ {args.call:g} ăn pot {args.pot:g}): "
          f"cần equity ≥ {odds.breakeven:.2%}")

    if odds.profitable_now:
        print(f"  → Call ĐÃ +EV theo pot odds (dư {odds.equity - odds.breakeven:+.2%} equity). "
              f"EV = {odds.ev_pot_odds:+.2f} chip")
    else:
        print(f"  → Call -EV theo pot odds (thiếu {odds.breakeven - odds.equity:.2%} equity). "
              f"EV = {odds.ev_pot_odds:+.2f} chip")
        print(f"  Implied odds: cần móc thêm tối thiểu ≈ {odds.extra_needed:.1f} chip "
              f"ở các street sau để hòa vốn.")

    if odds.ev_with_implied is not None:
        verdict = "NÊN call" if odds.ev_with_implied > 0 else "vẫn -EV, nên fold"
        print(f"  Nếu kỳ vọng ăn thêm {args.implied:g} chip: "
              f"EV = {odds.ev_with_implied:+.2f} chip → {verdict}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="poker", description="Học poker bằng code — CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_eq = sub.add_parser("equity", help="Tính equity (Monte Carlo) giữa các tay bài")
    p_eq.add_argument("--hands", nargs="+", required=True, metavar="HAND",
                      help='Mỗi tay 2 lá trong dấu nháy, ví dụ: --hands "As Kh" "Qd Qc"')
    p_eq.add_argument("--board", default="", help='Lá chung đã lật, ví dụ: "2d 7h Tc"')
    p_eq.add_argument("--trials", type=int, default=20_000, help="Số ván mô phỏng (mặc định 20000)")
    p_eq.add_argument("--seed", type=int, default=None, help="Seed ngẫu nhiên để lặp lại kết quả")
    p_eq.set_defaults(func=_cmd_equity)

    p_ev = sub.add_parser("eval", help="Đánh giá hạng một tay 5-7 lá")
    p_ev.add_argument("cards", help='Các lá bài, ví dụ: "As Ks Qs Js Ts"')
    p_ev.set_defaults(func=_cmd_eval)

    p_sim = sub.add_parser(
        "simulate",
        help="Mô phỏng 1 ván: equity của hero qua preflop/flop/turn/river, lưu vào MySQL",
    )
    p_sim.add_argument("--players", type=int, default=8, help="Số người chơi (mặc định 8)")
    p_sim.add_argument("--hero", default="", help='Bài hero, ví dụ "As Kh" (mặc định chia ngẫu nhiên)')
    p_sim.add_argument("--board", default="", help='Board 0-5 lá; phần thiếu sẽ random. Vd flop "2d 7h Tc" -> turn+river random. Bỏ trống -> random hết')
    p_sim.add_argument("--trials", type=int, default=10_000, help="Số ván mô phỏng mỗi street (mặc định 10000)")
    p_sim.add_argument("--seed", type=int, default=None, help="Seed để tái lập kết quả")
    p_sim.add_argument("--no-save", action="store_true", help="Không lưu vào DB, chỉ in ra")
    p_sim.set_defaults(func=_cmd_simulate)

    p_batch = sub.add_parser(
        "batch",
        help="Chạy N ván random, thống kê equity trung bình + phân phối theo street",
    )
    p_batch.add_argument("--hands", type=int, default=50, help="Số ván random (mặc định 50)")
    p_batch.add_argument("--players", type=int, default=8, help="Số người chơi (mặc định 8)")
    p_batch.add_argument("--trials", type=int, default=1_000,
                         help="Số mô phỏng mỗi street MỖI ván (mặc định 1000)")
    p_batch.add_argument("--seed", type=int, default=None, help="Seed để tái lập kết quả")
    p_batch.add_argument("--workers", type=int, default=None,
                         help="Số tiến trình song song (mặc định = số CPU)")
    p_batch.add_argument("--no-save", action="store_true", help="Không lưu vào DB, chỉ in ra")
    p_batch.set_defaults(func=_cmd_batch)

    p_grp = sub.add_parser(
        "groups",
        help="So sánh equity các NHÓM tay khởi đầu (đôi cao, suited connector, rác...)",
    )
    p_grp.add_argument("--per-group", type=int, default=12, help="Số tay mỗi nhóm (mặc định 12)")
    p_grp.add_argument("--players", type=int, default=8, help="Số người chơi (mặc định 8)")
    p_grp.add_argument("--trials", type=int, default=600,
                       help="Số mô phỏng mỗi street MỖI tay (mặc định 600)")
    p_grp.add_argument("--seed", type=int, default=None, help="Seed để tái lập kết quả")
    p_grp.add_argument("--workers", type=int, default=None,
                       help="Số tiến trình song song (mặc định = số CPU)")
    p_grp.add_argument("--no-save", action="store_true", help="Không lưu vào DB, chỉ in ra")
    p_grp.set_defaults(func=_cmd_groups)

    p_imp = sub.add_parser(
        "implied",
        help="Tính pot odds & implied odds cho một quyết định call (dựa trên equity thực)",
    )
    p_imp.add_argument("--hero", required=True, help='Bài hero, ví dụ "9h 8h"')
    p_imp.add_argument("--board", default="", help='Board hiện tại, ví dụ "Kh 7h 2c" (bỏ trống = preflop)')
    p_imp.add_argument("--players", type=int, default=8, help="Số người chơi (mặc định 8)")
    p_imp.add_argument("--opponents", type=int, default=None,
                       help="Số đối thủ còn lại trong pot (ưu tiên hơn --players nếu đặt)")
    p_imp.add_argument("--pot", type=float, required=True, help="Pot hiện tại (chip)")
    p_imp.add_argument("--call", type=float, required=True, help="Số chip phải bỏ ra để call")
    p_imp.add_argument("--implied", type=float, default=None,
                       help="Số chip kỳ vọng móc thêm khi ăn bài (để tính EV thực tế)")
    p_imp.add_argument("--trials", type=int, default=20_000, help="Số mô phỏng tính equity (mặc định 20000)")
    p_imp.add_argument("--seed", type=int, default=None, help="Seed để tái lập kết quả")
    p_imp.set_defaults(func=_cmd_implied)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
