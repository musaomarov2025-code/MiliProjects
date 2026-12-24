# Mili Telegram AI

A small Telegram group-chat assistant using Telethon (a Telegram user client) and an OpenAI-compatible XEROSHARC API.

## Important
- Use only an account you control and groups where you have permission to use automation.
- Telegram may restrict accounts that automate user activity. Start with one test group and low activity.
- Mili must answer honestly if asked whether she is an AI.
- Never share your Telegram session string, API keys, passwords, or 2FA code.

## Setup
1. Create Telegram API credentials at https://my.telegram.org.
2. Get an API key from your model provider.
3. Copy `.env.example` to `.env` and fill in the values.
4. Add the numeric group chat ID(s) to `ALLOWED_CHAT_IDS`, comma-separated.
5. Install dependencies: `pip install -r requirements.txt`.
6. Run: `python -m mili.main`.
7. On first run, follow the terminal prompt to sign in to Telegram. Keep the generated session secret.

## Render
Create a **Background Worker**:
- Root Directory: `MiliTelegramAI`
- Build Command: `pip install -r requirements.txt`
- Start Command: `python -m mili.main`

Set environment variables in Render instead of uploading `.env`. For a persistent SQLite database, attach a persistent disk and set `DB_PATH` to a path on that disk.

## Behaviour
- Direct/private messages are ignored.
- Only group chats listed in `ALLOWED_CHAT_IDS` are processed.
- Mili replies when mentioned, replied to, or addressed by name.
- Optional occasional participation is rate-limited and can be disabled with `SPONTANEOUS_REPLIES=false`.
- Conversation history is stored locally in SQLite.
