# learn_poker

Project học cách chơi **poker (Texas Hold'em)** bằng code — đi từ toán xác suất nền
tảng đến game engine và AI. Chỉ dùng **thư viện chuẩn của Python** (không cần cài gì
cho Giai đoạn 1).

## Bắt đầu nhanh

```bash
# Tính equity (xác suất thắng) heads-up: AK vs QQ
python3 -m poker equity --hands "As Kh" "Qd Qc" --trials 50000

# Có board flop sẵn
python3 -m poker equity --hands "As Kh" "Qd Qc" --board "2d 7h Tc"

# Đánh giá hạng một tay 5-7 lá
python3 -m poker eval "As Ks Qs Js Ts 2h 3d"

# Chạy test
python3 -m unittest discover -s tests
```

## Mô phỏng 1 ván & lưu vào MySQL

Theo dõi equity của một tay bài qua **preflop → flop → turn → river** trên bàn 7-8
người (đối thủ bài ẩn ngẫu nhiên), rồi lưu kết quả vào MySQL.

```bash
# 1) Khởi động MySQL (Docker). Dữ liệu nằm trong volume, không mất khi tắt container.
docker compose up -d

# 2) Cài driver MySQL trong virtualenv (Homebrew Python không cho cài global).
python3 -m venv .venv
.venv/bin/pip install PyMySQL

# 3) Chạy mô phỏng và lưu DB (dùng python trong .venv vì cần PyMySQL).
.venv/bin/python -m poker simulate --players 8 --hero "As Ah" \
    --board "Kd 7c 2s Jh 9d" --trials 10000 --seed 42

# Board RANDOM: bỏ --board (hoặc bỏ cả --hero) để chia ngẫu nhiên.
.venv/bin/python -m poker simulate --players 7 --trials 5000 --no-save

# Board MỘT PHẦN: cố định flop, random turn+river (đưa 0-5 lá đều được).
.venv/bin/python -m poker simulate --hero "As Ah" --board "Kd 7c 2s" --trials 5000 --no-save
```

Xem lại dữ liệu đã lưu:

```bash
docker exec learn_poker_mysql mysql -upoker -ppoker poker -e \
  "SELECT simulation_id, street, board_shown, ROUND(equity*100,2) eq_pct
   FROM street_equities ORDER BY id;"
```

Cấu hình kết nối qua biến môi trường (mặc định khớp `docker-compose.yml`):
`POKER_DB_HOST`, `POKER_DB_PORT`, `POKER_DB_USER`, `POKER_DB_PASSWORD`, `POKER_DB_NAME`.

> Hiệu năng: evaluator thuần Python nên `--trials` cao + nhiều người chơi sẽ chậm.
> 10000 trials/street cho bàn 8 người mất vài chục giây. Giảm `--trials` khi cần nhanh.

## Chạy hàng loạt N ván & thống kê (nghiên cứu)

Lấy mẫu nhiều ván random để xem equity trung bình + **phân phối** theo street. Các ván
độc lập nên chạy **song song nhiều CPU** (mặc định dùng hết số core).

```bash
# 64 ván random, bàn 8 người, lưu thống kê vào MySQL
.venv/bin/python -m poker batch --hands 64 --players 8 --trials 1000 --seed 1

# Xem nhanh, không lưu DB
python3 -m poker batch --hands 30 --trials 800 --no-save
```

In ra: bảng thống kê (mean/std/min/p25/median/p75/max) + histogram ASCII cho mỗi street.
Lưu DB ở 3 bảng: `batch_runs`, `batch_street_stats`, `batch_street_histogram`.

Quan sát thú vị: trung bình equity preflop ≈ `1/số_người` (tay random), nhưng **độ lệch
chuẩn tăng dần** từ preflop → river — equity "phân cực": tới river hoặc ăn lớn hoặc hỏng.

## So sánh nhóm tay khởi đầu

Phân loại mỗi tay 2 lá thành nhóm (đôi cao, suited connector, broadway, rác...) rồi so
sánh phân phối equity. Mỗi nhóm được lấy **số mẫu bằng nhau** để so công bằng.

```bash
.venv/bin/python -m poker groups --per-group 20 --players 8 --trials 800 --seed 1
python3 -m poker groups --per-group 10 --trials 500 --no-save   # xem nhanh
```

In bảng equity trung bình theo street cho từng nhóm (xếp theo equity preflop), kèm độ
lệch chuẩn river. Lưu DB: `group_runs`, `group_street_stats`.

Nhóm phân loại (xem `poker/groups.py`): `premium_pair` (AA-QQ), `medium_pair` (JJ-88),
`low_pair` (77-22), `suited_broadway`, `offsuit_broadway`, `suited_connector`,
`suited_ace` (Axs), `suited_other`, `offsuit_connector`, `trash`.

> Kết quả tái hiện đúng bảng xếp hạng tay khởi đầu kinh điển: đôi cao > đôi trung >
> broadway > ... > rác. Lưu ý suited connector có equity thô thấp khi bàn đông — giá trị
> thật của chúng nằm ở khả năng "ăn lớn" (implied odds), không phải equity preflop.

## Pot odds & implied odds (quyết định call/fold)

Tính equity thực của tay bạn ở board hiện tại rồi so với giá phải trả để call. Nếu pot
odds chưa đủ, tool cho biết cần "móc thêm" bao nhiêu chip ở street sau để call có lời.

```bash
# Flush draw, bàn 8 người, pot 100, phải call 60, kỳ vọng ăn thêm 120 nếu trúng
python3 -m poker implied --hero "9h 8h" --board "Kh 7h 2c" \
    --players 8 --pot 100 --call 60 --implied 120
```

Mô hình: `EV = p·(P + X) − (1−p)·C` với `p`=equity, `P`=pot, `C`=call, `X`=tiền móc thêm.
Hòa vốn pot odds khi `p = C/(P+C)`; nếu thiếu, cần `X ≥ (1−p)/p·C − P`. Dùng `--opponents`
để chỉ định số người còn lại trong pot (thay cho `--players`). Lệnh này chỉ in, không lưu DB.

Quy ước lá bài: rank `2-9 T J Q K A`, suit `s h d c`. Ví dụ `As` = Át bích, `Td` = 10 rô.

## Lộ trình

- [x] **Giai đoạn 1 — Nền tảng**
  - [x] `poker/card.py` — biểu diễn lá bài & bộ bài
  - [x] `poker/evaluator.py` — đánh giá tay 5-7 lá, trả về score so sánh được
  - [x] `poker/equity.py` — equity Monte Carlo (`equity`, `equity_vs_field` vs bài ẩn)
  - [x] `poker/simulate.py` — mô phỏng 1 ván qua 4 street
  - [x] `poker/batch.py` — chạy N ván random (song song) + thống kê & phân phối
  - [x] `poker/groups.py` — phân loại tay khởi đầu & so sánh equity giữa các nhóm
  - [x] `poker/odds.py` — pot odds & implied odds (toán quyết định call/fold)
  - [x] `poker/db.py` + `docker-compose.yml` — lưu kết quả vào MySQL (Docker)
  - [x] `poker/cli.py` — CLI (`equity`, `eval`, `simulate`, `batch`, `groups`, `implied`)
- [ ] **Giai đoạn 2 — Game Engine**
  - [ ] Mô phỏng đầy đủ một ván: blinds, các vòng cược, pot & side-pot, showdown
  - [ ] Vòng lặp game cho phép chơi qua terminal
- [ ] **Giai đoạn 3 — AI / Bot**
  - [ ] Bot rule-based (tight/aggressive)
  - [ ] Bot tính pot odds & outs
  - [ ] Bot theo range / khái niệm GTO; mô phỏng đối kháng nhiều bot

## Khái niệm poker học được qua từng module

- **Hand ranking** (evaluator): vì sao một tay mạnh/yếu, cách so kicker, sảnh "wheel" A-2-3-4-5.
- **Equity** (equity): trực giác xác suất — AK vs QQ là coinflip ~43/57; AA áp đảo KK ~82/18.
- **Pot odds / outs** (sắp tới): khi nào theo cược là có lời về kỳ vọng.
- **Ranges & GTO** (sắp tới): suy nghĩ theo *tập* tay bài thay vì một tay cụ thể.
