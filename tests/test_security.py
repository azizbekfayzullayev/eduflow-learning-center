import re
from pathlib import Path

from app.config import PLACEHOLDER_BOT_TOKENS, Settings

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache"}
SKIP_FILES = {Path("tests/test_security.py")}
BRANDING = ("Karakul", "Grand School", "grand_school")
TELEGRAM_TOKEN = re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b")


def _iter_text_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        relative = path.relative_to(ROOT)
        if relative in SKIP_FILES:
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".db", ".pyc"}:
            continue
        yield path


def test_repository_has_no_client_branding_or_live_tokens():
    offenders: list[str] = []
    for path in _iter_text_files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        relative = str(path.relative_to(ROOT))
        for needle in BRANDING:
            if needle in text:
                offenders.append(f"{relative} contains client branding")
        if TELEGRAM_TOKEN.search(text):
            offenders.append(f"{relative} contains a Telegram bot token")
    assert offenders == []


def test_env_example_uses_placeholders():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "BOT_TOKEN=your_telegram_bot_token_here" in text
    assert "APP_NAME=EduFlow" in text
    assert TELEGRAM_TOKEN.search(text) is None


def test_placeholder_tokens_are_rejected():
    settings = Settings(bot_token="your_telegram_bot_token_here")
    assert settings.bot_token_configured is False
    assert "your_telegram_bot_token_here" in PLACEHOLDER_BOT_TOKENS
