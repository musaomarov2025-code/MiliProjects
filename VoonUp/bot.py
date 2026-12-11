"""VoonUp — Telegram-бот + мини-приложение (aiogram 3).

Запуск: BOT_TOKEN=... OWNER_ID=... WEBAPP_URL=https://... python bot.py
"""
import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)

import db
from api_server import start_server
from config import (
    BOT_TOKEN,
    MIN_WITHDRAW,
    OWNER_ID,
    PORT,
    REFERRAL_PERCENT,
    WEBAPP_URL,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
)
log = logging.getLogger("voonup")

dp = Dispatcher()

BOT_NAME = "VoonUp"


# ─────────────────────────── клавиатуры ───────────────────────────

def main_menu() -> InlineKeyboardMarkup:
    rows = []
    if WEBAPP_URL:
        rows.append([
            InlineKeyboardButton(
                text="🚀 Открыть VoonUp",
                web_app=WebAppInfo(url=WEBAPP_URL),
            )
        ])
    rows += [
        [
            InlineKeyboardButton(text="💼 Задания", callback_data="tasks"),
            InlineKeyboardButton(text="👤 Профиль", callback_data="profile"),
        ],
        [
            InlineKeyboardButton(text="🏆 Топ", callback_data="top"),
            InlineKeyboardButton(text="👥 Друзья", callback_data="friends"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")]]
    )


# ─────────────────────────── текст ───────────────────────────

def profile_text(user_id: int) -> str:
    row = db.get_user(user_id)
    if not row:
        return "Профиль не найден. Отправь /start"
    done = db.completed_count(user_id)
    refs = db.referrals(user_id)
    return (
        f"👤 <b>Профиль</b>\n\n"
        f"Баланс: <b>{row['balance']}</b> очков\n"
        f"Выполнено заданий: <b>{done}</b>\n"
        f"Друзей: <b>{len(refs)}</b> (бонус {REFERRAL_PERCENT}%)\n"
        f"Заработано с друзей: <b>{db.ref_earned(user_id)}</b>\n\n"
        f"Минимум для вывода: {MIN_WITHDRAW} очков"
    )


def tasks_text(user_id: int) -> str:
    tasks = db.active_tasks()
    if not tasks:
        return "📭 Заданий пока нет"
    lines = ["💼 <b>Задания</b>\n"]
    for t in tasks:
        mark = "✅" if db.is_completed(user_id, t["id"]) else "▫️"
        lines.append(f"{mark} {t['title']} — <b>+{t['reward']}</b>")
    lines.append("\nВыполняй задания в мини-приложении.")
    return "\n".join(lines)


def top_text() -> str:
    rows = db.top_users(10)
    if not rows:
        return "🏆 Пока никого нет"
    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 <b>Топ игроков</b>\n"]
    for i, r in enumerate(rows):
        medal = medals[i] if i < 3 else f"{i + 1}."
        name = r["first_name"] or r["username"] or f"id{r['user_id']}"
        lines.append(f"{medal} {name} — <b>{r['balance']}</b>")
    return "\n".join(lines)


def friends_text(user_id: int) -> str:
    me = await_bot_username = getattr(dp, "bot_username", "") or "voonupbot"
    link = f"https://t.me/{me}?start=ref_{user_id}"
    refs = db.referrals(user_id)
    return (
        f"👥 <b>Друзья</b>\n\n"
        f"Приглашено: <b>{len(refs)}</b>\n"
        f"Заработано с друзей: <b>{db.ref_earned(user_id)}</b>\n"
        f"Твой процент с заработка друга: <b>{REFERRAL_PERCENT}%</b>\n\n"
        f"🔗 Твоя ссылка:\n<code>{link}</code>"
    )


# ─────────────────────────── хэндлеры ───────────────────────────

@dp.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject):
    ref = None
    arg = (command.args or "").strip()
    if arg.startswith("ref_"):
        try:
            ref = int(arg[4:])
        except ValueError:
            ref = None

    user = message.from_user
    row, is_new = db.ensure_user(user.id, user.username, user.first_name, ref)

    if is_new and row["referrer_id"]:
        try:
            await message.bot.send_message(
                row["referrer_id"],
                f"🎉 По твоей ссылке пришёл новый друг: "
                f"<b>{user.first_name or 'игрок'}</b>!\n"
                f"Ты будешь получать {REFERRAL_PERCENT}% с его заработка.",
            )
        except Exception:  # noqa: BLE001 — пользователь мог заблокировать бота
            pass

    await message.answer(
        f"🌙 <b>Добро пожаловать в {BOT_NAME}!</b>\n\n"
        f"Здесь ты выполняешь задания и получаешь очки.\n"
        f"Баланс: <b>{row['balance']}</b> очков\n\n"
        f"Открывай мини-приложение и начинай 👇",
        reply_markup=main_menu(),
    )


@dp.message(Command("menu"))
async def cmd_menu(message: Message):
    await message.answer("Меню VoonUp:", reply_markup=main_menu())


@dp.message(Command("app"))
async def cmd_app(message: Message):
    if not WEBAPP_URL:
        await message.answer("⚠️ WEBAPP_URL не задан на хостинге.")
        return
    await message.answer(
        "🚀 Открывай мини-приложение:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Открыть VoonUp", web_app=WebAppInfo(url=WEBAPP_URL))
        ]]),
    )


@dp.message(Command("balance"))
async def cmd_balance(message: Message):
    await message.answer(profile_text(message.from_user.id))


@dp.message(Command("friends"))
async def cmd_friends(message: Message):
    await message.answer(friends_text(message.from_user.id))


@dp.message(Command("top"))
async def cmd_top(message: Message):
    await message.answer(top_text())


@dp.message(Command("withdraw"))
async def cmd_withdraw(message: Message, command: CommandObject):
    raw = (command.args or "").strip()
    if not raw.isdigit():
        await message.answer(f"Формат: <code>/withdraw 100</code>\nМинимум {MIN_WITHDRAW} очков")
        return
    amount = int(raw)
    if amount < MIN_WITHDRAW:
        await message.answer(f"Минимум {MIN_WITHDRAW} очков")
        return
    if not db.create_withdrawal(message.from_user.id, amount):
        await message.answer("Недостаточно очков")
        return
    row = db.get_user(message.from_user.id)
    await message.answer(
        f"✅ Заявка на вывод <b>{amount}</b> очков создана.\n"
        f"Остаток: <b>{row['balance']}</b>"
    )


# ─────────────────────────── колбэки ───────────────────────────

@dp.callback_query(F.data == "menu")
async def cb_menu(call: CallbackQuery):
    await call.message.edit_text("Меню VoonUp:", reply_markup=main_menu())
    await call.answer()


@dp.callback_query(F.data == "profile")
async def cb_profile(call: CallbackQuery):
    await call.message.edit_text(profile_text(call.from_user.id), reply_markup=back_kb())
    await call.answer()


@dp.callback_query(F.data == "tasks")
async def cb_tasks(call: CallbackQuery):
    await call.message.edit_text(tasks_text(call.from_user.id), reply_markup=back_kb())
    await call.answer()


@dp.callback_query(F.data == "top")
async def cb_top(call: CallbackQuery):
    await call.message.edit_text(top_text(), reply_markup=back_kb())
    await call.answer()


@dp.callback_query(F.data == "friends")
async def cb_friends(call: CallbackQuery):
    await call.message.edit_text(friends_text(call.from_user.id), reply_markup=back_kb())
    await call.answer()


# ─────────────────────────── админ ───────────────────────────

def is_owner(user_id: int) -> bool:
    return OWNER_ID != 0 and user_id == OWNER_ID


def admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats")],
        [InlineKeyboardButton(text="➕ Добавить задание", callback_data="adm:add")],
        [InlineKeyboardButton(text="🗑 Задания", callback_data="adm:list")],
    ])


@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Команда доступна только владельцу.")
        return
    await message.answer("🛠 <b>Админ-панель VoonUp</b>", reply_markup=admin_kb())


@dp.callback_query(F.data == "adm:stats")
async def adm_stats(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    s = db.stats()
    await call.message.edit_text(
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: <b>{s['users']}</b>\n"
        f"✅ Выполнено заданий: <b>{s['done']}</b>\n"
        f"💰 Очков на балансах: <b>{s['balance']}</b>\n"
        f"💼 Активных заданий: <b>{s['tasks']}</b>",
        reply_markup=admin_kb(),
    )
    await call.answer()


@dp.message(Command("addtask"))
async def cmd_addtask(message: Message, command: CommandObject):
    if not is_owner(message.from_user.id):
        return
    raw = (command.args or "").strip()
    if "|" not in raw:
        await message.answer("Формат: <code>/addtask Название | 5 | описание</code>")
        return
    parts = [p.strip() for p in raw.split("|")]
    title = parts[0]
    try:
        reward = int(parts[1]) if len(parts) > 1 else 1
    except ValueError:
        await message.answer("Награда — целое число")
        return
    desc = parts[2] if len(parts) > 2 else ""
    if not title or reward < 1:
        await message.answer("Название не пустое, награда ≥ 1")
        return
    db.add_task(title, reward, desc)
    await message.answer(f"✅ Задание добавлено: <b>{title}</b> (+{reward})")


@dp.callback_query(F.data == "adm:list")
async def adm_list(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    rows = db.active_tasks()
    kb = [
        [InlineKeyboardButton(
            text=f"❌ #{t['id']} {t['title']}", callback_data=f"adm:del:{t['id']}"
        )]
        for t in rows
    ]
    kb.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:back")])
    text = "\n".join(f"#{t['id']} {t['title']} (+{t['reward']})" for t in rows) or "Заданий нет."
    await call.message.edit_text(
        "🗑 <b>Задания</b>\n\n" + text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("adm:del:"))
async def adm_del(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    task_id = int(call.data.split(":")[2])
    db.deactivate_task(task_id)
    await call.answer("Задание отключено")
    await adm_list(call)


@dp.callback_query(F.data == "adm:back")
async def adm_back(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await call.message.edit_text("🛠 <b>Админ-панель VoonUp</b>", reply_markup=admin_kb())
    await call.answer()


# ─────────────────────────── запуск ───────────────────────────

async def setup_menu_button(bot: Bot):
    if not WEBAPP_URL:
        log.warning("WEBAPP_URL не задан — кнопка мини-приложения отключена")
        return
    try:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="VoonUp", web_app=WebAppInfo(url=WEBAPP_URL))
        )
        log.info("Кнопка меню мини-приложения установлена: %s", WEBAPP_URL)
    except Exception as exc:  # noqa: BLE001
        log.warning("Не удалось установить кнопку меню: %s", exc)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN не задан в переменных окружения")

    db.init_db()
    httpd = start_server(PORT)
    log.info("HTTP-сервер мини-приложения слушает порт %s", PORT)

    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    dp.bot_username = me.username
    log.info("VoonUp запущен как @%s, владелец ID=%s", me.username, OWNER_ID or "не задан")
    await setup_menu_button(bot)

    try:
        await dp.start_polling(bot)
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Остановлено")
    except Exception as exc:  # noqa: BLE001
        log.exception("Критическая ошибка запуска: %s", exc)
        raise SystemExit(1)
