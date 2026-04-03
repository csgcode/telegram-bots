from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from telegram import Message, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from jellyfin_telegram_bot.config import AppConfig
from jellyfin_telegram_bot.storage import ensure_directory, reserve_output_path

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class MediaReference:
    chat_id: int
    message_id: int
    file_id: str
    file_unique_id: str
    filename: str | None
    mime_type: str | None


class JellyfinTelegramBot:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.pending_media: dict[tuple[int, int], MediaReference] = {}

    def build_application(self) -> Application:
        app = Application.builder().token(self.config.bot_token).build()
        app.bot_data["controller"] = self

        app.add_handler(CommandHandler("start", self.start))
        app.add_handler(CommandHandler("help", self.help_command))
        app.add_handler(CommandHandler("routes", self.routes_command))
        if self.config.default_route:
            app.add_handler(CommandHandler("save", self.route_command))
        for route_name in self.config.routes:
            app.add_handler(CommandHandler(route_name, self.route_command))
        app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, self.capture_media))
        app.add_handler(MessageHandler(filters.COMMAND, self.unknown_command))
        return app

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_allowed(update):
            await self._reject(update)
            return
        await update.effective_message.reply_text(
            "Send or forward a video, then reply with one of the route commands.\n"
            "Use /routes to list available destinations."
        )

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_allowed(update):
            await self._reject(update)
            return
        await update.effective_message.reply_text(
            "Workflow:\n"
            "1. Send or forward a video file.\n"
            "2. Reply to that message with /<route>.\n"
            "3. The bot stores it in the configured Jellyfin folder.\n\n"
            "If you do not reply, the bot uses your most recent media message in the same chat."
            f"{self._default_route_help()}"
        )

    async def routes_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_allowed(update):
            await self._reject(update)
            return
        routes = "\n".join(f"/{name} -> {path}" for name, path in self.config.routes.items())
        default_line = f"\n/save -> {self.config.routes[self.config.default_route]}" if self.config.default_route else ""
        await update.effective_message.reply_text(f"Available routes:\n{routes}{default_line}")

    async def capture_media(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_allowed(update):
            await self._reject(update)
            return

        message = update.effective_message
        media = _extract_media_reference(message)
        if media is None:
            return

        self.pending_media[(message.chat_id, message.from_user.id)] = media
        default_note = " Use /save for the default route." if self.config.default_route else ""
        await message.reply_text(
            "Media received. Reply with one of the route commands from /routes to save it."
            f"{default_note}"
        )

    async def route_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_allowed(update):
            await self._reject(update)
            return

        message = update.effective_message
        route_name = message.text.split()[0].lstrip("/").split("@", 1)[0].lower()
        if route_name == "save":
            if not self.config.default_route:
                await message.reply_text("No default route is configured. Use /routes and choose a specific route.")
                return
            route_name = self.config.default_route
        if route_name not in self.config.routes:
            await message.reply_text("Unknown route. Use /routes to list available destinations.")
            return

        media = self._get_target_media(message)
        if media is None:
            await message.reply_text(
                "No media found. Reply to a video with the route command, or send the video first and then retry."
            )
            return

        destination_dir = self.config.routes[route_name]
        ensure_directory(destination_dir)
        ensure_directory(self.config.temp_dir)

        telegram_file = await context.bot.get_file(media.file_id)
        output_path = reserve_output_path(destination_dir, media.filename, media.mime_type, media.file_unique_id)
        temp_path = self._temp_download_path(media, message, route_name)

        LOGGER.info("Downloading Telegram file for user=%s route=%s target=%s", message.from_user.id, route_name, output_path)
        try:
            await telegram_file.download_to_drive(custom_path=str(temp_path))
            temp_path.replace(output_path)
        except Exception:
            temp_path.unlink(missing_ok=True)
            output_path.unlink(missing_ok=True)
            raise

        self.pending_media[(media.chat_id, message.from_user.id)] = media
        await message.reply_text(f"Saved to {output_path}")

    async def unknown_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_allowed(update):
            await self._reject(update)
            return
        await update.effective_message.reply_text("Unknown command. Use /routes to list valid route commands.")

    def _get_target_media(self, message: Message) -> MediaReference | None:
        if message.reply_to_message:
            replied_media = _extract_media_reference(message.reply_to_message)
            if replied_media is not None:
                return replied_media

        return self.pending_media.get((message.chat_id, message.from_user.id))

    def _is_allowed(self, update: Update) -> bool:
        user = update.effective_user
        return bool(user and user.id in self.config.allowed_user_ids)

    async def _reject(self, update: Update) -> None:
        LOGGER.warning("Rejected user id=%s", getattr(update.effective_user, "id", None))
        if update.effective_message:
            await update.effective_message.reply_text("Access denied.")

    def _default_route_help(self) -> str:
        if not self.config.default_route:
            return ""
        return f"\n\nUse /save to store media in the default route: /{self.config.default_route}."

    def _temp_download_path(self, media: MediaReference, message: Message, route_name: str) -> Path:
        suffix = Path(media.filename or "").suffix or ".part"
        filename = (
            f"{media.file_unique_id}-{message.chat_id}-{message.message_id}-{message.from_user.id}-{route_name}{suffix}.part"
        )
        return self.config.temp_dir / filename


def _extract_media_reference(message: Message | None) -> MediaReference | None:
    if message is None:
        return None
    if message.video:
        return MediaReference(
            chat_id=message.chat_id,
            message_id=message.message_id,
            file_id=message.video.file_id,
            file_unique_id=message.video.file_unique_id,
            filename=message.video.file_name,
            mime_type=message.video.mime_type,
        )
    if message.document and (message.document.mime_type or "").startswith("video/"):
        return MediaReference(
            chat_id=message.chat_id,
            message_id=message.message_id,
            file_id=message.document.file_id,
            file_unique_id=message.document.file_unique_id,
            filename=message.document.file_name,
            mime_type=message.document.mime_type,
        )
    return None
