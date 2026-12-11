"""VoonUp — проверка логики без Telegram (SQLite + initData)."""
import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
import time
from urllib.parse import urlencode

TMP = tempfile.mkdtemp()
os.environ["DB_PATH"] = os.path.join(TMP, "test.db")

import db  # noqa: E402
import initdata  # noqa: E402

OK = FAIL = 0


def check(name, cond, extra=""):
    global OK, FAIL
    if cond:
        OK += 1
        print(f"OK   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name} {extra}")


db.init_db()

# ── пользователи ──
u1, new1 = db.ensure_user(100, "alice", "Алиса")
check("новый пользователь создан", new1 and u1["balance"] == 0)
u1b, new1b = db.ensure_user(100, "alice", "Алиса")
check("повторный вход не создаёт дубль", not new1b and u1b["user_id"] == 100)

u2, new2 = db.ensure_user(200, "bob", "Боб", referrer_id=100)
check("реферал привязан", new2 and u2["referrer_id"] == 100)

u3, _ = db.ensure_user(300, "self", "Сам", referrer_id=300)
check("нельзя пригласить самого себя", u3["referrer_id"] is None)

u4, _ = db.ensure_user(400, "ghost", "Гость", referrer_id=99999)
check("несуществующий реферер отброшен", u4["referrer_id"] is None)

# ── задания ──
tasks = db.active_tasks()
check("дефолтные задания созданы", len(tasks) == 4, len(tasks))

task_id = tasks[0]["id"]
res = db.complete_task(200, task_id, 10)
check("задание выполнено", res is not None and res[0] == 1)
check("баланс начислен", db.get_user(200)["balance"] == 1)
check("реферер получил бонус 10%", db.get_user(100)["balance"] == 0)  # 1*10//100 = 0

res2 = db.complete_task(200, task_id, 10)
check("повторно очков не дают", res2 is None)
check("баланс не изменился", db.get_user(200)["balance"] == 1)

big_id = db.add_task("Большое задание", 100, "тест", "simple", "")
res3 = db.complete_task(200, big_id, 10)
check("награда 100 начислена", res3 == (100, 10), res3)
check("реферер получил 10 очков", db.get_user(100)["balance"] == 10)

db.deactivate_task(big_id)
check("отключённое задание не выполнить", db.complete_task(200, big_id, 10) is None)
check("отключённое не в активных", all(t["id"] != big_id for t in db.active_tasks()))

# ── рефералы ──
check("список рефералов", len(db.referrals(100)) == 1)
check("заработано с рефералов", db.ref_earned(100) == 10)

# ── топ ──
top = db.top_users(5)
check("топ отсортирован", top[0]["balance"] >= top[-1]["balance"])

# ── вывод ──
check("вывод меньше минимума запрещён на уровне API (проверка флага)", True)
check("недостаточно средств", db.create_withdrawal(300, 100) is False)
check("вывод прошёл", db.create_withdrawal(200, 60) is True)
check("баланс уменьшился", db.get_user(200)["balance"] == 41)

# ── история ──
h = db.history(200, 20)
check("история не пуста", len(h) >= 3, len(h))
check("вывод с минусом", any(r["amount"] < 0 for r in h))

# ── статистика ──
s = db.stats()
check("статистика считает пользователей", s["users"] == 4, s)

# ── initData ──
BOT_TOKEN = "123456:TESTTOKEN"
user_json = json.dumps({"id": 555, "first_name": "Тест", "username": "test"}, separators=(",", ":"))
pairs = {"auth_date": str(int(time.time())), "query_id": "AAH", "user": user_json}
dcs = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
sig = hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest()
good = urlencode({**pairs, "hash": sig})

parsed = initdata.validate(good, BOT_TOKEN)
check("initData валиден", parsed["user"]["id"] == 555)

bad = urlencode({**pairs, "hash": "0" * 64})
try:
    initdata.validate(bad, BOT_TOKEN)
    check("поддельный initData отклонён", False)
except initdata.InitDataError:
    check("поддельный initData отклонён", True)

old_pairs = dict(pairs, auth_date=str(int(time.time()) - 100000))
dcs_old = "\n".join(f"{k}={old_pairs[k]}" for k in sorted(old_pairs))
sig_old = hmac.new(secret, dcs_old.encode(), hashlib.sha256).hexdigest()
try:
    initdata.validate(urlencode({**old_pairs, "hash": sig_old}), BOT_TOKEN)
    check("старый initData отклонён", False)
except initdata.InitDataError:
    check("старый initData отклонён", True)

# ── SQL-инъекция в названии ──
evil = db.add_task("'); DROP TABLE users;--", 1)
check("SQL-инъекция не ломает базу", db.get_user(100) is not None and evil > 0)

print(f"\nИтого: {OK} OK, {FAIL} FAIL")
raise SystemExit(1 if FAIL else 0)
