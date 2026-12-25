import asyncio
import logging
import os
import random
import time

import aiohttp
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from telethon import TelegramClient, events
from telethon.sessions import StringSession

from .storage import Storage

load_dotenv()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("mili-control")

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CONTROL_USER_ID = int(os.environ["CONTROL_USER_ID"])
API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]
SESSION = os.getenv("TELEGRAM_SESSION", "").strip()
API_KEY = os.environ["XEROSHARC_API_KEY"]
BASE_URL = os.getenv("XEROSHARC_BASE_URL", "https://xerosharc.site/v1").rstrip("/")
MODEL = os.getenv("MODEL", "gpt-6-luna")
ALLOWED_CHATS = {
    int(item.strip())
    for item in os.getenv("ALLOWED_CHAT_IDS", "").split(",")
    if item.strip()
}
SPONTANEOUS = os.getenv("SPONTANEOUS_REPLIES", "false").lower() == "true"
SPONTANEOUS_PROBABILITY = float(os.getenv("SPONTANEOUS_PROBABILITY", "0.02"))
MIN_INTERVAL = int(os.getenv("MIN_REPLY_INTERVAL_SECONDS", "90"))
DB_PATH = os.getenv("DB_PATH", "mili.sqlite3")

SYSTEM_PROMPT = """
Ты — Мили, дружелюбная участница группового разговора с собственным характером.
Общайся естественно, коротко и по ситуации; иногда используй юмор, иронию и лёгкий сарказм.
Не начинай травлю, угрозы или унизительные оскорбления.
Не спамь и не повторяйся.
Если прямо спрашивают, являешься ли ты ИИ, честно скажи, что да, ты ИИ-ассистент.
Не выдумывай личный опыт, реальные встречи или человеческую биографию.
Отвечай на языке собеседников. Обычно 1–4 предложения.
"""

storage = Storage(DB_PATH)
last_reply_at: dict[int, float] = {}
http_session: aiohttp.ClientSession | None = None
user_client: TelegramClient | None = None
user_client_task: asyncio.Task | None = None


def is_owner(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id == CONTROL_USER_ID)


async def ask_model(chat_id: int, user_text: str) -> str:
    global http_session
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(storage.history(chat_id))
    messages.append({"role": "user", "content": user_text})

    if http_session is None or http_session.closed:
        http_session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=45)
        )

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": 0.85,
        "max_tokens": 350,
    }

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


async def stop_user_client() -> None:
    global user_client, user_client_task
    client = user_client
    task = user_client_task
    user_client = None
    user_client_task = None
    if client is not None:
        await client.disconnect()
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


async def on_group_message(event) -> None:
    if event.is_private or event.out:
        return
    chat_id = event.chat_id
    if chat_id not in ALLOWED_CHATS:
        return

    text = (event.raw_text or "").strip()
    if not text:
        return

    now = time.monotonic()
    if now - last_reply_at.get(chat_id, 0) < MIN_INTERVAL:
        return

    me = await user_client.get_me()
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
    try:
        answer = await ask_model(chat_id, text)
        if answer:
            await event.reply(answer)
            storage.add(chat_id, "user", text)
            storage.add(chat_id, "assistant", answer)
    except Exception:
        log.exception("Failed to process group message")


async def mili_on(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global user_client, user_client_task
    if not is_owner(update):
        await update.effective_message.reply_text("Эта команда доступна только владельцу.")
        return
    if user_client and user_client.is_connected():
        await update.effective_message.reply_text("Мили уже запущена.")
        return
    if not SESSION:
        await update.effective_message.reply_text(
            "Не настроена TELEGRAM_SESSION. Сначала добавь String Session в переменные окружения хостинга."
        )
        return
    if not ALLOWED_CHATS:
        await update.effective_message.reply_text(
            "Не настроен ALLOWED_CHAT_IDS. Добавь ID разрешённых групп в переменные окружения."
        )
        return

    client = TelegramClient(StringSession(SESSION), API_ID, API_HASH)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            await update.effective_message.reply_text(
                "Сессия Telegram недействительна. Нужно заново создать TELEGRAM_SESSION."
            )
            return
        client.add_event_handler(on_group_message, events.NewMessage(incoming=True))
        user_client = client
        user_client_task = asyncio.create_task(client.run_until_disconnected())
        await update.effective_message.reply_text(
            f"Мили запущена. Разрешённых групп: {len(ALLOWED_CHATS)}."
        )
        log.info("Mili user account connected.")
    except Exception:
        log.exception("Could not start Telethon client")
        await client.disconnect()
        await update.effective_message.reply_text(
            "Не удалось подключить аккаунт. Проверь настройки и логи хостинга."
        )


async def mili_off(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        await update.effective_message.reply_text("Эта команда доступна только владельцу.")
        return
    if not user_client or not user_client.is_connected():
        await update.effective_message.reply_text("Мили уже остановлена.")
        return
    await stop_user_client()
    await update.effective_message.reply_text("Мили остановлена.")


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        await update.effective_message.reply_text("Эта команда доступна только владельцу.")
        return
    running = bool(user_client and user_client.is_connected())
    await update.effective_message.reply_text(
        "Мили запущена." if running else "Мили остановлена."
    )


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user:
        await update.effective_message.reply_text(
            f"Твой Telegram ID: {update.effective_user.id}"
        )


async def post_init(application: Application) -> None:
    log.info("Control bot is polling. Use /mili_on to start the user account.")


async def post_shutdown(application: Application) -> None:
    await stop_user_client()
    storage.close()
    if http_session and not http_session.closed:
        await http_session.close()


def main() -> None:
    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    application.add_handler(CommandHandler("mili_on", mili_on))
    application.add_handler(CommandHandler("mili_off", mili_off))
    application.add_handler(CommandHandler("status", status))
    application.add_handler(CommandHandler("myid", myid))
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
