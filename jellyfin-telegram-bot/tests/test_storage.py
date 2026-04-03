from pathlib import Path

from jellyfin_telegram_bot.storage import reserve_output_path, resolve_output_path, sanitize_filename


def test_sanitize_filename() -> None:
    assert sanitize_filename("Fílm: Name?.mkv") == "Film_ Name_.mkv"


def test_resolve_output_path_adds_extension() -> None:
    path = resolve_output_path(Path("/tmp"), "movie", "video/mp4", "abc123")
    assert path == Path("/tmp/movie.mp4")


def test_reserve_output_path_avoids_existing_file(tmp_path: Path) -> None:
    existing = tmp_path / "movie.mp4"
    existing.write_bytes(b"old")

    reserved = reserve_output_path(tmp_path, "movie.mp4", "video/mp4", "abc123")

    assert reserved == tmp_path / "movie_abc123.mp4"
    assert reserved.exists()
