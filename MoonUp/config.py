"""Настройки проекта MoonUp.

Токен НЕ хранится в файлах: он читается из переменной окружения BOT_TOKEN.
"""
import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

# ID владельца: ему доступна админ-панель
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)

DB_PATH = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "moonup.db"))

# --- Экономика ---
POINTS_PER_TASK = 1        # очков за выполненное задание
REFERRAL_PERCENT = 10      # % от заработка реферала идёт пригласившему

# Стартовый бонус новичку (можно поставить 0)
START_BONUS = 0

# Минимум для вывода (заглушка, выплаты не реализованы)
MIN_WITHDRAW = 50
