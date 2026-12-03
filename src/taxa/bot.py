import asyncio
import logging
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import LinkPreviewOptions, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from taxa.answer import DISCLAIMER, answer, period
from taxa.config import Settings
from taxa.db import connect
from taxa.index.embed import Embedder

_LOG = logging.getLogger(__name__)
_QUIET_LOGGERS = ("httpx", "httpcore", "telegram")
_START = (
    "שלום, כאן Taxa. אפשר לחפש מקורות בדיני המס בישראל. "
    "כתבו שאלה בעברית וציינו שנת מס או תאריך. "
    "אין לשלוח מסמכים או פרטים אישיים.\n\n" + DISCLAIMER
)
_ASK_YEAR = "לאיזו שנת מס מתייחסת השאלה? כתבו שנה בארבע ספרות או תאריך YYYY-MM-DD."
_YEAR_ONLY = re.compile(r"[0-9]{4}(?:-[0-9]{2}-[0-9]{2})?")


class BotConfigError(ValueError):
    pass


def credentials() -> tuple[str, frozenset[int]]:
    token = os.getenv("TAXA_TELEGRAM_TOKEN", "").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise BotConfigError("Задайте TAXA_TELEGRAM_TOKEN из BotFather.")
    raw_ids = os.getenv("TAXA_TELEGRAM_ALLOWED_IDS", "").split(",")
    if not all(re.fullmatch(r"[1-9][0-9]{0,15}", item.strip()) for item in raw_ids):
        raise BotConfigError("Укажите Telegram user ID через запятую в TAXA_TELEGRAM_ALLOWED_IDS.")
    return token, frozenset(int(item.strip()) for item in raw_ids)


class Bot:
    def __init__(
        self, settings: Settings, allowed_ids: frozenset[int], embedder: Embedder | None = None
    ):
        self.settings = settings
        self.allowed_ids = allowed_ids
        self.embedder = embedder

    def _allowed(self, update: Update) -> bool:
        return (
            update.message is not None
            and update.message.chat.type == "private"
            and update.effective_user is not None
            and update.effective_user.id in self.allowed_ids
        )

    def _respond(self, user_id: int, text: str) -> list[str]:
        text = text.strip()
        if not text or len(text) > 1000:
            return [f"נא לשלוח שאלה קצרה, עד 1,000 תווים.\n\n{DISCLAIMER}"]
        today = datetime.now(ZoneInfo("Asia/Jerusalem")).date()
        try:
            when = period(text, today)
        except ValueError as exc:
            return [f"{exc}\n\n{DISCLAIMER}"]

        with connect(self.settings) as conn:
            if _YEAR_ONLY.fullmatch(text):
                row = conn.execute(
                    "DELETE FROM telegram_pending_question"
                    " WHERE user_id = %s AND expires_at > now() RETURNING question",
                    (user_id,),
                ).fetchone()
                if row is None or when is None:
                    return [f"נא לשלוח שאלה עם שנת המס.\n\n{DISCLAIMER}"]
                text = row[0]
            elif when is None:
                conn.execute("DELETE FROM telegram_pending_question WHERE expires_at <= now()")
                conn.execute(
                    "INSERT INTO telegram_pending_question (user_id, question) VALUES (%s, %s)"
                    " ON CONFLICT (user_id) DO UPDATE SET question = EXCLUDED.question,"
                    " expires_at = EXCLUDED.expires_at",
                    (user_id, text),
                )
                return [f"{_ASK_YEAR}\n\n{DISCLAIMER}"]
            else:
                conn.execute("DELETE FROM telegram_pending_question WHERE user_id = %s", (user_id,))
            return answer(conn, text, when, self.embedder)

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if self._allowed(update):
            await update.message.reply_text(_START)

    async def message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if self._allowed(update):
            messages = await asyncio.to_thread(
                self._respond, update.effective_user.id, update.message.text
            )
            for message in messages:
                await update.message.reply_text(
                    message, link_preview_options=LinkPreviewOptions(is_disabled=True)
                )


async def _handle_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Network errors can contain the Bot API URL, which includes the token.
    _LOG.warning("Telegram update failed (%s)", type(context.error).__name__)


def run(settings: Settings, embedder: Embedder | None = None) -> None:
    token, allowed_ids = credentials()
    with connect(settings) as conn:
        if conn.execute("SELECT to_regclass('telegram_pending_question')").fetchone()[0] is None:
            raise BotConfigError("Примените миграции командой taxa migrate.")
        if not conn.execute("SELECT EXISTS (SELECT 1 FROM chunk)").fetchone()[0]:
            raise BotConfigError("Импортируйте корпус командой taxa ingest.")

    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.CRITICAL)
    bot = Bot(settings, allowed_ids, embedder)
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler(["start", "help"], bot.start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot.message))
    app.add_error_handler(_handle_error)
    try:
        app.run_polling(allowed_updates=["message"], bootstrap_retries=0)
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as exc:
        raise BotConfigError(f"Сбой запуска Telegram ({type(exc).__name__}).") from None
