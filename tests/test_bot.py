import os
from datetime import date, datetime
from pathlib import Path
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from telegram import Bot as TelegramBot
from telegram import Update

from taxa.answer import DISCLAIMER, NO_SOURCES, period
from taxa.bot import Bot, BotConfigError, credentials
from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.index.chunks import build_chunks
from taxa.parse.wikitext import parse_law
from taxa.structure.persist import store_law


def test_date_parser():
    today = date(2026, 12, 3)
    assert period("מה המס ב-2026?", today) == today
    assert period("מה המס ב-2025?", today) == date(2025, 12, 31)
    assert period("הכנסה 2025-06-17", today) == date(2025, 6, 17)
    assert period("מה המס?", today) is None
    for text in ("2027", "2025-02-30", "2024 או 2025"):
        with pytest.raises(ValueError):
            period(text, today)


def test_empty_allowlist_fails_closed(monkeypatch):
    monkeypatch.setenv("TAXA_TELEGRAM_TOKEN", "123:example")
    monkeypatch.delenv("TAXA_TELEGRAM_ALLOWED_IDS", raising=False)
    with pytest.raises(BotConfigError, match="TAXA_TELEGRAM_ALLOWED_IDS"):
        credentials()


def _update(user_id, chat_type, text):
    bot = TelegramBot("123:example")
    return Update.de_json(
        {
            "update_id": 1,
            "message": {
                "message_id": 2,
                "date": 1000,
                "text": text,
                "chat": {"id": user_id, "type": chat_type},
                "from": {"id": user_id, "first_name": "Test", "is_bot": False},
            },
        },
        bot,
    )


@pytest.mark.asyncio
async def test_message_is_delivered_only_to_allowed_private_chat(monkeypatch):
    bot = Bot(load_settings(), frozenset({10}))
    reply = AsyncMock()
    monkeypatch.setattr("telegram.Message.reply_text", reply)
    monkeypatch.setattr(bot, "_respond", lambda uid, text: ["תשובה"])
    await bot.message(_update(11, "private", "שאלה"), None)
    await bot.message(_update(10, "group", "שאלה"), None)
    reply.assert_not_called()
    await bot.message(_update(10, "private", "שאלה"), None)
    assert reply.await_args.args == ("תשובה",)


@pytest.mark.skipif(not os.getenv("TAXA_TEST_DATABASE_URL"), reason="БД недоступна")
def test_followup_returns_revision_citation_and_refuses_older_date():
    settings = load_settings(os.environ["TAXA_TEST_DATABASE_URL"])
    today = datetime.now(ZoneInfo("Asia/Jerusalem")).date()
    fixture = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"
    with connect(settings) as conn:
        apply_migrations(conn, Path("migrations"))
        conn.execute("TRUNCATE document, source, telegram_pending_question CASCADE")
        law = parse_law(fixture.read_text(encoding="utf-8"))
        doc_id = store_law(
            conn,
            law,
            source_slug="wikisource",
            url="https://example.org/law",
            raw_sha256="f" * 64,
            enacted=today,
            snapshot_date=today,
            revision_url="https://he.wikisource.org/w/index.php?oldid=123",
        )
        build_chunks(conn, doc_id)
    bot = Bot(settings, frozenset({10}))
    assert "שנת מס" in bot._respond(10, "מהי הכנסה?")[0]
    assert "נא לשלוח שאלה" in bot._respond(11, today.isoformat())[0]
    responses = bot._respond(10, today.isoformat())
    assert any("oldid=123#" in response and DISCLAIMER in response for response in responses)
    assert NO_SOURCES in bot._respond(10, "הכנסה בשנת 2000")[0]
