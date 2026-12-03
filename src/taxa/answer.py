import re
from datetime import date

import psycopg

from taxa.hebrew import normalize
from taxa.index.embed import Embedder
from taxa.retrieve.search import search

DISCLAIMER = "המידע כללי ואינו תחליף לייעוץ מס מקצועי."
NO_SOURCES = "לא נמצאו במאגר מקורות מתאימים לתאריך המבוקש."
_YEAR = re.compile(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])")
_DATE = re.compile(r"(?<![0-9])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9])")
_MAX_EXCERPT = 650


def period(text: str, today: date) -> date | None:
    """Interpret a year as year-end, or today for the current year."""
    dates = set(_DATE.findall(text))
    years = {int(value) for value in _YEAR.findall(_DATE.sub("", text))}
    if not dates and not years:
        return None
    if len(dates) + len(years) != 1:
        raise ValueError("נא לציין שנת מס אחת או תאריך אחד.")
    if dates:
        try:
            when = date.fromisoformat(dates.pop())
        except ValueError as exc:
            raise ValueError("נא להזין תאריך תקין בתבנית YYYY-MM-DD.") from exc
    else:
        year = years.pop()
        when = today if year == today.year else date(year, 12, 31)
    if when > today:
        raise ValueError("נא לציין תאריך שאינו בעתיד.")
    return when


def _excerpt(text: str, question: str) -> str:
    if len(text) <= _MAX_EXCERPT:
        return text
    terms = set(re.findall(r"[^\W\d_]{3,}", normalize(question)))
    offsets = [
        match.start() for match in re.finditer(r"[^\W\d_]{3,}", text) if match.group() in terms
    ]
    if offsets:
        offset = max(offsets, key=lambda start: sum(start <= x < start + 450 for x in offsets))
        start = max(0, offset - 90)
    else:
        start = 0
    if start:
        start = text.rfind(" ", 0, start) + 1
    end = min(len(text), start + _MAX_EXCERPT)
    if end < len(text):
        end = text.rfind(" ", start, end)
        if end <= start:
            end = start + _MAX_EXCERPT
    return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")


def answer(
    conn: psycopg.Connection,
    question: str,
    as_of: date,
    embedder: Embedder | None = None,
) -> list[str]:
    """Build a self-contained Telegram message per citation."""
    prefix = f"תאריך בדיקה: {as_of.isoformat()}"
    hits = search(conn, question, as_of=as_of, embedder=embedder, k=3)
    if not hits:
        return [f"{prefix}\n{NO_SOURCES}\n\n{DISCLAIMER}"]

    messages = []
    for hit in hits:
        path = hit.path_he[:400]
        quotation = _excerpt(hit.text_he, question)
        messages.append(
            f"{prefix}\nקטע מתוך ויקיטקסט\n{path}\n\n"
            f"{quotation}\n\n{hit.source_ref}\n\n{DISCLAIMER}"
        )
    return messages
