"""Точка входа Telegram-бота MoonUp (aiogram 3)."""
import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import db
from config import (
    BOT_TOKEN,
    MIN_WITHDRAW,
    OWNER_ID,
    POINTS_PER_TASK,
    REFERRAL_PERCENT,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("moonup")

dp = Dispatcher()

MAIN_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="📋 Задания", callback_data="tasks")],
        [
            InlineKeyboardButton(text="👤 Профиль", callback_data="profile"),
            InlineKeyboardButton(text="🏆 Топ", callback_data="top"),
        ],
        [InlineKeyboardButton(text="👥 Рефералы", callback_data="refs")],
    ]
)


def profile_text(user_id: int) -> str:
    u = db.get_user(user_id)
    if not u:
        return "Профиль не найден. Нажми /start."
    return (
        f"👤 <b>Профиль</b>\n\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n"
        f"💰 Баланс: <b>{u['balance']}</b> очков\n"
        f"📈 Всего заработано: {u['earned_total']}\n"
        f"👥 Приглашено: {db.referrals_count(user_id)}\n"
        f"🎁 С рефералов: {db.referrals_earned(user_id)}\n\n"
        f"<i>1 задание = {POINTS_PER_TASK} очко, "
        f"рефереру — {REFERRAL_PERCENT}% от заработка друга.</i>"
    )


def tasks_text() -> str:
    lines = ["📋 <b>Задания</b>\n"]
    for t in db.active_tasks():
        lines.append(f"• {t['title']} — <b>+{t['reward']}</b>")
    lines.append("\nНажми на задание, чтобы выполнить его.")
    return "\n".join(lines)


def tasks_kb(user_id: int) -> InlineKeyboardMarkup:
    rows = []
    for t in db.active_tasks():
        mark = "✅" if db.is_completed(user_id, t["id"]) else "▶️"
        rows.append(
            [InlineKeyboardButton(
                text=f"{mark} {t['title']} (+{t['reward']})",
                callback_data=f"task:{t['id']}",
            )]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def refs_text(bot_username: str, user_id: int) -> str:
    link = f"https://t.me/{bot_username}?start={user_id}"
    return (
        f"👥 <b>Рефералы</b>\n\n"
        f"Твоя ссылка:\n<code>{link}</code>\n\n"
        f"Приглашено: <b>{db.referrals_count(user_id)}</b>\n"
        f"Заработано с них: <b>{db.referrals_earned(user_id)}</b>\n\n"
        f"<i>Ты получаешь {REFERRAL_PERCENT}% от каждого заработанного очка друга.</i>"
    )


@dp.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, bot: Bot):
    referrer_id = None
    if command.args and command.args.isdigit():
        referrer_id = int(command.args)

    is_new = db.register_user(
        message.from_user.id, message.from_user.username,
        message.from_user.first_name, referrer_id,
    )
    u = db.get_user(message.from_user.id)

    text = (
        f"🌙 Привет, {message.from_user.first_name}!\n\n"
        f"Это MoonUp — выполняй задания и копи очки.\n"
        f"• 1 задание = {POINTS_PER_TASK} очко\n"
        f"• За друга — {REFERRAL_PERCENT}% от его заработка\n"
    )
    if is_new and u and u["referrer_id"]:
        text += "\n🎁 Ты пришёл по приглашению — бонус другу уже начислен за первое задание."
    text += f"\n💰 Твой баланс: <b>{u['balance']}</b>"

    await message.answer(text, reply_markup=MAIN_KB)


@dp.message(Command("menu"))
async def cmd_menu(message: Message):
    db.register_user(message.from_user.id, message.from_user.username,
                     message.from_user.first_name)
    await message.answer("Главное меню:", reply_markup=MAIN_KB)


@dp.callback_query(F.data == "menu")
async def cb_menu(call: CallbackQuery):
    await call.message.edit_text("Главное меню:", reply_markup=MAIN_KB)
    await call.answer()


@dp.callback_query(F.data == "profile")
async def cb_profile(call: CallbackQuery):
    await call.message.edit_text(
        profile_text(call.from_user.id),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")]
        ]),
    )
    await call.answer()


@dp.callback_query(F.data == "tasks")
async def cb_tasks(call: CallbackQuery):
    await call.message.edit_text(
        tasks_text(), reply_markup=tasks_kb(call.from_user.id)
    )
    await call.answer()


@dp.callback_query(F.data.startswith("task:"))
async def cb_task(call: CallbackQuery):
    task_id = int(call.data.split(":", 1)[1])
    reward = db.complete_task(call.from_user.id, task_id)

    if reward == 0:
        await call.answer("Уже выполнено или задание недоступно.", show_alert=True)
    else:
        await call.answer(f"Готово! +{reward} очко", show_alert=True)

    u = db.get_user(call.from_user.id)
    await call.message.edit_text(
        tasks_text() + f"\n\n💰 Баланс: <b>{u['balance']}</b>",
        reply_markup=tasks_kb(call.from_user.id),
    )


@dp.callback_query(F.data == "refs")
async def cb_refs(call: CallbackQuery, bot: Bot):
    me = await bot.get_me()
    await call.message.edit_text(
        refs_text(me.username, call.from_user.id),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")]
        ]),
    )
    await call.answer()


@dp.callback_query(F.data == "top")
async def cb_top(call: CallbackQuery):
    rows = db.top_users(10)
    lines = ["🏆 <b>Топ игроков</b>\n"]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    for i, r in enumerate(rows, 1):
        name = r["first_name"] or r["username"] or str(r["user_id"])
        lines.append(f"{medals.get(i, f'{i}.')} {name} — <b>{r['balance']}</b>")
    await call.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")]
        ]),
    )
    await call.answer()


@dp.message(Command("balance"))
async def cmd_balance(message: Message):
    await message.answer(profile_text(message.from_user.id))


# ─────────────────────────── АДМИН-ПАНЕЛЬ ───────────────────────────

def is_owner(user_id: int) -> bool:
    return OWNER_ID != 0 and user_id == OWNER_ID


def admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats")],
        [InlineKeyboardButton(text="➕ Добавить задание", callback_data="adm:add")],
        [InlineKeyboardButton(text="🗑 Список заданий", callback_data="adm:list")],
    ])


@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    if not is_owner(message.from_user.id):
        await message.answer("Команда доступна только владельцу.")
        return
    await message.answer("🛠 <b>Админ-панель</b>", reply_markup=admin_kb())


@dp.callback_query(F.data == "adm:stats")
async def adm_stats(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    with db.connect() as conn:
        users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        done = conn.execute("SELECT COUNT(*) AS c FROM completed").fetchone()["c"]
        bal = conn.execute("SELECT COALESCE(SUM(balance),0) AS s FROM users").fetchone()["s"]
    await call.message.edit_text(
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: <b>{users}</b>\n"
        f"✅ Выполнено заданий: <b>{done}</b>\n"
        f"💰 Очков на балансах: <b>{bal}</b>",
        reply_markup=admin_kb(),
    )
    await call.answer()


@dp.callback_query(F.data == "adm:add")
async def adm_add(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await call.message.answer(
        "Отправь задание в формате:\n<code>Название | награда</code>\n\n"
        "Например:\n<code>Посмотреть видео | 1</code>"
    )
    await call.answer()


@dp.message(Command("addtask"))
async def cmd_addtask(message: Message, command: CommandObject):
    if not is_owner(message.from_user.id):
        return
    raw = (command.args or "").strip()
    if "|" not in raw:
        await message.answer("Формат: <code>/addtask Название | 1</code>")
        return
    title, _, reward_raw = raw.partition("|")
    title = title.strip()
    try:
        reward = int(reward_raw.strip())
    except ValueError:
        await message.answer("Награда должна быть целым числом.")
        return
    if not title or reward < 1:
        await message.answer("Название не пустое, награда ≥ 1.")
        return
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO tasks (title, reward) VALUES (?, ?)", (title, reward)
        )
    await message.answer(f"✅ Задание добавлено: <b>{title}</b> (+{reward})")


@dp.callback_query(F.data == "adm:list")
async def adm_list(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    rows = db.active_tasks()
    lines = ["🗑 <b>Задания</b> (нажми, чтобы отключить)\n"]
    kb = []
    for t in rows:
        lines.append(f"#{t['id']} {t['title']} (+{t['reward']})")
        kb.append([InlineKeyboardButton(
            text=f"❌ #{t['id']} {t['title']}", callback_data=f"adm:del:{t['id']}"
        )])
    kb.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:back")])
    await call.message.edit_text(
        "\n".join(lines) if rows else "Заданий нет.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("adm:del:"))
async def adm_del(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    task_id = int(call.data.split(":")[2])
    with db.connect() as conn:
        conn.execute("UPDATE tasks SET is_active = 0 WHERE id = ?", (task_id,))
    await call.answer("Задание отключено")
    await adm_list(call)


@dp.callback_query(F.data == "adm:back")
async def adm_back(call: CallbackQuery):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await call.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_kb())
    await call.answer()


@dp.message(Command("withdraw"))
async def cmd_withdraw(message: Message):
    u = db.get_user(message.from_user.id)
    if not u:
        await message.answer("Сначала нажми /start.")
        return
    if u["balance"] < MIN_WITHDRAW:
        await message.answer(
            f"Минимум для вывода — {MIN_WITHDRAW} очков.\n"
            f"У тебя: <b>{u['balance']}</b>."
        )
    else:
        await message.answer(
            "Заявка на вывод принята (демо). Выплаты пока не подключены."
        )


@dp.message(F.text)
async def fallback(message: Message):
    await message.answer("Используй меню 👇", reply_markup=MAIN_KB)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN не задан в переменных окружения")
    db.init_db()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    log.info("MoonUp запущен как @%s, владелец ID=%s", me.username, OWNER_ID or "не задан")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Остановлено")
    except Exception as e:  # noqa: BLE001
        log.exception("Критическая ошибка запуска: %s", e)
        raise SystemExit(1)
