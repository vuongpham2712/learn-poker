"""Lưu kết quả mô phỏng vào MySQL (chạy bằng Docker).

Cấu hình kết nối đọc từ biến môi trường, mặc định khớp với docker-compose.yml:
    POKER_DB_HOST=127.0.0.1  POKER_DB_PORT=3306
    POKER_DB_USER=poker      POKER_DB_PASSWORD=poker
    POKER_DB_NAME=poker

Lược đồ (tạo tự động nếu chưa có):
    hand_simulations  — mỗi ván mô phỏng là 1 dòng (hero, board, số người, trials...)
    street_equities   — equity tại từng street, tham chiếu về hand_simulations
"""

from __future__ import annotations

import os

import pymysql

from .batch import BatchResult
from .groups import GroupResult
from .simulate import HandSimulation

_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS hand_simulations (
        id           BIGINT AUTO_INCREMENT PRIMARY KEY,
        created_at   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
        num_players  INT         NOT NULL,
        hero_cards   VARCHAR(8)  NOT NULL,
        board        VARCHAR(20) NOT NULL,
        trials       INT         NOT NULL,
        seed         BIGINT      NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS street_equities (
        id            BIGINT AUTO_INCREMENT PRIMARY KEY,
        simulation_id BIGINT NOT NULL,
        street        ENUM('preflop','flop','turn','river') NOT NULL,
        board_shown   VARCHAR(20) NOT NULL,
        win           DOUBLE NOT NULL,
        tie           DOUBLE NOT NULL,
        equity        DOUBLE NOT NULL,
        CONSTRAINT fk_sim FOREIGN KEY (simulation_id)
            REFERENCES hand_simulations(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS batch_runs (
        id           BIGINT AUTO_INCREMENT PRIMARY KEY,
        created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        num_hands    INT      NOT NULL,
        num_players  INT      NOT NULL,
        trials       INT      NOT NULL,
        seed         BIGINT   NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS batch_street_stats (
        id        BIGINT AUTO_INCREMENT PRIMARY KEY,
        batch_id  BIGINT NOT NULL,
        street    ENUM('preflop','flop','turn','river') NOT NULL,
        n         INT    NOT NULL,
        mean_eq   DOUBLE NOT NULL,
        std_eq    DOUBLE NOT NULL,
        min_eq    DOUBLE NOT NULL,
        p25_eq    DOUBLE NOT NULL,
        median_eq DOUBLE NOT NULL,
        p75_eq    DOUBLE NOT NULL,
        max_eq    DOUBLE NOT NULL,
        CONSTRAINT fk_batch_stats FOREIGN KEY (batch_id)
            REFERENCES batch_runs(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS batch_street_histogram (
        id        BIGINT AUTO_INCREMENT PRIMARY KEY,
        batch_id  BIGINT NOT NULL,
        street    ENUM('preflop','flop','turn','river') NOT NULL,
        bucket_lo DOUBLE NOT NULL,
        bucket_hi DOUBLE NOT NULL,
        cnt       INT    NOT NULL,
        CONSTRAINT fk_batch_hist FOREIGN KEY (batch_id)
            REFERENCES batch_runs(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS group_runs (
        id              BIGINT AUTO_INCREMENT PRIMARY KEY,
        created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        hands_per_group INT      NOT NULL,
        num_players     INT      NOT NULL,
        trials          INT      NOT NULL,
        seed            BIGINT   NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS group_street_stats (
        id        BIGINT AUTO_INCREMENT PRIMARY KEY,
        run_id    BIGINT      NOT NULL,
        category  VARCHAR(32) NOT NULL,
        street    ENUM('preflop','flop','turn','river') NOT NULL,
        n         INT    NOT NULL,
        mean_eq   DOUBLE NOT NULL,
        std_eq    DOUBLE NOT NULL,
        min_eq    DOUBLE NOT NULL,
        p25_eq    DOUBLE NOT NULL,
        median_eq DOUBLE NOT NULL,
        p75_eq    DOUBLE NOT NULL,
        max_eq    DOUBLE NOT NULL,
        CONSTRAINT fk_group_stats FOREIGN KEY (run_id)
            REFERENCES group_runs(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
]


def db_config() -> dict:
    return {
        "host": os.getenv("POKER_DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("POKER_DB_PORT", "3306")),
        "user": os.getenv("POKER_DB_USER", "poker"),
        "password": os.getenv("POKER_DB_PASSWORD", "poker"),
        "database": os.getenv("POKER_DB_NAME", "poker"),
    }


def connect() -> pymysql.connections.Connection:
    """Mở kết nối MySQL (autocommit). Ném lỗi nếu DB chưa chạy."""
    return pymysql.connect(autocommit=True, charset="utf8mb4", **db_config())


def init_schema(conn) -> None:
    with conn.cursor() as cur:
        for ddl in _SCHEMA:
            cur.execute(ddl)


def _cards_to_str(cards) -> str:
    # Lưu ở dạng "AsKh" / "2d7hTc" — gọn, không khoảng trắng, dễ truy vấn.
    from .card import RANK_CHARS

    return "".join(f"{RANK_CHARS[c.rank]}{c.suit}" for c in cards)


def save_simulation(conn, sim: HandSimulation) -> int:
    """Lưu một HandSimulation. Trả về id của dòng hand_simulations vừa tạo."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO hand_simulations (num_players, hero_cards, board, trials, seed)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                sim.num_players,
                _cards_to_str(sim.hero),
                _cards_to_str(sim.board),
                sim.trials,
                sim.seed,
            ),
        )
        sim_id = cur.lastrowid

        cur.executemany(
            """
            INSERT INTO street_equities
                (simulation_id, street, board_shown, win, tie, equity)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    sim_id,
                    s.street,
                    _cards_to_str(s.board_shown),
                    s.result.win,
                    s.result.tie,
                    s.result.equity,
                )
                for s in sim.streets
            ],
        )
    return sim_id


def save_batch(conn, batch: BatchResult) -> int:
    """Lưu một BatchResult: 1 dòng batch_runs + thống kê & histogram theo street.

    Trả về id của dòng batch_runs vừa tạo.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO batch_runs (num_hands, num_players, trials, seed)
            VALUES (%s, %s, %s, %s)
            """,
            (batch.num_hands, batch.num_players, batch.trials, batch.seed),
        )
        batch_id = cur.lastrowid

        cur.executemany(
            """
            INSERT INTO batch_street_stats
                (batch_id, street, n, mean_eq, std_eq, min_eq, p25_eq, median_eq, p75_eq, max_eq)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (batch_id, st.street, st.n, st.mean, st.std, st.minimum,
                 st.p25, st.median, st.p75, st.maximum)
                for st in batch.stats
            ],
        )

        cur.executemany(
            """
            INSERT INTO batch_street_histogram (batch_id, street, bucket_lo, bucket_hi, cnt)
            VALUES (%s, %s, %s, %s, %s)
            """,
            [
                (batch_id, st.street, lo, hi, cnt)
                for st in batch.stats
                for (lo, hi, cnt) in st.histogram
            ],
        )
    return batch_id


def save_groups(conn, result: GroupResult) -> int:
    """Lưu một GroupResult: 1 dòng group_runs + thống kê theo (nhóm, street)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO group_runs (hands_per_group, num_players, trials, seed)
            VALUES (%s, %s, %s, %s)
            """,
            (result.hands_per_group, result.num_players, result.trials, result.seed),
        )
        run_id = cur.lastrowid

        cur.executemany(
            """
            INSERT INTO group_street_stats
                (run_id, category, street, n, mean_eq, std_eq, min_eq, p25_eq, median_eq, p75_eq, max_eq)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (run_id, key, st.street, st.n, st.mean, st.std, st.minimum,
                 st.p25, st.median, st.p75, st.maximum)
                for key in result.categories
                for st in result.stats[key]
            ],
        )
    return run_id
