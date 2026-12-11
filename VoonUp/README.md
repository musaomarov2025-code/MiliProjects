# 🟢 VoonUp — Telegram-бот + Mini App

Копия структуры MoonUp, но в фирменных цветах **чёрный + зелёный**.
Бот: **@voonupbot**

## 📱 Мини-приложение

Папка `webapp/` — самостоятельное SPA без сборки (чистые HTML/CSS/JS):

| Файл | Назначение |
|---|---|
| `webapp/index.html` | точка входа, подключает `telegram-web-app.js` |
| `webapp/assets/style.css` | тема чёрный/зелёный, все токены в `:root` |
| `webapp/assets/app.js` | API-слой: сервер через `initData` или демо-режим в браузере |
| `webapp/assets/ui.js` | экраны и роутинг (SPA) |
| `webapp/assets/favicon.svg` | логотип-луна |

Экраны: **Главная** (баланс, быстрый старт, задания), **Задания**, **Топ**,
**Друзья** (реф-ссылка + список), **Профиль** (вывод, история).

Открыть в браузере без бота — просто откройте `webapp/index.html`, включится
демо-режим на localStorage.

## 🎨 Тема

```
фон        #050807 / #080d0b   (чёрный)
акцент     #12a150 → #2ee06f   (зелёный)
CTA        #b6ff3c → #7ee000   (лайм)
текст      #eafff2 / #9dbfad
```
Всё меняется в одном месте — `webapp/assets/style.css`, блок `:root`.

## ⚙️ Переменные окружения

| Переменная | Обязательно | Значение |
|---|---|---|
| `BOT_TOKEN` | ✅ | токен от @BotFather |
| `OWNER_ID` | ✅ | `8742164697` |
| `WEBAPP_URL` | ✅ | публичный HTTPS-адрес мини-приложения |
| `PORT` | ✅ | `3000` — должен совпадать с «Портом веб-приложения» на BotHost |
| `DB_PATH` | — | путь к SQLite (по умолчанию `voonup.db`) |

## 🚀 Деплой на BotHost

1. Проект → тип **Python**, загрузить файлы (без `libs/`).
2. Главный файл: `bot.py`, команда запуска `python bot.py`.
3. Зависимости: `pip install -r requirements.txt`.
4. Прописать переменные `BOT_TOKEN`, `OWNER_ID`, `WEBAPP_URL`.
5. Запустить. В логах должно быть:
   ```
   INFO HTTP-сервер мини-приложения слушает порт 8080
   INFO VoonUp запущен как @voonupbot, владелец ID=8742164697
   INFO Кнопка меню мини-приложения установлена: https://...
   ```

> Бот и мини-приложение живут в **одном процессе**: `bot.py` поднимает и polling,
> и HTTP-сервер на `PORT`. Отдельный веб-сервис не нужен.

⚠️ Один экземпляр бота на токен. `TelegramConflictError` = запущена вторая копия.

## 🔐 Безопасность мини-приложения

Каждый запрос к `/api/*` несёт заголовок `X-Init-Data`. Сервер (`initdata.py`)
проверяет HMAC-подпись Telegram и срок жизни `auth_date` — подделать баланс
из браузера нельзя.

## 🌐 API

| Метод | Путь | Что делает |
|---|---|---|
| GET | `/api/me` | профиль, баланс, реф-ссылка |
| GET | `/api/tasks` | задания + отметка «выполнено» |
| POST | `/api/tasks/{id}/complete` | начислить очки (один раз) |
| GET | `/api/top` | топ-20 |
| GET | `/api/friends` | рефералы и заработок |
| GET | `/api/history` | история операций |
| POST | `/api/withdraw` | заявка на вывод |

## 💰 Экономика

| Правило | Значение |
|---|---|
| За задание | 1 очко (по умолчанию) |
| Рефереру | 10% от заработка друга |
| Минимум на вывод | 50 очков |

## 👤 Команды бота

`/start`, `/start ref_<id>`, `/menu`, `/app`, `/balance`, `/friends`, `/top`,
`/withdraw 100`

Админ (`OWNER_ID`): `/admin`, `/addtask Название | 5 | описание`

## 🧪 Тесты

```bash
python3 test_logic.py     # 29 проверок: БД, начисления, рефералы, initData
python3 check_token.py    # токен + связь с Telegram
```

## 📁 Структура

```
VoonUp/
├── bot.py            # aiogram 3: хэндлеры, админка, меню-кнопка
├── api_server.py     # HTTP API + раздача webapp/ (http.server)
├── initdata.py       # проверка подписи Telegram initData
├── db.py             # SQLite: users, tasks, completed, ref_bonus, withdrawals
├── config.py         # настройки из env
├── webapp/           # мини-приложение
├── test_logic.py     # тесты
├── check_token.py    # проверка токена
├── requirements.txt  # aiogram==3.34.0
├── Procfile          # worker: python bot.py
└── runtime.txt       # python-3.11.9
```
