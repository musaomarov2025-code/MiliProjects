"""Тесты логики MoonUp (без Telegram)."""
import os
import sys
import tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(__file__))

import config
config.DB_PATH = os.environ["DB_PATH"]
import db
db.DB_PATH = config.DB_PATH

db.init_db()

ok = 0
fail = 0


def check(name, cond):
    global ok, fail
    if cond:
        ok += 1
        print(f"  OK   {name}")
    else:
        fail += 1
        print(f"  FAIL {name}")


print("1) Регистрация")
check("новый пользователь создан", db.register_user(1, "alice", "Alice"))
check("повторная регистрация не создаёт дубль", db.register_user(1, "alice", "Alice") is False)
check("баланс стартует с 0", db.get_user(1)["balance"] == 0)

print("2) Задание и начисление 1 очка")
tasks = db.active_tasks()
check("задания созданы", len(tasks) == 3)
t1 = tasks[0]["id"]
check("начислено 1 очко", db.complete_task(1, t1) == 1)
check("баланс = 1", db.get_user(1)["balance"] == 1)
check("повторно не начисляется", db.complete_task(1, t1) == 0)
check("баланс всё ещё 1", db.get_user(1)["balance"] == 1)

print("3) Реферальная ссылка")
db.register_user(2, "bob", "Bob", referrer_id=1)
check("реферал записан", db.get_user(2)["referrer_id"] == 1)
check("счётчик рефералов = 1", db.referrals_count(1) == 1)
check("сам себя пригласить нельзя", db.register_user(3, "c", "C", referrer_id=3) is True
      and db.get_user(3)["referrer_id"] is None)

print("4) 10% рефереру")
db.complete_task(2, t1)              # Bob зарабатывает 1
check("Bob получил 1", db.get_user(2)["balance"] == 1)
# 10% от 1 = 0 целых -> бонуса нет (целочисленное округление вниз)
check("бонус 10% от 1 очка = 0 (округление вниз)", db.referrals_earned(1) == 0)

# Проверим на задании с крупной наградой
with db.connect() as conn:
    conn.execute("INSERT INTO tasks (title, reward) VALUES ('Бонусное', 100)")
big_id = [t["id"] for t in db.active_tasks() if t["reward"] == 100][0]
db.complete_task(2, big_id)
check("Bob получил 100", db.get_user(2)["balance"] == 101)
check("рефереру начислено 10", db.referrals_earned(1) == 10)
check("баланс реферера = 11", db.get_user(1)["balance"] == 11)

print("5) Топ")
top = db.top_users(10)
check("первый в топе — Bob", top[0]["user_id"] == 2)

print(f"\nИтого: {ok} OK, {fail} FAIL")
sys.exit(1 if fail else 0)
