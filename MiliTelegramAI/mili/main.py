import asyncio
import logging
import os
import random
import re
import time
from datetime import datetime, time as daytime
from zoneinfo import ZoneInfo

import aiohttp
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from telethon import TelegramClient, events
from telethon.sessions import StringSession
from telethon.errors import UserAlreadyParticipantError
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.functions.messages import ImportChatInviteRequest
from telethon.tl.types import Channel, Chat

from .storage import Storage

load_dotenv()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("mili-control")

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CONTROL_USER_ID = 8742164697
API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]
SESSION = os.environ["TELEGRAM_SESSION"].strip()
API_KEY = os.environ["XEROSHARC_API_KEY"]
BASE_URL = os.getenv("XEROSHARC_BASE_URL", "https://xerosharc.site/v1").rstrip("/")
MODEL = os.getenv("MODEL", "gpt-6-luna")
DB_PATH = os.getenv("DB_PATH", "mili.sqlite3")

TIMEZONE = ZoneInfo("Europe/Moscow")
WORK_START = daytime(9, 0)
WORK_END = daytime(21, 0)
MIN_INTERVAL = 90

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
manual_stop_date = None
last_scheduler_notice = 0.0


def is_owner(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id == CONTROL_USER_ID)


def is_work_time() -> bool:
    current = datetime.now(TIMEZONE).time()
    return WORK_START <= current < WORK_END


async def ask_model(chat_id: int, user_text: str) -> str:
    global http_session
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(storage.history(chat_id))
    messages.append({"role": "user", "content": user_text})
    if http_session is None or http_session.closed:
        http_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45))
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {"model": MODEL, "messages": messages, "temperature": 0.85, "max_tokens": 350}
    async with http_session.post(f"{BASE_URL}/chat/completions", headers=headers, json=payload) as response:
        body = await response.text()
        if response.status >= 400:
            log.error("Model API error %s: %s", response.status, body[:500])
            return ""
        data = await response.json()
    answer = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    if isinstance(answer, list):
        answer = "".join(part.get("text", "") for part in answer if isinstance(part, dict))
    return str(answer).strip()[:3500]


async def stop_user_client() -> None:
    global user_client, user_client_task
    client, task = user_client, user_client_task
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


async def start_user_client() -> tuple[bool, str]:
    global user_client, user_client_task
    if user_client and user_client.is_connected():
        return True, "Аккаунт уже подключён."
    if not SESSION:
        return False, "Не задана TELEGRAM_SESSION."
    client = TelegramClient(StringSession(SESSION), API_ID, API_HASH)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            return False, "TELEGRAM_SESSION недействительна. Создай новую StringSession."
        client.add_event_handler(on_group_message, events.NewMessage(incoming=True))
        user_client = client
        user_client_task = asyncio.create_task(client.run_until_disconnected())
        log.info("Mili user account connected.")
        return True, "Аккаунт Мили подключён."
    except Exception:
        log.exception("Could not start Telethon client")
        await client.disconnect()
        return False, "Не удалось подключить аккаунт. Проверь настройки и логи хостинга."


async def on_group_message(event) -> None:
    if event.is_private or event.out or not is_work_time():
        return
    chat_id = event.chat_id
    if chat_id not in storage.chat_ids():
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
    if not (mentioned or replied_to_me or addressed):
        return
    last_reply_at[chat_id] = now
    try:
        answer = await ask_model(chat_id, text)
        if answer and is_work_time():
            await event.reply(answer)
            storage.add(chat_id, "user", text)
            storage.add(chat_id, "assistant", answer)
    except Exception:
        log.exception("Failed to process group message")


async def mili_on(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global manual_stop_date
    if not is_owner(update):
        await update.effective_message.reply_text("Эта команда доступна только владельцу.")
        return
    manual_stop_date = None
    ok, message = await start_user_client()
    await update.effective_message.reply_text(message + (" Ответы доступны с 09:00 до 21:00 по Москве." if ok else ""))


async def mili_off(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    global manual_stop_date
    if not is_owner(update):
        await update.effective_message.reply_text("Эта команда доступна только владельцу.")
        return
    manual_stop_date = datetime.now(TIMEZONE).date()
    await stop_user_client()
    await update.effective_message.reply_text("Аккаунт Мили отключён до следующего дня. Завтра автозапуск сработает в 09:00.")


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        await update.effective_message.reply_text("Эта команда доступна только владельцу.")
        return
    connected = bool(user_client and user_client.is_connected())
    mode = "отвечает" if is_work_time() and connected else "не отвечает"
    await update.effective_message.reply_text(
        f"Аккаунт: {'подключён' if connected else 'отключён'}\n"
        f"Сейчас Мили {mode}.\nРасписание: 09:00–21:00, Europe/Moscow.\n"
        f"Подключённых чатов: {len(storage.chat_ids())}."
    )


async def chats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    items = storage.list_chats()
    if not items:
        await update.effective_message.reply_text("Список чатов пуст. Просто отправь мне ссылку на группу или канал.")
        return
    lines = [f"• {title} — {chat_id}" for chat_id, title in items]
    await update.effective_message.reply_text("Подключённые чаты:\n" + "\n".join(lines))


async def removechat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    if not context.args:
        await update.effective_message.reply_text("Использование: /removechat ID")
        return
    try:
        chat_id = int(context.args[0])
    except ValueError:
        await update.effective_message.reply_text("Нужен числовой ID из /chats.")
        return
    storage.remove_chat(chat_id)
    await update.effective_message.reply_text("Чат удалён из списка ответов. Мили не выходит из него.")


async def add_chat_from_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_owner(update):
        return
    message = (update.effective_message.text or "").strip()
    match = re.search(r"https?://t\.me/(?:\+|joinchat/)?[A-Za-z0-9_+-]+", message)
    if not match:
        return
    link = match.group(0)
    if not user_client or not user_client.is_connected():
        ok, message = await start_user_client()
        if not ok:
            await update.effective_message.reply_text("Не могу обработать ссылку: " + message)
            return
    try:
        if "/+" in link or "joinchat/" in link:
            invite_hash = link.rsplit("/", 1)[-1].lstrip("+")
            result = await user_client(ImportChatInviteRequest(invite_hash))
            entity = result.chats[0]
        else:
            username = link.rstrip("/").split("/")[-1].split("?")[0]
            entity = await user_client.get_entity(username)
            if isinstance(entity, Channel):
                try:
                    await user_client(JoinChannelRequest(entity))
                except UserAlreadyParticipantError:
                    pass
            elif isinstance(entity, Chat):
                pass
            else:
                await update.effective_message.reply_text("Эта ссылка не ведёт на поддерживаемую группу или канал.")
                return
        title = getattr(entity, "title", None) or getattr(entity, "username", None) or "Чат"
        storage.add_chat(entity.id, title, link)
        await update.effective_message.reply_text(
            f"Готово: «{title}» добавлен. Мили будет отвечать там с 09:00 до 21:00 по Москве, когда её упомянут."
        )
    except Exception as exc:
        log.warning("Could not join chat link: %s", exc)
        await update.effective_message.reply_text(
            "Не удалось вступить по этой ссылке. Возможно, ссылка приватная, истекла, требует одобрения или аккаунт не может вступить."
        )


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user:
        await update.effective_message.reply_text(f"Твой Telegram ID: {update.effective_user.id}")


async def scheduler_loop(application: Application) -> None:
    global last_scheduler_notice
    while True:
        try:
            today = datetime.now(TIMEZONE).date()
            if is_work_time() and manual_stop_date != today and not (user_client and user_client.is_connected()):
                ok, message = await start_user_client()
                log.info("Schedule start: %s %s", ok, message)
                if not ok and time.monotonic() - last_scheduler_notice >= 600:
                    await application.bot.send_message(CONTROL_USER_ID, "Не удалось автоматически подключить Мили: " + message)
                    last_scheduler_notice = time.monotonic()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Scheduler error")
        await asyncio.sleep(30)


async def post_init(application: Application) -> None:
    application.bot_data["scheduler_task"] = asyncio.create_task(scheduler_loop(application))
    log.info("Control bot started. Mili auto-connects during 09:00–21:00 Moscow time.")


async def post_shutdown(application: Application) -> None:
    task = application.bot_data.get("scheduler_task")
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    await stop_user_client()
    storage.close()
    if http_session and not http_session.closed:
        await http_session.close()


def main() -> None:
    application = (
        Application.builder().token(BOT_TOKEN)
        .post_init(post_init).post_shutdown(post_shutdown).build()
    )
    application.add_handler(CommandHandler("mili_on", mili_on))
    application.add_handler(CommandHandler("mili_off", mili_off))
    application.add_handler(CommandHandler("status", status))
    application.add_handler(CommandHandler("chats", chats))
    application.add_handler(CommandHandler("removechat", removechat))
    application.add_handler(CommandHandler("myid", myid))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, add_chat_from_link))
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
