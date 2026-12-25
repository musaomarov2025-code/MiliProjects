import sqlite3
from pathlib import Path


class Storage:
    def __init__(self, path: str):
        self.path = path
        parent = Path(path).parent
        if parent != Path("."):
            parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS chats (
                chat_id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                invite_link TEXT,
                added_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self.db.commit()

    def add(self, chat_id: int, role: str, content: str) -> None:
        self.db.execute(
            "INSERT INTO messages(chat_id, role, content) VALUES (?, ?, ?)",
            (chat_id, role, content[:6000]),
        )
        self.db.commit()

    def history(self, chat_id: int, limit: int = 16) -> list[dict]:
        rows = self.db.execute(
            "SELECT role, content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()
        rows.reverse()
        return [{"role": role, "content": content} for role, content in rows]

    def add_chat(self, chat_id: int, title: str, invite_link: str = "") -> None:
        self.db.execute(
            "INSERT INTO chats(chat_id, title, invite_link) VALUES (?, ?, ?) "
            "ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title, invite_link=excluded.invite_link",
            (chat_id, title[:200], invite_link[:500]),
        )
        self.db.commit()

    def remove_chat(self, chat_id: int) -> None:
        self.db.execute("DELETE FROM chats WHERE chat_id=?", (chat_id,))
        self.db.commit()

    def chat_ids(self) -> set[int]:
        rows = self.db.execute("SELECT chat_id FROM chats").fetchall()
        return {row[0] for row in rows}

    def list_chats(self) -> list[tuple[int, str]]:
        return self.db.execute(
            "SELECT chat_id, title FROM chats ORDER BY added_at DESC"
        ).fetchall()

    def close(self) -> None:
        self.db.close()
