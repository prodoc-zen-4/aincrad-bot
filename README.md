# Discord Reminder Bot (Python)

This bot sends repeated reminder messages to a target channel and mentions a target role each time.

It now has only one slash command: `/start_reminder`.

## Behavior
- `/start_reminder` reads the first valid reminder entry from `reminders.json`
- Sends immediately
- Repeats every `hours`

## Setup
1. Create and activate a virtual environment (optional but recommended).
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Create a `.env` file based on `.env.example`:

```env
DISCORD_BOT_TOKEN=your_real_bot_token
```

4. Invite your bot to your server with these permissions:
- Send Messages
- View Channel
- Mention Everyone, here, and All Roles
- Use Slash Commands

## reminders.json
Create and edit `reminders.json` in the project root.

Example format:

```json
{
	"reminders": [
		{
			"name": "blah_blah_ping",
			"channel_id": 123456789012345678,
			"role_id": 123456789012345678,
			"hours": 2,
			"message": "Start now."
		}
	]
}
```

Each reminder needs:
- `channel_id`
- `role_id`
- `hours`
- `message`

## Run
```bash
python bot.py
```

## Slash Commands
- `/start_reminder`

## Example
```text
/start_reminder
```
