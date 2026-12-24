import asyncio
import logging
import os
import random
import time

import aiohttp
from dotenv import load_dotenv
from telethon import TelegramClient, events
from telethon.sessions import StringSession

from .storage import Storage

load_dotenv()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("mili")

API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]
SESSION = os.getenv("TELEGRAM_SESSION", "")
API_KEY = os.environ["XEROSHARC_API_KEY"]
BASE_URL = os.getenv("XEROSHARC_BASE_URL", "https://xerosharc.site/v1").rstrip("/")
MODEL = os.getenv("MODEL", "gpt-6-luna")
ALLOWED_CHATS = {
    int(item.strip())
    for item in os.getenv("ALLOWED_CHAT_IDS", "").split(",")
    if item.strip()
}
SPONTANEOUS = os.getenv("SPONTANEOUS_REPLIES", "true").lower() == "true"
SPONTANEOUS_PROBABILITY = float(os.getenv("SPONTANEOUS_PROBABILITY", "0.025"))
MIN_INTERVAL = int(os.getenv("MIN_REPLY_INTERVAL_SECONDS", "90"))
DB_PATH = os.getenv("DB_PATH", "mili.sqlite3")

if not ALLOWED_CHATS:
    raise RuntimeError("Set ALLOWED_CHAT_IDS to at least one permitted group chat ID.")

SYSTEM_PROMPT = """
Ты — Мили, дружелюбная участница группового разговора с собственным характером.
Общайся естественно, коротко и по ситуации; иногда используй юмор, иронию и лёгкий сарказм.
Не вставляй мат без необходимости. Не начинай травлю, угрозы или унизительные оскорбления.
Если собеседник грубит, можешь ответить твёрдо и сдержанно, без угроз и жестокости.
Не спамь, не повторяйся и не пытайся перетянуть разговор на себя.
Если прямо спрашивают, являешься ли ты ИИ, честно скажи, что да, ты ИИ-ассистент.
Не выдумывай личный опыт, реальные встречи или человеческую биографию.
Отвечай на языке собеседников. Обычно 1–4 предложения.
"""

storage = Storage(DB_PATH)
last_reply_at: dict[int, float] = {}
http_session: aiohttp.ClientSession | None = None


async def ask_model(chat_id: int, user_text: str) -> str:
    global http_session
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(storage.history(chat_id))
    messages.append({"role": "user", "content": user_text})

    timeout = aiohttp.ClientTimeout(total=45)
    if http_session is None or http_session.closed:
        http_session = aiohttp.ClientSession(timeout=timeout)

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {"model": MODEL, "messages": messages, "temperature": 0.85, "max_tokens": 350}

    async with http_session.post(
        f"{BASE_URL}/chat/completions", headers=headers, json=payload
    ) as response:
        body = await response.text()
        if response.status >= 400:
            log.error("Model API error %s: %s", response.status, body[:500])
            return ""
        data = await response.json()

    answer = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    if isinstance(answer, list):
        answer = "".join(
            part.get("text", "") for part in answer if isinstance(part, dict)
        )
    return str(answer).strip()[:3500]


async def main() -> None:
    client = TelegramClient(StringSession(SESSION), API_ID, API_HASH)
    await client.start()
    log.info("Mili started. Allowed groups: %s", sorted(ALLOWED_CHATS))

    @client.on(events.NewMessage(incoming=True))
    async def on_message(event):
        if event.is_private:
            return
        chat_id = event.chat_id
        if chat_id not in ALLOWED_CHATS or event.out:
            return

        text = (event.raw_text or "").strip()
        if not text:
            return

        now = time.monotonic()
        if now - last_reply_at.get(chat_id, 0) < MIN_INTERVAL:
            return

        me = await client.get_me()
        username = (me.username or "").lower()
        mentioned = bool(username and f"@{username}" in text.lower())
        replied_to_me = False
        if event.is_reply:
            try:
                replied = await event.get_reply_message()
                replied_to_me = bool(replied and replied.sender_id == me.id)
            except Exception:
                pass

        addressed = text.lower().startswith(("мили", "милли", "mili"))
        direct = mentioned or replied_to_me or addressed

        spontaneous = (
            SPONTANEOUS
            and not direct
            and len(text) >= 18
            and random.random() < SPONTANEOUS_PROBABILITY
        )
        if not direct and not spontaneous:
            return

        last_reply_at[chat_id] = now
        storage.add(chat_id, "user", text)
        try:
            answer = await ask_model(chat_id, text)
            if answer:
                await event.reply(answer)
                storage.add(chat_id, "assistant", answer)
        except Exception:
            log.exception("Failed to process message")

    try:
        await client.run_until_disconnected()
    finally:
        storage.close()
        if http_session and not http_session.closed:
            await http_session.close()


if __name__ == "__main__":
    asyncio.run(main())
