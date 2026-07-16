# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Mục đích dự án

Học/nghiên cứu poker (Texas Hold'em) bằng code, ưu tiên **mã dễ hiểu để học** hơn
là tối ưu hiệu năng cực độ. Người dùng làm việc qua **terminal/CLI**, dùng tiếng Việt.
Comment và thông báo nên viết tiếng Việt để hỗ trợ học; tên hàm/biến giữ tiếng Anh
idiomatic. Core (card/evaluator/equity/simulate) chỉ dùng **thư viện chuẩn Python**
(>=3.11); chỉ phần lưu DB (`db.py`) cần `PyMySQL` — đừng thêm dependency khác trừ khi
thật cần và đã trao đổi.

## Môi trường & dịch vụ ngoài

- **Virtualenv `.venv`**: Homebrew Python bị "externally managed" (PEP 668), không cài
  global được. Dùng `.venv/bin/python` cho mọi lệnh cần `PyMySQL` (vd `poker simulate`
  có lưu DB). Các lệnh không đụng DB chạy bằng `python3` hệ thống cũng được.
- **MySQL qua Docker**: `docker compose up -d` (image `mysql:8.4`, container
  `learn_poker_mysql`, db/user/pass = `poker`). `db.py` đọc cấu hình từ env
  `POKER_DB_*` với mặc định khớp compose. Lệnh `simulate` tự tạo schema nếu chưa có
  và báo lỗi thân thiện (kèm gợi ý `docker compose up -d`) nếu DB chưa chạy.

## Lệnh thường dùng

```bash
python3 -m unittest discover -s tests        # chạy toàn bộ test
python3 -m unittest tests.test_equity -v     # chạy một module test
python3 -m poker equity --hands "As Kh" "Qd Qc" [--board "2d 7h"] [--trials N] [--seed S]
python3 -m poker eval "As Ks Qs Js Ts"       # đánh giá hạng tay bài
docker compose up -d                          # khởi động MySQL trước khi simulate có lưu DB
.venv/bin/python -m poker simulate --players 8 --hero "As Ah" --board "Kd 7c 2s Jh 9d" --trials 10000 --seed 42
.venv/bin/python -m poker simulate --players 7 --no-save   # ngẫu nhiên, không lưu DB
.venv/bin/python -m poker batch --hands 64 --trials 1000 --seed 1   # N ván random + thống kê
.venv/bin/python -m poker groups --per-group 20 --trials 800 --seed 1  # so sánh nhóm tay khởi đầu
```

Test equity dùng Monte Carlo nên **luôn truyền `seed`** và assert theo biên độ
(`delta`/`places`) để tránh flaky. Test evaluator thì xác định, assert chính xác.

## Kiến trúc

Gói `poker/` xếp tầng từ dưới lên, mỗi tầng chỉ phụ thuộc tầng dưới:

1. **`card.py`** — `Card` (frozen dataclass: `rank` 2..14 với A=14, `suit` trong `shdc`),
   `Deck` (loại trừ các lá đã biết qua `exclude=`, nhận `rng` để tái lập). `Card.parse`
   / `parse_cards` đọc chuỗi như `"As Kd"`.
2. **`evaluator.py`** — `evaluate(cards)` nhận 5-7 lá, trả về **tuple score so sánh
   trực tiếp** `(CATEGORY, *tiebreakers)` với CATEGORY là hằng `HIGH_CARD..STRAIGHT_FLUSH`
   (0..8). Đây là hợp đồng cốt lõi: `score_a > score_b` ⇔ tay a mạnh hơn. Với 6-7 lá,
   thử mọi tổ hợp `C(n,5)` rồi lấy `max`. Lưu ý sảnh "wheel" A-2-3-4-5 (A đóng vai 1).
3. **`equity.py`** — `equity(hands, ...)`: mọi tay đã biết, tổng `equity` ≈ 1.0.
   `equity_vs_field(hero, board, num_opponents, ...)`: chỉ biết bài hero, đối thủ bài
   ẩn được chia ngẫu nhiên mỗi ván — đo "tỉ lệ thắng chống cả bàn". Cả hai dùng
   `evaluate` chấm điểm, chia pot khi hòa, trả về `EquityResult` (`win`/`tie`/`equity`).
4. **`simulate.py`** — `simulate_hand(num_players, hero, board, ...)` cố định một runout
   rồi gọi `equity_vs_field` tại 4 mốc `STREETS` (preflop=0, flop=3, turn=4, river=5 lá
   board hiện ra). `hero`/`board` bỏ trống -> random; `board` có thể đưa **0..5 lá**,
   phần thiếu được random để runout luôn đủ 5 lá. Trả về `HandSimulation`.
5. **`batch.py`** — `run_batch(num_hands, num_players, trials, seed, workers)` chạy
   `num_hands` ván random (mỗi ván = `simulate_hand` không truyền hero/board), SONG SONG
   qua `ProcessPoolExecutor`. Để tái lập dù chạy song song, ván `idx` dùng
   `seed + idx*_SEED_STRIDE`. Worker `_run_one` phải ở cấp module (pickle được). Tổng hợp
   `StreetStats` (mean/std/min/p25/median/p75/max + histogram 10 ô) cho mỗi street.
6. **`groups.py`** — `classify_hand(2 lá) -> key` nhóm theo thứ tự ưu tiên trong
   `HAND_GROUPS` (đôi cao/trung/thấp, broadway suited/offsuit, suited connector,
   suited ace, ..., trash). `analyze_groups(...)` sinh `hands_per_group` tay/nhóm bằng
   rejection sampling rồi mô phỏng song song (board random), tổng hợp `StreetStats`
   theo (nhóm, street). Tái dùng `_street_stats`/`_SEED_STRIDE` của `batch.py`.
7. **`odds.py`** — TOÁN THUẦN (không mô phỏng, test tất định). `pot_odds_breakeven(P,C)`
   = `C/(P+C)`; `implied_odds(equity,P,C,implied)` trả `ImpliedOdds` (breakeven, EV pot
   odds, `extra_needed` = `(1−p)/p·C − P`, EV khi tính implied). CLI `implied` lấy equity
   từ `equity_vs_field` rồi gọi vào đây.
8. **`db.py`** — `save_simulation` -> `hand_simulations`(1 dòng/ván) + `street_equities`
   (4 dòng). `save_batch` -> `batch_runs` + `batch_street_stats` + `batch_street_histogram`.
   `save_groups` -> `group_runs` + `group_street_stats`. `init_schema` idempotent. Bài
   lưu chuỗi gọn không khoảng trắng, vd `"AsKh"`.
9. **`cli.py`** / **`__main__.py`** — phân tích đối số, gọi xuống các tầng trên. Lệnh
   `simulate`/`batch`/`groups` import `db` lazy (trong hàm) nên `--no-save` chạy được khi
   thiếu PyMySQL. Lệnh `implied` chỉ in, không lưu DB.

**Bất biến quan trọng:** mọi so sánh sức mạnh tay bài đều đi qua tuple score của
`evaluate`. Khi thêm hạng tay hoặc biến thể bài, giữ nguyên tính chất "tuple so sánh
được" này thay vì viết hàm so sánh riêng.

## Lộ trình (xem README.md)

Giai đoạn 1 (nền tảng: card/evaluator/equity/CLI) đã xong. Tiếp theo: Giai đoạn 2 —
game engine (blinds, vòng cược, pot/side-pot, showdown); rồi Giai đoạn 3 — bot/AI.
Code mới của các giai đoạn sau nên tái dùng `evaluate`/`Deck` ở Giai đoạn 1.

## Lộ trình học poker của người dùng (7 tầng kỹ năng)

Dự án phục vụ việc học poker theo 7 tầng, tính năng mới nên gắn với tầng tương ứng:

1. **Preflop kỷ luật** — range theo vị trí; đo bằng lệnh `groups` (so sánh nhóm tay
   khởi đầu).
2. **Toán phản xạ** — pot odds, outs, implied odds; luyện bằng vòng lặp "đoán → kiểm
   chứng bằng `poker equity`"; công thức trong `odds.py`.
3. **Tư duy range** — phân tích range vs range thay vì tay đơn lẻ; nền tảng là
   `equity`/`equity_vs_field`.
4. **GTO làm khung** — Nash equilibrium, alpha `B/(P+B)`, MDF `P/(P+B)`, tỉ lệ bluff
   `B/(P+2B)`, nguyên lý bàng quan (indifference); hướng mở rộng tự nhiên: thêm các
   hàm này vào `odds.py` (toán thuần, test tất định).
5. **Khai thác (exploitative)** — lệch khỏi GTO theo lỗi hệ thống của đối thủ.
6. **Vòng lặp review** — chơi → ghi lại → review nguội; `simulate` (equity qua 4 street)
   và game engine Giai đoạn 2 phục vụ tầng này.
7. **Bankroll & tâm lý** — variance khổng lồ (thấy được qua `batch` với std/histogram);
   đánh giá theo chất lượng quyết định, không theo kết quả.

Hướng Giai đoạn 3 (bot/AI) đã trao đổi: Kuhn Poker + CFR để tự học Nash equilibrium.
