"""Проверка токена VoonUp и доступности мини-приложения."""
import asyncio
import os
import sys

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

TOKEN = os.getenv("BOT_TOKEN", "").strip()

if not TOKEN:
    print("BOT_TOKEN пуст")
    sys.exit(1)

print(f"длина токена: {len(TOKEN)}, формат: {'ок' if ':' in TOKEN else 'НЕВЕРНЫЙ'}")


async def check():
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try:
        me = await bot.get_me()
        print(f"✅ Токен рабочий: @{me.username} (id={me.id})")
        info = await bot.get_web_app_info() if hasattr(bot, "get_web_app_info") else None
        if info:
            print(info)
        return True
    except Exception as e:
        print(f"❌ Ошибка: {type(e).__name__}: {e}")
        return False
    finally:
        await bot.session.close()


sys.exit(0 if asyncio.run(check()) else 2)
