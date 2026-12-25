# Mili Telegram AI

The Bot API bot is a private control panel. Telethon connects the separate Telegram account used by Mili.

## Environment variables

Required:
- `TELEGRAM_BOT_TOKEN` — control bot token from BotFather.
- `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` — from https://my.telegram.org.
- `TELEGRAM_SESSION` — Telethon StringSession for the Telegram account Mili uses.
- `XEROSHARC_API_KEY` — API key.

The owner ID is currently set in code to `8742164697`. The API base URL and model default to `https://xerosharc.site/v1` and `gpt-6-luna`. The database defaults to `mili.sqlite3`.

## Commands
- `/mili_on` — connect the user account immediately.
- `/mili_off` — disconnect it manually.
- `/status` — connection, schedule and chat count.
- `/chats` — list chats where Mili may reply.
- `/removechat ID` — remove a chat from Mili's reply list (does not leave it).
- `/myid` — show your Telegram ID.

## Add a chat
1. Start the control bot and send `/mili_on` once, or wait for its automatic start between 09:00 and 21:00 Moscow time.
2. Send a public `https://t.me/username` link or a private invite link to the control bot in a private chat.
3. The account attempts to join and saves the chat in its local SQLite list.
4. Mili only replies in saved chats when directly mentioned, replied to, or addressed by name.

Only links you send to the private control bot are processed. Expired links, approval-required groups, restricted chats, and inaccessible links may fail. This does not bypass Telegram restrictions or join-request approval.

## Schedule
- Time zone: `Europe/Moscow`.
- 09:00–21:00: Mili is allowed to reply and the scheduler connects the user account if needed.
- 21:00–09:00: the user account remains connected, but Mili does not reply.
- The control bot remains available around the clock.

The scheduler checks every 30 seconds. The host must keep the Python process running continuously.

## Hosting
Install with `pip install -r requirements.txt` and use start command `python -m mili.main`. Use a persistent Python worker/process and persistent storage for `mili.sqlite3`; otherwise the saved chat list and conversation history may be lost on restart.

## Security
- Never share the BotFather token, API hash, API key, login code, 2FA password, or StringSession.
- Store secrets only in private host environment variables, never in GitHub.
- A StringSession can grant access to the Telegram account; treat it like a password.
- Use only an account you control and chats where automation is permitted. Joining many chats automatically can trigger Telegram limits. Mili does not bypass invite approval, membership requirements, or platform restrictions.
- If asked whether it is AI, Mili must answer honestly.
