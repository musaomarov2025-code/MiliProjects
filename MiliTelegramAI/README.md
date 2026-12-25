# Mili Telegram AI — control bot + user account

The Bot API bot is only a private remote control. The separate Telegram account is connected with Telethon and sends Mili's group replies.

## Commands
- `/myid` — show your numeric Telegram user ID.
- `/mili_on` — connect the Telethon account.
- `/mili_off` — disconnect the Telethon account.
- `/status` — show whether Mili is connected.

Only the Telegram account whose ID is configured in `CONTROL_USER_ID` can start, stop, or inspect Mili. Keep the control bot private.

## Hosting setup
1. Create a bot with BotFather and put its token in `TELEGRAM_BOT_TOKEN`.
2. Start the control bot once, send it `/myid`, and copy your numeric ID into `CONTROL_USER_ID`.
3. Set `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` from https://my.telegram.org.
4. Set `TELEGRAM_SESSION` to a Telethon StringSession created for the Telegram account Mili should use.
5. Set `XEROSHARC_API_KEY`, `XEROSHARC_BASE_URL`, and `MODEL`.
6. Set `ALLOWED_CHAT_IDS` to comma-separated numeric IDs of groups where Mili is allowed to reply.
7. Install: `pip install -r requirements.txt`.
8. Start command: `python -m mili.main`.

The hosting service must run a persistent Python process and allow outbound Telegram connections. The control bot stays online while the user account is stopped; `/mili_on` and `/mili_off` only control the Telethon account.

## Security and limitations
- Never send the BotFather token, API hash, API key, login code, 2FA password, or StringSession to anyone.
- Store secrets only in the host's private environment-variable settings, not in GitHub.
- Anyone who obtains the StringSession may be able to access that Telegram account. Treat it like a password.
- Use only an account you control and groups where participants/admins permit automation. Telegram may limit accounts for automated activity.
- Mili must be transparent that it is an AI assistant if asked.
- Private messages to the Telethon account are ignored. Only IDs in `ALLOWED_CHAT_IDS` are processed.
- Spontaneous replies are disabled by default.
