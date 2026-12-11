"""VoonUp — настройки. Токен только из переменных окружения."""
import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("DB_PATH", os.path.join(BASE_DIR, "voonup.db"))

# Публичный адрес мини-приложения (HTTPS). На BotHost задаётся переменной WEBAPP_URL.
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip().rstrip("/")

# Папка со статикой мини-приложения
WEBAPP_DIR = os.path.join(BASE_DIR, "webapp")

# HTTP-сервер для мини-приложения (внутри того же процесса, что и бот)
PORT = int(os.getenv("PORT", "8080") or 8080)

# --- Экономика ---
POINTS_PER_TASK = 1
REFERRAL_PERCENT = 10
START_BONUS = 0
MIN_WITHDRAW = 50

# Насколько назад разрешён initData мини-приложения (сек)
INITDATA_TTL = 86400
