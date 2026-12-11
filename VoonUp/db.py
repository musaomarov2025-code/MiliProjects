"""VoonUp — слой работы с SQLite."""
import os
import sqlite3
import time

from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    username    TEXT,
    first_name  TEXT,
    balance     INTEGER NOT NULL DEFAULT 0,
    referrer_id INTEGER,
    created_at  INTEGER NOT NULL,
    is_banned   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT,
    reward      INTEGER NOT NULL DEFAULT 1,
    kind        TEXT NOT NULL DEFAULT 'simple',
    url         TEXT,
    is_active   INTEGER NOT NULL DEFAULT 1,
    created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS completed (
    user_id     INTEGER NOT NULL,
    task_id     INTEGER NOT NULL,
    reward      INTEGER NOT NULL DEFAULT 0,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (user_id, task_id)
);

CREATE TABLE IF NOT EXISTS ref_bonus (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    referrer_id INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    amount      INTEGER NOT NULL,
    created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS withdrawals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    amount      INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_completed_user ON completed(user_id);
CREATE INDEX IF NOT EXISTS idx_users_ref ON users(referrer_id);
"""

DEFAULT_TASKS = [
    ("Подписаться на канал", "Подписка на новостной канал VoonUp", 1, "channel", "https://t.me/telegram"),
    ("Смотреть видео 30 сек", "Короткое видео о проекте", 1, "video", ""),
    ("Зайти в чат", "Вступить в чат сообщества", 2, "chat", "https://t.me/telegram"),
    ("Пригласить друга", "Друг заходит по твоей ссылке", 5, "referral", ""),
]


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    directory = os.path.dirname(DB_PATH)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"]
        if count == 0:
            now = int(time.time())
            conn.executemany(
                "INSERT INTO tasks (title, description, reward, kind, url, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                [(t[0], t[1], t[2], t[3], t[4], now) for t in DEFAULT_TASKS],
            )


# ─────────────────────────── пользователи ───────────────────────────

def get_user(user_id):
    with connect() as conn:
        return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def ensure_user(user_id, username=None, first_name=None, referrer_id=None):
    """Создаёт пользователя. Возвращает (row, is_new)."""
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row:
            conn.execute(
                "UPDATE users SET username = COALESCE(?, username),"
                " first_name = COALESCE(?, first_name) WHERE user_id = ?",
                (username, first_name, user_id),
            )
            return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone(), False

        ref = referrer_id if referrer_id and referrer_id != user_id else None
        if ref and not conn.execute(
            "SELECT 1 FROM users WHERE user_id = ?", (ref,)
        ).fetchone():
            ref = None

        conn.execute(
            "INSERT INTO users (user_id, username, first_name, balance, referrer_id, created_at)"
            " VALUES (?, ?, ?, 0, ?, ?)",
            (user_id, username, first_name, ref, int(time.time())),
        )
        return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone(), True


def add_balance(user_id, amount):
    with connect() as conn:
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id)
        )
        return conn.execute(
            "SELECT balance FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()["balance"]


# ─────────────────────────── задания ───────────────────────────

def active_tasks():
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM tasks WHERE is_active = 1 ORDER BY id"
        ).fetchall()


def all_tasks():
    with connect() as conn:
        return conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()


def task_by_id(task_id):
    with connect() as conn:
        return conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()


def add_task(title, reward, description="", kind="simple", url=""):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO tasks (title, description, reward, kind, url, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (title, description, reward, kind, url, int(time.time())),
        )
        return cur.lastrowid


def deactivate_task(task_id):
    with connect() as conn:
        conn.execute("UPDATE tasks SET is_active = 0 WHERE id = ?", (task_id,))


def is_completed(user_id, task_id):
    with connect() as conn:
        return (
            conn.execute(
                "SELECT 1 FROM completed WHERE user_id = ? AND task_id = ?",
                (user_id, task_id),
            ).fetchone()
            is not None
        )


def complete_task(user_id, task_id, referral_percent):
    """Начисляет очки. Возвращает (reward, referrer_bonus) или None, если уже выполнено."""
    task = task_by_id(task_id)
    if not task or not task["is_active"]:
        return None

    with connect() as conn:
        exists = conn.execute(
            "SELECT 1 FROM completed WHERE user_id = ? AND task_id = ?", (user_id, task_id)
        ).fetchone()
        if exists:
            return None

        reward = int(task["reward"])
        now = int(time.time())
        conn.execute(
            "INSERT INTO completed (user_id, task_id, reward, created_at) VALUES (?, ?, ?, ?)",
            (user_id, task_id, reward, now),
        )
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (reward, user_id))

        bonus = 0
        user = conn.execute(
            "SELECT referrer_id FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if user and user["referrer_id"]:
            bonus = reward * referral_percent // 100
            if bonus > 0:
                conn.execute(
                    "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                    (bonus, user["referrer_id"]),
                )
                conn.execute(
                    "INSERT INTO ref_bonus (referrer_id, user_id, amount, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (user["referrer_id"], user_id, bonus, now),
                )
        return reward, bonus


def completed_count(user_id):
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM completed WHERE user_id = ?", (user_id,)
        ).fetchone()["c"]


# ─────────────────────────── рефералы / топ ───────────────────────────

def referrals(user_id):
    with connect() as conn:
        return conn.execute(
            "SELECT user_id, username, first_name, balance, created_at"
            " FROM users WHERE referrer_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()


def ref_earned(user_id):
    with connect() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS s FROM ref_bonus WHERE referrer_id = ?",
            (user_id,),
        ).fetchone()
        return row["s"]


def top_users(limit=20):
    with connect() as conn:
        return conn.execute(
            "SELECT user_id, username, first_name, balance FROM users"
            " ORDER BY balance DESC, created_at ASC LIMIT ?",
            (limit,),
        ).fetchall()


def history(user_id, limit=20):
    with connect() as conn:
        rows = conn.execute(
            "SELECT 'task' AS kind, task_id AS ref, reward AS amount, created_at FROM completed"
            " WHERE user_id = ?"
            " UNION ALL"
            " SELECT 'ref' AS kind, user_id AS ref, amount, created_at FROM ref_bonus"
            " WHERE referrer_id = ?"
            " UNION ALL"
            " SELECT 'withdraw' AS kind, id AS ref, -amount AS amount, created_at FROM withdrawals"
            " WHERE user_id = ?"
            " ORDER BY created_at DESC LIMIT ?",
            (user_id, user_id, user_id, limit),
        ).fetchall()
        return rows


def create_withdrawal(user_id, amount):
    with connect() as conn:
        row = conn.execute(
            "SELECT balance FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if not row or row["balance"] < amount:
            return False
        conn.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, user_id)
        )
        conn.execute(
            "INSERT INTO withdrawals (user_id, amount, created_at) VALUES (?, ?, ?)",
            (user_id, amount, int(time.time())),
        )
        return True


def stats():
    with connect() as conn:
        users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        done = conn.execute("SELECT COUNT(*) AS c FROM completed").fetchone()["c"]
        total = conn.execute(
            "SELECT COALESCE(SUM(balance), 0) AS s FROM users"
        ).fetchone()["s"]
        tasks = conn.execute(
            "SELECT COUNT(*) AS c FROM tasks WHERE is_active = 1"
        ).fetchone()["c"]
        return {"users": users, "done": done, "balance": total, "tasks": tasks}
