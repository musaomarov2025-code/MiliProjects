"""SQLite-слой: пользователи, задания, выполненные задания, рефералы."""
import sqlite3
from datetime import datetime, timezone

from config import DB_PATH, POINTS_PER_TASK, REFERRAL_PERCENT, START_BONUS

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id      INTEGER PRIMARY KEY,
    username     TEXT,
    first_name   TEXT,
    balance      INTEGER NOT NULL DEFAULT 0,
    earned_total INTEGER NOT NULL DEFAULT 0,
    referrer_id  INTEGER,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    title     TEXT NOT NULL,
    reward    INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS completed (
    user_id     INTEGER NOT NULL,
    task_id     INTEGER NOT NULL,
    completed_at TEXT NOT NULL,
    UNIQUE (user_id, task_id)
);

CREATE TABLE IF NOT EXISTS ref_bonus (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    referrer_id INTEGER NOT NULL,
    from_user_id INTEGER NOT NULL,
    amount    INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
"""

DEFAULT_TASKS = [
    ("Подписаться на канал MoonUp", POINTS_PER_TASK),
    ("Пригласить друга по реферальной ссылке", POINTS_PER_TASK),
    ("Ответить на вопрос дня", POINTS_PER_TASK),
]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"] == 0:
            conn.executemany(
                "INSERT INTO tasks (title, reward) VALUES (?, ?)", DEFAULT_TASKS
            )


def get_user(user_id: int):
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()


def register_user(user_id: int, username: str | None, first_name: str | None,
                  referrer_id: int | None = None) -> bool:
    """Создаёт пользователя. Возвращает True, если он новый."""
    if get_user(user_id):
        return False
    if referrer_id == user_id:
        referrer_id = None
    if referrer_id and not get_user(referrer_id):
        referrer_id = None

    with connect() as conn:
        conn.execute(
            "INSERT INTO users (user_id, username, first_name, balance, earned_total,"
            " referrer_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, username, first_name, START_BONUS, START_BONUS, referrer_id, now()),
        )
    return True


def active_tasks():
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM tasks WHERE is_active = 1 ORDER BY id"
        ).fetchall()


def is_completed(user_id: int, task_id: int) -> bool:
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM completed WHERE user_id = ? AND task_id = ?",
            (user_id, task_id),
        ).fetchone()
    return row is not None


def complete_task(user_id: int, task_id: int) -> int:
    """Отмечает задание выполненным и начисляет очки.

    Возвращает начисленную сумму (0, если задание уже было выполнено).
    """
    with connect() as conn:
        task = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND is_active = 1", (task_id,)
        ).fetchone()
        if task is None:
            return 0

        already = conn.execute(
            "SELECT 1 FROM completed WHERE user_id = ? AND task_id = ?",
            (user_id, task_id),
        ).fetchone()
        if already:
            return 0

        reward = int(task["reward"])
        conn.execute(
            "INSERT INTO completed (user_id, task_id, completed_at) VALUES (?, ?, ?)",
            (user_id, task_id, now()),
        )
        conn.execute(
            "UPDATE users SET balance = balance + ?, earned_total = earned_total + ?"
            " WHERE user_id = ?",
            (reward, reward, user_id),
        )

        # Реферальные 10% от заработка реферала
        user = conn.execute(
            "SELECT referrer_id FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if user and user["referrer_id"]:
            bonus = reward * REFERRAL_PERCENT // 100
            if bonus > 0:
                conn.execute(
                    "UPDATE users SET balance = balance + ?,"
                    " earned_total = earned_total + ? WHERE user_id = ?",
                    (bonus, bonus, user["referrer_id"]),
                )
                conn.execute(
                    "INSERT INTO ref_bonus (referrer_id, from_user_id, amount, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (user["referrer_id"], user_id, bonus, now()),
                )
    return reward


def referrals_count(user_id: int) -> int:
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE referrer_id = ?", (user_id,)
        ).fetchone()["c"]


def referrals_earned(user_id: int) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM ref_bonus WHERE referrer_id = ?",
            (user_id,),
        ).fetchone()
    return int(row["s"])


def top_users(limit: int = 10):
    with connect() as conn:
        return conn.execute(
            "SELECT user_id, username, first_name, balance FROM users"
            " ORDER BY balance DESC, user_id ASC LIMIT ?",
            (limit,),
        ).fetchall()
