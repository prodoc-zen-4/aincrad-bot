import asyncio
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("reminder-bot")
REMINDERS_FILE = Path("reminders.json")


@dataclass
class ReminderConfig:
    channel_id: int
    role_id: int
    hours: float
    message: str


class ReminderBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)

        self.active_tasks: dict[int, asyncio.Task] = {}
        self.guild_commands_synced = False

    async def setup_hook(self) -> None:
        # Register slash commands globally.
        await self.tree.sync()
        logger.info("Slash commands synced.")


bot = ReminderBot()


def normalize_bot_token(raw_token: str) -> str:
    token = raw_token.strip().strip('"').strip("'")
    if token.lower().startswith("bot "):
        token = token[4:].strip()
    return token


def validate_bot_token_shape(token: str) -> tuple[bool, str]:
    if not token:
        return False, "DISCORD_BOT_TOKEN is missing. Add it to your .env file."

    placeholders = {
        "your_bot_token_here",
        "your_real_bot_token",
        "changeme",
    }
    if token.lower() in placeholders:
        return False, "DISCORD_BOT_TOKEN is still a placeholder value."

    # Discord bot tokens are three parts separated by dots.
    if token.count(".") != 2:
        return False, (
            "DISCORD_BOT_TOKEN does not look like a Discord bot token. "
            "Use the Bot Token from Discord Developer Portal (not Client Secret / Public Key)."
        )

    return True, ""


def load_default_reminder() -> ReminderConfig:
    if not REMINDERS_FILE.exists():
        raise RuntimeError("reminders.json not found.")

    with REMINDERS_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    reminder_items = data.get("reminders", [])
    if not isinstance(reminder_items, list):
        raise RuntimeError("Invalid reminders.json format: 'reminders' must be a list.")

    for item in reminder_items:
        if not isinstance(item, dict):
            continue

        try:
            config = ReminderConfig(
                channel_id=int(item["channel_id"]),
                role_id=int(item["role_id"]),
                hours=float(item["hours"]),
                message=str(item.get("message", "Time to start.")),
            )
            if config.hours <= 0:
                continue
            return config
        except (KeyError, TypeError, ValueError):
            continue

    raise RuntimeError("No valid reminder found in reminders.json.")


async def validate_role_for_guild(guild: discord.Guild, role_id: int) -> bool:
    role = guild.get_role(role_id)
    if role is not None:
        return True

    try:
        role = await guild.fetch_role(role_id)
        return role is not None
    except Exception:
        return False


async def validate_channel_for_guild(channel_id: int, guild_id: int) -> tuple[bool, str]:
    try:
        channel = bot.get_channel(channel_id)
        if channel is None:
            channel = await bot.fetch_channel(channel_id)
    except Exception:
        return False, "Channel not found or inaccessible. Double-check the channel_id."

    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        return False, "channel_id must point to a text channel or thread."

    channel_guild = getattr(channel, "guild", None)
    if channel_guild is None or channel_guild.id != guild_id:
        return False, "The channel_id must belong to this server."

    return True, ""


def start_or_replace_reminder(config: ReminderConfig) -> None:
    task = bot.active_tasks.get(config.channel_id)
    if task and not task.done():
        task.cancel()

    bot.active_tasks[config.channel_id] = asyncio.create_task(reminder_worker(config))


async def send_role_ping(channel_id: int, role_id: int, message: str) -> None:
    channel = bot.get_channel(channel_id)
    if channel is None:
        channel = await bot.fetch_channel(channel_id)

    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        raise TypeError("Channel ID must be a text channel or thread.")

    content = f"<@&{role_id}> {message}"
    await channel.send(
        content,
        allowed_mentions=discord.AllowedMentions(roles=True, users=False, everyone=False),
    )


async def reminder_worker(config: ReminderConfig) -> None:
    interval_seconds = int(config.hours * 3600)
    while True:
        try:
            await send_role_ping(config.channel_id, config.role_id, config.message)
            logger.info(
                "Reminder sent: channel=%s role=%s",
                config.channel_id,
                config.role_id,
            )
        except Exception as exc:
            logger.exception("Failed to send reminder: %s", exc)

        await asyncio.sleep(interval_seconds)


@bot.tree.command(name="start_reminder", description="Start reminder using reminders.json")
async def start_reminder(interaction: discord.Interaction) -> None:
    target_guild = interaction.guild
    if target_guild is None:
        await interaction.response.send_message("This command must be used inside a server channel.", ephemeral=True)
        return

    try:
        config = load_default_reminder()
    except RuntimeError as exc:
        await interaction.response.send_message(
            str(exc),
            ephemeral=True,
        )
        return

    role_exists = await validate_role_for_guild(target_guild, config.role_id)
    if not role_exists:
        await interaction.response.send_message(
            "Role from reminders.json was not found in this server.",
            ephemeral=True,
        )
        return

    channel_ok, channel_error = await validate_channel_for_guild(config.channel_id, target_guild.id)
    if not channel_ok:
        await interaction.response.send_message(channel_error, ephemeral=True)
        return

    start_or_replace_reminder(config)

    await interaction.response.send_message(
        (
            "Reminder started from reminders.json and sent immediately.\n"
            f"Repeats every {config.hours} hour(s).\n"
            f"Channel ID: {config.channel_id}\n"
            f"Role ID: {config.role_id}"
        ),
        ephemeral=True,
    )


@bot.event
async def on_ready() -> None:
    logger.info("Logged in as %s", bot.user)
    if bot.guild_commands_synced:
        return

    for guild in bot.guilds:
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)
        logger.info("Synced slash commands to guild: %s (%s)", guild.name, guild.id)

    bot.guild_commands_synced = True


def main() -> None:
    load_dotenv()
    token_raw = os.getenv("DISCORD_BOT_TOKEN", "")
    token = normalize_bot_token(token_raw)

    token_ok, token_error = validate_bot_token_shape(token)
    if not token_ok:
        raise RuntimeError(token_error)

    try:
        bot.run(token)
    except discord.LoginFailure as exc:
        raise RuntimeError(
            "Discord rejected the token. Regenerate your Bot Token in Discord Developer Portal, "
            "update DISCORD_BOT_TOKEN in .env, then restart the bot."
        ) from exc


if __name__ == "__main__":
    main()
