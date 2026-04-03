import asyncio
from dataclasses import dataclass
from pathlib import Path

from jellyfin_telegram_bot.bot import JellyfinTelegramBot
from jellyfin_telegram_bot.config import AppConfig


@dataclass
class FakeUser:
    id: int


class FakeMedia:
    def __init__(
        self,
        *,
        file_id: str = "file-1",
        file_unique_id: str = "unique-1",
        file_name: str = "movie.mkv",
        mime_type: str = "video/x-matroska",
    ) -> None:
        self.file_id = file_id
        self.file_unique_id = file_unique_id
        self.file_name = file_name
        self.mime_type = mime_type


class FakeMessage:
    def __init__(
        self,
        *,
        chat_id: int = 10,
        message_id: int = 1,
        user_id: int = 123,
        text: str = "",
        video: FakeMedia | None = None,
        document: FakeMedia | None = None,
        reply_to_message: "FakeMessage | None" = None,
    ) -> None:
        self.chat_id = chat_id
        self.message_id = message_id
        self.from_user = FakeUser(user_id)
        self.text = text
        self.video = video
        self.document = document
        self.reply_to_message = reply_to_message
        self.replies: list[str] = []

    async def reply_text(self, text: str, **_: object) -> None:
        self.replies.append(text)


class FakeUpdate:
    def __init__(self, message: FakeMessage) -> None:
        self.effective_message = message
        self.effective_user = message.from_user


class FakeTelegramFile:
    def __init__(self, content: bytes = b"video-bytes") -> None:
        self.content = content
        self.downloaded_to: Path | None = None

    async def download_to_drive(self, *, custom_path: str) -> None:
        path = Path(custom_path)
        path.write_bytes(self.content)
        self.downloaded_to = path


class FakeBot:
    def __init__(self, telegram_file: FakeTelegramFile) -> None:
        self.telegram_file = telegram_file
        self.requested_file_ids: list[str] = []

    async def get_file(self, file_id: str) -> FakeTelegramFile:
        self.requested_file_ids.append(file_id)
        return self.telegram_file


class FakeContext:
    def __init__(self, bot: FakeBot) -> None:
        self.bot = bot


def build_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        bot_token="token",
        allowed_user_ids=frozenset({123}),
        routes={"movies": tmp_path / "Movies", "shows": tmp_path / "Shows"},
        default_route="movies",
        temp_dir=tmp_path / "tmp",
        log_level="INFO",
    )


def test_capture_media_stores_pending_and_replies(tmp_path: Path) -> None:
    config = build_config(tmp_path)
    controller = JellyfinTelegramBot(config)
    message = FakeMessage(video=FakeMedia())

    asyncio.run(controller.capture_media(FakeUpdate(message), FakeContext(FakeBot(FakeTelegramFile()))))

    assert (message.chat_id, message.from_user.id) in controller.pending_media
    assert message.replies == [
        "Media received. Reply with one of the route commands from /routes to save it. Use /save for the default route."
    ]


def test_route_command_uses_replied_media_and_saves_file(tmp_path: Path) -> None:
    config = build_config(tmp_path)
    controller = JellyfinTelegramBot(config)
    source_message = FakeMessage(message_id=20, video=FakeMedia(file_name="forwarded movie.mkv"))
    command_message = FakeMessage(message_id=21, text="/movies", reply_to_message=source_message)
    telegram_file = FakeTelegramFile(b"payload")

    asyncio.run(controller.route_command(FakeUpdate(command_message), FakeContext(FakeBot(telegram_file))))

    output_path = config.routes["movies"] / "forwarded movie.mkv"
    assert output_path.read_bytes() == b"payload"
    assert command_message.replies == [f"Saved to {output_path}"]


def test_route_command_uses_cached_media_when_not_replying(tmp_path: Path) -> None:
    config = build_config(tmp_path)
    controller = JellyfinTelegramBot(config)
    cached_message = FakeMessage(message_id=30, video=FakeMedia(file_name="cached.mp4", mime_type="video/mp4"))
    command_message = FakeMessage(message_id=31, text="/movies")
    telegram_file = FakeTelegramFile(b"cached-bytes")

    asyncio.run(controller.capture_media(FakeUpdate(cached_message), FakeContext(FakeBot(telegram_file))))
    asyncio.run(controller.route_command(FakeUpdate(command_message), FakeContext(FakeBot(telegram_file))))

    output_path = config.routes["movies"] / "cached.mp4"
    assert output_path.read_bytes() == b"cached-bytes"
    assert command_message.replies == [f"Saved to {output_path}"]


def test_save_command_uses_default_route(tmp_path: Path) -> None:
    config = build_config(tmp_path)
    controller = JellyfinTelegramBot(config)
    source_message = FakeMessage(message_id=40, video=FakeMedia(file_name="default-route.mkv"))
    command_message = FakeMessage(message_id=41, text="/save", reply_to_message=source_message)
    telegram_file = FakeTelegramFile(b"default-route")

    asyncio.run(controller.route_command(FakeUpdate(command_message), FakeContext(FakeBot(telegram_file))))

    output_path = config.routes["movies"] / "default-route.mkv"
    assert output_path.read_bytes() == b"default-route"
    assert command_message.replies == [f"Saved to {output_path}"]


def test_route_command_does_not_overwrite_existing_file(tmp_path: Path) -> None:
    config = build_config(tmp_path)
    controller = JellyfinTelegramBot(config)
    existing = config.routes["movies"] / "movie.mkv"
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_bytes(b"existing")

    source_message = FakeMessage(message_id=50, video=FakeMedia(file_name="movie.mkv", file_unique_id="new-unique"))
    command_message = FakeMessage(message_id=51, text="/movies", reply_to_message=source_message)
    telegram_file = FakeTelegramFile(b"new-payload")

    asyncio.run(controller.route_command(FakeUpdate(command_message), FakeContext(FakeBot(telegram_file))))

    new_output_path = config.routes["movies"] / "movie_new-unique.mkv"
    assert existing.read_bytes() == b"existing"
    assert new_output_path.read_bytes() == b"new-payload"
    assert command_message.replies == [f"Saved to {new_output_path}"]


def test_unauthorized_user_is_rejected(tmp_path: Path) -> None:
    config = build_config(tmp_path)
    controller = JellyfinTelegramBot(config)
    message = FakeMessage(user_id=999, video=FakeMedia())

    asyncio.run(controller.capture_media(FakeUpdate(message), FakeContext(FakeBot(FakeTelegramFile()))))

    assert controller.pending_media == {}
    assert message.replies == ["Access denied."]
