"""VoonUp — HTTP API мини-приложения + раздача статики.

Работает на стандартной библиотеке (http.server) внутри процесса бота,
чтобы на хостинге не требовался второй сервис.
"""
import json
import mimetypes
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import db
import initdata
from config import BOT_TOKEN, MIN_WITHDRAW, REFERRAL_PERCENT, WEBAPP_DIR

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")


def _user_json(row):
    return {
        "id": row["user_id"],
        "name": row["first_name"] or row["username"] or f"id{row['user_id']}",
        "username": row["username"] or "",
        "balance": row["balance"],
        "done": db.completed_count(row["user_id"]),
        "friends": len(db.referrals(row["user_id"])),
        "refPercent": REFERRAL_PERCENT,
        "refLink": f"https://t.me/voonupbot?start=ref_{row['user_id']}",
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "VoonUp/1.0"
    protocol_version = "HTTP/1.1"

    # ─────────── helpers ───────────
    def log_message(self, fmt, *args):  # тихий лог
        pass

    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Init-Data")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _auth(self):
        """Возвращает строку пользователя или отправляет 401 и вернёт None."""
        raw = self.headers.get("X-Init-Data", "")
        if not raw:
            self._send(401, {"error": "no initData"})
            return None
        try:
            data = initdata.validate(raw, BOT_TOKEN)
        except initdata.InitDataError as exc:
            self._send(401, {"error": str(exc)})
            return None

        u = data.get("user") or {}
        uid = u.get("id")
        if not uid:
            self._send(401, {"error": "no user"})
            return None

        ref = None
        sp = data.get("start_param") or ""
        if sp.startswith("ref_"):
            try:
                ref = int(sp[4:])
            except ValueError:
                ref = None

        row, _ = db.ensure_user(uid, u.get("username"), u.get("first_name"), ref)
        return row

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode())
        except (ValueError, UnicodeDecodeError):
            return {}

    # ─────────── routes ───────────
    def do_OPTIONS(self):
        self._send(204)

    def do_GET(self):
        path = self.path.split("?")[0]

        if path.startswith("/api/"):
            return self._api_get(path)

        return self._static(path)

    def do_POST(self):
        path = self.path.split("?")[0]
        if not path.startswith("/api/"):
            return self._send(404, {"error": "not found"})
        return self._api_post(path)

    def _api_get(self, path):
        user = self._auth()
        if user is None:
            return
        uid = user["user_id"]

        if path == "/api/me":
            return self._send(200, _user_json(user))

        if path == "/api/tasks":
            done_ids = {
                r["task_id"]
                for r in db.history(uid, 500)
                if r["kind"] == "task"
            }
            tasks = [
                {
                    "id": t["id"],
                    "title": t["title"],
                    "desc": t["description"] or "",
                    "reward": t["reward"],
                    "kind": t["kind"],
                    "url": t["url"] or "",
                    "done": t["id"] in done_ids,
                }
                for t in db.active_tasks()
            ]
            return self._send(200, tasks)

        if path == "/api/top":
            rows = db.top_users(20)
            out = []
            for i, r in enumerate(rows):
                out.append({
                    "rank": i + 1,
                    "name": r["first_name"] or r["username"] or f"id{r['user_id']}",
                    "balance": r["balance"],
                    "me": r["user_id"] == uid,
                })
            return self._send(200, out)

        if path == "/api/friends":
            rows = db.referrals(uid)
            lst = [
                {
                    "name": r["first_name"] or r["username"] or f"id{r['user_id']}",
                    "joined": "участник",
                    "earned": r["balance"],
                }
                for r in rows
            ]
            return self._send(200, {
                "invited": len(rows),
                "earned": db.ref_earned(uid),
                "refPercent": REFERRAL_PERCENT,
                "list": lst,
            })

        if path == "/api/history":
            titles = {t["id"]: t["title"] for t in db.all_tasks()}
            out = []
            for h in db.history(uid, 20):
                if h["kind"] == "task":
                    title = "Задание: " + titles.get(h["ref"], "выполнено")
                elif h["kind"] == "ref":
                    title = "Бонус за друга"
                else:
                    title = "Заявка на вывод"
                out.append({"title": title, "amount": h["amount"], "at": h["created_at"] * 1000})
            return self._send(200, out)

        return self._send(404, {"error": "not found"})

    def _api_post(self, path):
        user = self._auth()
        if user is None:
            return
        uid = user["user_id"]

        if path.startswith("/api/tasks/") and path.endswith("/complete"):
            try:
                task_id = int(path.split("/")[3])
            except (IndexError, ValueError):
                return self._send(400, {"error": "bad task id"})

            res = db.complete_task(uid, task_id, REFERRAL_PERCENT)
            if res is None:
                return self._send(400, {"error": "Задание уже выполнено или недоступно"})
            reward, bonus = res
            fresh = db.get_user(uid)
            return self._send(200, {"reward": reward, "bonus": bonus, "balance": fresh["balance"]})

        if path == "/api/withdraw":
            amount = self._body().get("amount")
            try:
                amount = int(amount)
            except (TypeError, ValueError):
                return self._send(400, {"error": "Неверная сумма"})
            if amount < MIN_WITHDRAW:
                return self._send(400, {"error": f"Минимум {MIN_WITHDRAW} очков"})
            if not db.create_withdrawal(uid, amount):
                return self._send(400, {"error": "Недостаточно очков"})
            fresh = db.get_user(uid)
            return self._send(200, {"ok": True, "balance": fresh["balance"]})

        return self._send(404, {"error": "not found"})

    def _static(self, path):
        if path in ("/", ""):
            path = "/index.html"

        rel = path.lstrip("/").replace("..", "")
        full = os.path.normpath(os.path.join(WEBAPP_DIR, rel))

        if not full.startswith(os.path.abspath(WEBAPP_DIR)) or not os.path.isfile(full):
            # SPA-фолбэк
            index = os.path.join(WEBAPP_DIR, "index.html")
            if os.path.isfile(index):
                with open(index, "rb") as fh:
                    return self._send(200, fh.read(), "text/html; charset=utf-8")
            return self._send(404, {"error": "not found"})

        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as fh:
            self._send(200, fh.read(), ctype)

    # ─────────── healthcheck ───────────
    def do_HEAD(self):
        self._send(200, b"", "text/plain")


def start_server(port):
    httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="voonup-http")
    thread.start()
    return httpd
