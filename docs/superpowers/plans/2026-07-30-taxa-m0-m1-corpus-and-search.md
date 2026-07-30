# Taxa M0–M1: корпус законов и поиск — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Собрать израильское налоговое законодательство из `ויקיטקסט` в версионированный корпус и обеспечить работающий гибридный поиск на иврите с фильтром по налоговому периоду.

**Architecture:** Три слоя, каждый воспроизводим из предыдущего: контентно-адресуемый сырой архив → разобранное дерево закона с редакциями статей → чанки с векторами в PostgreSQL. Разбор идёт по шаблонам `{{ח:...}}` проекта «ספר החוקים הפתוח», которые дают готовую иерархию, перечень תיקונים на каждую статью и явные перекрёстные ссылки.

**Tech Stack:** Python 3.12, `uv`, PostgreSQL 17 + `pgvector`, `BGE-M3` (FlagEmbedding), `httpx`, `pytest`, `ruff`, Docker Compose.

## Global Constraints

- Спека: `docs/superpowers/specs/2026-07-30-taxa-israeli-tax-corpus-design.md`. Все требования оттуда действуют для каждой задачи.
- Python 3.12 или выше.
- Каталог `data/` в `.gitignore`; корпус в git не попадает никогда.
- Каждый поисковый запрос принимает параметр `as_of: date`. Функции поиска без него не существует.
- Частично разобранный закон не индексируется: при нарушении структурных инвариантов запись в БД откатывается целиком.
- Все обращения к источникам идут с заголовком `User-Agent: Taxa/0.1 (+https://github.com/endikalt-spec/Taxa)` и паузой не менее 1 секунды между запросами.
- Тексты в БД хранятся после нормализации гершаим (`taxa.hebrew.normalize`), сырьё в архиве — без изменений.
- Сообщения коммитов на русском, в повелительном наклонении.

## Что даёт источник (проверено 2026-07-30)

Страница `פקודת מס הכנסה` на `he.wikisource.org` — 919 КБ вики-текста, `pageid` 8989. Разметка:

| Шаблон | Смысл | Пример |
|---|---|---|
| `{{ח:כותרת\|...}}` | название закона | `פקודת מס הכנסה [נוסח חדש]` |
| `{{ח:מאגר\|2000944}}` | идентификатор в מאגר החקיקה הלאומי | |
| `{{ח:תיבה\|ס״ח תשכ״א, 47\|название\|url}}` | публикация תיקון + официальный PDF Кнессета | 341 штука |
| `{{ח:קטע1\|חלק ב\|חלק ב׳: הטלת המס}}` | уровень иерархии (1–4): якорь и заголовок | 16 / 47 / 31 / 2 |
| `{{ח:סעיף\|1\|הגדרות\|תיקון: תשל״ג, ...}}` | статья: номер, заголовок, перечень תיקונים | 577 |
| `{{ח:סעיף*\|\|\|заголовок\|עוגן=סעיף 2.1}}` | статья без номера, адресуется якорем | 127 |
| `{{ח:ת}}`, `{{ח:ת\|סוג=הגדרה}}` | абзац / определение | 666 |
| `{{ח:תת}}`…`{{ח:תתתתתת}}` | подпункт, глубина = число букв `ת` | 1815 / 1236 / 541 / 150 / 32 |
| `{{ח:פנימי\|סעיף 64ב\|текст}}` | ссылка внутри закона | 2054 |
| `{{ח:חיצוני\|חוק ניירות ערך\|текст}}` | ссылка на другой закон | 929 |
| `{{ח:הערה\|...}}` | примечание | 601 |

**Ограничение источника, определяющее объём M1.** Викитекст даёт *действующий сводный* текст плюс перечень תיקונים, затронувших каждую статью, но не тексты прежних редакций. Поэтому M1 заполняет `valid_from` (дата последнего תיקון, коснувшегося статьи) и оставляет `valid_to = NULL`. Восстановление исторических редакций из истории правок MediaWiki — веха M4. Схема БД от этого не меняется: строки `provision_version` просто накапливаются задним числом.

## Структура файлов

| Файл | Ответственность |
|---|---|
| `pyproject.toml` | зависимости, настройки `ruff` и `pytest` |
| `docker-compose.yml` | PostgreSQL 17 с `pgvector` |
| `.github/workflows/ci.yml` | линт и тесты на push |
| `migrations/001_initial.sql` | схема БД |
| `src/taxa/config.py` | настройки из окружения |
| `src/taxa/db.py` | подключение, применение миграций |
| `src/taxa/hebrew.py` | нормализация гершаим, гематрия, ивритские годы |
| `src/taxa/archive/store.py` | хранилище сырья по sha256 |
| `src/taxa/sources/base.py` | интерфейс адаптера источника |
| `src/taxa/sources/wikisource.py` | адаптер `ויקיטקסט` |
| `src/taxa/parse/wikitext.py` | шаблоны `{{ח:...}}` → дерево закона |
| `src/taxa/parse/refs.py` | извлечение ссылок `פנימי`/`חיצוני` |
| `src/taxa/temporal/amendments.py` | реестр תיקונים и расчёт `valid_from` |
| `src/taxa/structure/persist.py` | запись дерева в БД, структурные инварианты |
| `src/taxa/index/chunks.py` | чанк = `סעיף` с родительским путём |
| `src/taxa/index/embed.py` | векторизация `BGE-M3` |
| `src/taxa/retrieve/search.py` | гибридный поиск с фильтром `as_of` |
| `src/taxa/cli.py` | команды `sources check`, `ingest`, `search` |

---

# M0 — основание

### Task 1: Скелет проекта

**Files:**
- Create: `pyproject.toml`, `src/taxa/__init__.py`, `tests/test_smoke.py`, `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: ничего
- Produces: пакет `taxa` с атрибутом `__version__: str`

- [ ] **Step 1: Написать падающий тест**

`tests/test_smoke.py`:

```python
def test_package_exposes_version():
    import taxa

    assert isinstance(taxa.__version__, str)
    assert taxa.__version__
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_smoke.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa'`

- [ ] **Step 3: Создать пакет и конфигурацию**

`pyproject.toml`:

```toml
[project]
name = "taxa"
version = "0.1.0"
description = "Корпус израильского налогового права и поиск по нему"
requires-python = ">=3.12"
dependencies = [
    "httpx>=0.27",
    "psycopg[binary]>=3.2",
    "pgvector>=0.3",
    "click>=8.1",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "ruff>=0.6", "pytest-asyncio>=0.24"]

[project.scripts]
taxa = "taxa.cli:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/taxa"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]
```

`src/taxa/__init__.py`:

```python
__version__ = "0.1.0"
```

- [ ] **Step 4: Запустить тест — должен пройти**

Run: `uv run pytest tests/test_smoke.py -v`
Expected: PASS, `1 passed`

- [ ] **Step 5: Добавить CI**

`.github/workflows/ci.yml`:

```yaml
name: CI
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v3
      - run: uv sync --all-extras
      - run: uv run ruff check .
      - run: uv run pytest -v
```

- [ ] **Step 6: Коммит**

```bash
git add pyproject.toml src/taxa/__init__.py tests/test_smoke.py .github/workflows/ci.yml
git commit -m "Добавь скелет пакета taxa и CI"
```

---

### Task 2: База данных и конфигурация

**Files:**
- Create: `docker-compose.yml`, `src/taxa/config.py`, `src/taxa/db.py`, `tests/test_db.py`

**Interfaces:**
- Consumes: пакет `taxa` из Task 1
- Produces:
  - `taxa.config.Settings` — датакласс с полем `database_url: str`
  - `taxa.config.load_settings() -> Settings`
  - `taxa.db.connect(settings: Settings) -> psycopg.Connection`
  - `taxa.db.apply_migrations(conn: psycopg.Connection, path: Path) -> list[str]` — возвращает применённые имена файлов

- [ ] **Step 1: Написать падающий тест**

`tests/test_db.py`:

```python
import os

import pytest

from taxa.config import load_settings
from taxa.db import connect


def test_settings_read_database_url(monkeypatch):
    monkeypatch.setenv("TAXA_DATABASE_URL", "postgresql://u:p@localhost/db")
    assert load_settings().database_url == "postgresql://u:p@localhost/db"


@pytest.mark.skipif(not os.getenv("TAXA_DATABASE_URL"), reason="БД недоступна")
def test_connection_is_alive():
    with connect(load_settings()) as conn:
        assert conn.execute("SELECT 1").fetchone()[0] == 1
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_db.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.config'`

- [ ] **Step 3: Реализовать**

`src/taxa/config.py`:

```python
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DATABASE_URL = "postgresql://taxa:taxa@localhost:5433/taxa"


@dataclass(frozen=True)
class Settings:
    database_url: str
    data_dir: Path


def load_settings() -> Settings:
    return Settings(
        database_url=os.getenv("TAXA_DATABASE_URL", DEFAULT_DATABASE_URL),
        data_dir=Path(os.getenv("TAXA_DATA_DIR", "data")),
    )
```

`src/taxa/db.py`:

```python
from pathlib import Path

import psycopg

from taxa.config import Settings


def connect(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(settings.database_url, autocommit=False)


def apply_migrations(conn: psycopg.Connection, path: Path) -> list[str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migration ("
        "  name TEXT PRIMARY KEY,"
        "  applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
    )
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migration").fetchall()}
    applied = []
    for sql_file in sorted(path.glob("*.sql")):
        if sql_file.name in done:
            continue
        conn.execute(sql_file.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO schema_migration (name) VALUES (%s)", (sql_file.name,))
        applied.append(sql_file.name)
    conn.commit()
    return applied
```

`docker-compose.yml`:

```yaml
services:
  db:
    image: pgvector/pgvector:pg17
    environment:
      POSTGRES_USER: taxa
      POSTGRES_PASSWORD: taxa
      POSTGRES_DB: taxa
    ports:
      - "5433:5432"
    volumes:
      - taxa-pgdata:/var/lib/postgresql/data

volumes:
  taxa-pgdata:
```

- [ ] **Step 4: Поднять БД и прогнать тесты**

Run: `docker compose up -d && sleep 5 && TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_db.py -v`
Expected: PASS, `2 passed`

- [ ] **Step 5: Коммит**

```bash
git add docker-compose.yml src/taxa/config.py src/taxa/db.py tests/test_db.py
git commit -m "Добавь подключение к PostgreSQL и применение миграций"
```

---

### Task 3: Схема базы данных

**Files:**
- Create: `migrations/001_initial.sql`, `tests/test_migrations.py`

**Interfaces:**
- Consumes: `taxa.db.apply_migrations` из Task 2
- Produces: таблицы `source`, `document`, `provision`, `provision_version`, `citation`, `chunk`

- [ ] **Step 1: Написать падающий тест**

`tests/test_migrations.py`:

```python
import os
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_DATABASE_URL"), reason="БД недоступна")

EXPECTED = {"source", "document", "provision", "provision_version", "citation", "chunk"}


def test_migrations_create_all_tables():
    with connect(load_settings()) as conn:
        apply_migrations(conn, Path("migrations"))
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
        assert EXPECTED <= {r[0] for r in rows}


def test_provision_version_rejects_missing_valid_from():
    with connect(load_settings()) as conn:
        apply_migrations(conn, Path("migrations"))
        with pytest.raises(Exception):
            conn.execute(
                "INSERT INTO provision_version (provision_id, text_he, source_ref)"
                " VALUES (1, 'טקסט', 'x')"
            )
        conn.rollback()
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_migrations.py -v`
Expected: FAIL — каталога `migrations` нет либо таблицы не созданы

- [ ] **Step 3: Написать миграцию**

`migrations/001_initial.sql`:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE source (
    id          BIGSERIAL PRIMARY KEY,
    slug        TEXT NOT NULL UNIQUE,
    title_he    TEXT NOT NULL,
    base_url    TEXT NOT NULL
);

CREATE TABLE document (
    id           BIGSERIAL PRIMARY KEY,
    source_id    BIGINT NOT NULL REFERENCES source(id),
    kind         TEXT NOT NULL CHECK (kind IN ('law', 'regulation', 'circular', 'ruling', 'case')),
    title_he     TEXT NOT NULL,
    external_id  TEXT,
    url          TEXT NOT NULL,
    raw_sha256   TEXT NOT NULL,
    fetched_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_id, url)
);

-- Узел иерархии закона: חלק / פרק / סימן / סעיף / תת־סעיף
CREATE TABLE provision (
    id          BIGSERIAL PRIMARY KEY,
    document_id BIGINT NOT NULL REFERENCES document(id) ON DELETE CASCADE,
    parent_id   BIGINT REFERENCES provision(id) ON DELETE CASCADE,
    level       TEXT NOT NULL CHECK (level IN ('part', 'chapter', 'sign', 'section', 'subsection')),
    number_he   TEXT,
    number_sort INTEGER,
    anchor      TEXT,
    title_he    TEXT,
    path_he     TEXT NOT NULL,
    ordinal     INTEGER NOT NULL
);

CREATE INDEX provision_document_idx ON provision (document_id);
CREATE INDEX provision_parent_idx ON provision (parent_id);

-- Редакция статьи. valid_to IS NULL означает действующую редакцию.
CREATE TABLE provision_version (
    id           BIGSERIAL PRIMARY KEY,
    provision_id BIGINT NOT NULL REFERENCES provision(id) ON DELETE CASCADE,
    text_he      TEXT NOT NULL,
    valid_from   DATE NOT NULL,
    valid_to     DATE,
    amended_by   TEXT,
    source_ref   TEXT NOT NULL,
    CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE INDEX provision_version_period_idx ON provision_version (provision_id, valid_from, valid_to);

CREATE TABLE citation (
    id               BIGSERIAL PRIMARY KEY,
    from_provision   BIGINT NOT NULL REFERENCES provision(id) ON DELETE CASCADE,
    kind             TEXT NOT NULL CHECK (kind IN ('internal', 'external')),
    target_raw       TEXT NOT NULL,
    surface_text     TEXT NOT NULL
);

CREATE INDEX citation_from_idx ON citation (from_provision);

CREATE TABLE chunk (
    id             BIGSERIAL PRIMARY KEY,
    version_id     BIGINT NOT NULL REFERENCES provision_version(id) ON DELETE CASCADE,
    text_he        TEXT NOT NULL,
    path_he        TEXT NOT NULL,
    valid_from     DATE NOT NULL,
    valid_to       DATE,
    dense          vector(1024),
    sparse         JSONB
);

CREATE INDEX chunk_period_idx ON chunk (valid_from, valid_to);
CREATE INDEX chunk_trgm_idx ON chunk USING gin (text_he gin_trgm_ops);
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_migrations.py -v`
Expected: PASS, `2 passed`

- [ ] **Step 5: Коммит**

```bash
git add migrations/001_initial.sql tests/test_migrations.py
git commit -m "Добавь схему БД с версионированием редакций статей"
```

---

### Task 4: Нормализация иврита

**Files:**
- Create: `src/taxa/hebrew.py`, `tests/test_hebrew_normalize.py`

**Interfaces:**
- Consumes: ничего
- Produces: `taxa.hebrew.normalize(text: str) -> str`

Нормализуются: гершаим `״` (U+05F4) → `"`, гереш `׳` (U+05F3) → `'`, типографские кавычки `”` `“` → `"`, ивритский макаф `־` (U+05BE) → `-`, схлопывание пробелов. Без этого запрос `מע"מ` не совпадёт с текстом `מע״מ` — а это самый частотный термин корпуса.

- [ ] **Step 1: Написать падающий тест**

`tests/test_hebrew_normalize.py`:

```python
from taxa.hebrew import normalize


def test_gershayim_becomes_plain_quote():
    assert normalize("מע״מ") == 'מע"מ'


def test_geresh_becomes_apostrophe():
    assert normalize("חלק א׳") == "חלק א'"


def test_typographic_quotes_unified():
    assert normalize("”אדם“") == '"אדם"'


def test_maqaf_becomes_hyphen():
    assert normalize("חבר בני־אדם") == "חבר בני-אדם"


def test_whitespace_collapsed():
    assert normalize("  שתי   מילים \n") == "שתי מילים"


def test_normalize_is_idempotent():
    once = normalize("מע״מ  ”אדם“")
    assert normalize(once) == once
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_hebrew_normalize.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.hebrew'`

- [ ] **Step 3: Реализовать**

`src/taxa/hebrew.py`:

```python
import re

_REPLACEMENTS = {
    "״": '"',   # גרשיים
    "׳": "'",   # גרש
    "”": '"',
    "“": '"',
    "’": "'",
    "‘": "'",
    "־": "-",   # מקף
    "–": "-",
    "—": "-",
}

_WHITESPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Приводит ивритскую типографику к машинно-сравнимому виду."""
    for src, dst in _REPLACEMENTS.items():
        text = text.replace(src, dst)
    return _WHITESPACE.sub(" ", text).strip()
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_hebrew_normalize.py -v`
Expected: PASS, `6 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/hebrew.py tests/test_hebrew_normalize.py
git commit -m "Добавь нормализацию ивритской типографики"
```

---

### Task 5: Гематрия и ивритские годы

**Files:**
- Modify: `src/taxa/hebrew.py`
- Create: `tests/test_hebrew_numbers.py`

**Interfaces:**
- Consumes: `taxa.hebrew.normalize` из Task 4
- Produces:
  - `taxa.hebrew.gematria(text: str) -> int`
  - `taxa.hebrew.hebrew_year_to_gregorian(text: str) -> int`

Нужно для двух вещей: буквенные номера статей (`סעיף כ"א` = 21) и годы תיקונים (`תשע״ו` = 5776 → 2016). Григорианский год еврейского возвращается как год, на который приходится бо́льшая часть еврейского: `hebrew_year - 3760`. Точные даты вступления в силу берутся из PDF Кнессета на вехе M4; для M1 точности до года достаточно, и это записано в спеке.

- [ ] **Step 1: Написать падающий тест**

`tests/test_hebrew_numbers.py`:

```python
import pytest

from taxa.hebrew import gematria, hebrew_year_to_gregorian


@pytest.mark.parametrize(
    "text,expected",
    [
        ("א", 1),
        ("י", 10),
        ('כ"א', 21),
        ("כא", 21),
        ("תשם", 740),
        ('תשע"ו', 776),
    ],
)
def test_gematria(text, expected):
    assert gematria(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ('תשע"ו', 2016),
        ("תשכ״א", 1961),
        ('תש"ע', 2010),
    ],
)
def test_hebrew_year(text, expected):
    assert hebrew_year_to_gregorian(text) == expected


def test_year_strips_amendment_ordinal():
    assert hebrew_year_to_gregorian("תשע״ו־15") == 2016


def test_gematria_rejects_non_hebrew():
    with pytest.raises(ValueError):
        gematria("abc")
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_hebrew_numbers.py -v`
Expected: FAIL, `ImportError: cannot import name 'gematria'`

- [ ] **Step 3: Реализовать**

Добавить в `src/taxa/hebrew.py`:

```python
_GEMATRIA = {
    "א": 1, "ב": 2, "ג": 3, "ד": 4, "ה": 5, "ו": 6, "ז": 7, "ח": 8, "ט": 9,
    "י": 10, "כ": 20, "ך": 20, "ל": 30, "מ": 40, "ם": 40, "נ": 50, "ן": 50,
    "ס": 60, "ע": 70, "פ": 80, "ף": 80, "צ": 90, "ץ": 90,
    "ק": 100, "ר": 200, "ש": 300, "ת": 400,
}

_HEBREW_EPOCH_OFFSET = 3760


def gematria(text: str) -> int:
    """Числовое значение ивритской буквенной записи."""
    letters = [ch for ch in normalize(text) if ch in _GEMATRIA]
    if not letters:
        raise ValueError(f"не ивритская буквенная запись: {text!r}")
    return sum(_GEMATRIA[ch] for ch in letters)


def hebrew_year_to_gregorian(text: str) -> int:
    """Еврейский год буквами → григорианский год.

    Порядковый номер תיקון внутри года (`תשע"ו-15`) отбрасывается.
    """
    year_part = normalize(text).split("-")[0]
    value = gematria(year_part)
    if value < 1000:
        value += 5000
    return value - _HEBREW_EPOCH_OFFSET
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_hebrew_numbers.py -v`
Expected: PASS, `11 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/hebrew.py tests/test_hebrew_numbers.py
git commit -m "Добавь гематрию и перевод еврейских годов"
```

---

### Task 6: Проверка доступности источников

**Files:**
- Create: `src/taxa/sources/__init__.py`, `src/taxa/sources/base.py`, `src/taxa/cli.py`, `tests/test_sources_base.py`

**Interfaces:**
- Consumes: `taxa.config.load_settings`
- Produces:
  - `taxa.sources.base.SourceDoc` — датакласс `(doc_id: str, title_he: str, url: str, kind: str)`
  - `taxa.sources.base.Source` — протокол с `discover() -> Iterator[SourceDoc]` и `fetch(doc: SourceDoc) -> tuple[bytes, dict]`
  - `taxa.sources.base.USER_AGENT: str`
  - `taxa.sources.base.http_client() -> httpx.Client`
  - `taxa.cli.main` — точка входа `taxa`

Команда `taxa sources check` ссылается на `WikisourceSource`, который появляется в Task 8. До этого момента команда падает с `ModuleNotFoundError` — это ожидаемо, тесты Task 6 её не вызывают.

- [ ] **Step 1: Написать падающий тест**

`tests/test_sources_base.py`:

```python
from taxa.sources.base import USER_AGENT, SourceDoc, http_client


def test_user_agent_identifies_project():
    assert "Taxa" in USER_AGENT
    assert "github.com/endikalt-spec/Taxa" in USER_AGENT


def test_client_sends_user_agent():
    with http_client() as client:
        assert client.headers["user-agent"] == USER_AGENT


def test_source_doc_is_hashable():
    doc = SourceDoc(doc_id="8989", title_he="פקודת מס הכנסה", url="https://x", kind="law")
    assert {doc, doc} == {doc}
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_sources_base.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.sources'`

- [ ] **Step 3: Реализовать**

`src/taxa/sources/__init__.py`: пустой файл.

`src/taxa/sources/base.py`:

```python
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

import httpx

USER_AGENT = "Taxa/0.1 (+https://github.com/endikalt-spec/Taxa)"
MIN_DELAY_SECONDS = 1.0


@dataclass(frozen=True)
class SourceDoc:
    doc_id: str
    title_he: str
    url: str
    kind: str


class Source(Protocol):
    slug: str

    def discover(self) -> Iterator[SourceDoc]: ...

    def fetch(self, doc: SourceDoc) -> tuple[bytes, dict]: ...

    def health(self) -> tuple[bool, str]: ...


def http_client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60.0, follow_redirects=True)
```

`src/taxa/cli.py`:

```python
import click

from taxa import __version__


@click.group()
@click.version_option(__version__)
def main() -> None:
    """Taxa — корпус израильского налогового права."""


@main.group()
def sources() -> None:
    """Работа с источниками."""


@sources.command("check")
def sources_check() -> None:
    """Проверяет, что каждый источник отвечает и отдаёт ожидаемую структуру."""
    from taxa.sources.wikisource import WikisourceSource

    for source in (WikisourceSource(),):
        ok, detail = source.health()
        mark = "OK " if ok else "СБОЙ"
        click.echo(f"[{mark}] {source.slug}: {detail}")
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_sources_base.py -v`
Expected: PASS, `3 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/sources/ src/taxa/cli.py tests/test_sources_base.py
git commit -m "Добавь интерфейс источника и каркас CLI"
```

---

# M1 — законы, версии, поиск

### Task 7: Контентно-адресуемый архив

**Files:**
- Create: `src/taxa/archive/__init__.py`, `src/taxa/archive/store.py`, `tests/test_archive.py`

**Interfaces:**
- Consumes: ничего
- Produces: `taxa.archive.store.Archive` с методами
  - `__init__(root: Path)`
  - `put(data: bytes, origin: dict) -> str` — возвращает sha256 в hex
  - `get(digest: str) -> bytes`
  - `origin(digest: str) -> dict`
  - `has(digest: str) -> bool`

Смысл слоя — сделать переразбор бесплатным: парсер будет переписываться многократно, повторно ходить в сеть при этом нельзя.

- [ ] **Step 1: Написать падающий тест**

`tests/test_archive.py`:

```python
import pytest

from taxa.archive.store import Archive


def test_put_returns_sha256_and_roundtrips(tmp_path):
    archive = Archive(tmp_path)
    digest = archive.put(b"shalom", {"url": "https://example.test"})

    assert len(digest) == 64
    assert archive.get(digest) == b"shalom"
    assert archive.origin(digest)["url"] == "https://example.test"


def test_same_content_yields_same_digest(tmp_path):
    archive = Archive(tmp_path)
    assert archive.put(b"same", {"url": "a"}) == archive.put(b"same", {"url": "b"})


def test_has_reports_presence(tmp_path):
    archive = Archive(tmp_path)
    digest = archive.put(b"x", {})
    assert archive.has(digest)
    assert not archive.has("0" * 64)


def test_get_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        Archive(tmp_path).get("0" * 64)
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_archive.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.archive'`

- [ ] **Step 3: Реализовать**

`src/taxa/archive/__init__.py`: пустой файл.

`src/taxa/archive/store.py`:

```python
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path


class Archive:
    """Неизменяемое хранилище сырья, адресуемое по sha256."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _blob_path(self, digest: str) -> Path:
        return self.root / digest[:2] / digest

    def put(self, data: bytes, origin: dict) -> str:
        digest = hashlib.sha256(data).hexdigest()
        path = self._blob_path(digest)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(data)
            record = dict(origin)
            record["stored_at"] = datetime.now(UTC).isoformat()
            path.with_suffix(".json").write_text(
                json.dumps(record, ensure_ascii=False), encoding="utf-8"
            )
        return digest

    def get(self, digest: str) -> bytes:
        return self._blob_path(digest).read_bytes()

    def origin(self, digest: str) -> dict:
        return json.loads(self._blob_path(digest).with_suffix(".json").read_text(encoding="utf-8"))

    def has(self, digest: str) -> bool:
        return self._blob_path(digest).exists()
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_archive.py -v`
Expected: PASS, `4 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/archive/ tests/test_archive.py
git commit -m "Добавь контентно-адресуемый архив сырья"
```

---

### Task 8: Адаптер ויקיטקסט

**Files:**
- Create: `src/taxa/sources/wikisource.py`, `tests/test_wikisource.py`, `tests/fixtures/__init__.py`

**Interfaces:**
- Consumes: `SourceDoc`, `http_client`, `MIN_DELAY_SECONDS` из Task 6; `Archive` из Task 7
- Produces: `taxa.sources.wikisource.WikisourceSource`
  - `slug = "wikisource"`
  - `LAWS: tuple[str, ...]` — названия страниц
  - `discover() -> Iterator[SourceDoc]`
  - `fetch(doc: SourceDoc) -> tuple[bytes, dict]` — вики-текст в UTF-8 и происхождение с `revid`
  - `health() -> tuple[bool, str]`

- [ ] **Step 1: Написать падающий тест**

`tests/test_wikisource.py`:

```python
import json

import httpx

from taxa.sources.wikisource import API_URL, WikisourceSource


def _api_response(content: str, revid: int = 42) -> httpx.Response:
    payload = {
        "query": {
            "pages": {
                "8989": {
                    "title": "פקודת מס הכנסה",
                    "pageid": 8989,
                    "revisions": [
                        {
                            "revid": revid,
                            "timestamp": "2026-07-21T10:00:18Z",
                            "slots": {"main": {"*": content}},
                        }
                    ],
                }
            }
        }
    }
    return httpx.Response(200, text=json.dumps(payload))


def test_discover_lists_configured_laws():
    docs = list(WikisourceSource().discover())
    titles = [d.title_he for d in docs]
    assert "פקודת מס הכנסה" in titles
    assert all(d.kind == "law" for d in docs)
    assert all(d.url.startswith("https://he.wikisource.org/wiki/") for d in docs)


def test_fetch_returns_wikitext_and_origin():
    transport = httpx.MockTransport(lambda request: _api_response("{{ח:התחלה}}"))
    source = WikisourceSource(transport=transport)
    doc = next(d for d in source.discover() if d.title_he == "פקודת מס הכנסה")

    data, origin = source.fetch(doc)

    assert data.decode("utf-8") == "{{ח:התחלה}}"
    assert origin["revid"] == 42
    assert origin["url"] == doc.url
    assert origin["api_url"] == API_URL


def test_health_fails_when_marker_template_missing():
    transport = httpx.MockTransport(lambda request: _api_response("текст без шаблонов"))
    ok, detail = WikisourceSource(transport=transport).health()
    assert not ok
    assert "ח:התחלה" in detail
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_wikisource.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.sources.wikisource'`

- [ ] **Step 3: Реализовать**

`src/taxa/sources/wikisource.py`:

```python
import time
from collections.abc import Iterator
from urllib.parse import quote

import httpx

from taxa.sources.base import MIN_DELAY_SECONDS, USER_AGENT, SourceDoc

API_URL = "https://he.wikisource.org/w/api.php"
PAGE_URL = "https://he.wikisource.org/wiki/"

#: Налоговое ядро. Расширяется по мере прохождения вех.
LAWS: tuple[str, ...] = (
    "פקודת מס הכנסה",
    "חוק מס ערך מוסף",
    "חוק מיסוי מקרקעין (שבח ורכישה)",
)

START_TEMPLATE = "{{ח:התחלה}}"


class WikisourceSource:
    """Адаптер проекта «ספר החוקים הפתוח» на he.wikisource.org."""

    slug = "wikisource"

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport
        self._last_request = 0.0

    def _client(self) -> httpx.Client:
        return httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=60.0,
            follow_redirects=True,
            transport=self._transport,
        )

    def _throttle(self) -> None:
        if self._transport is not None:
            return
        elapsed = time.monotonic() - self._last_request
        if elapsed < MIN_DELAY_SECONDS:
            time.sleep(MIN_DELAY_SECONDS - elapsed)
        self._last_request = time.monotonic()

    def discover(self) -> Iterator[SourceDoc]:
        for title in LAWS:
            yield SourceDoc(
                doc_id=title,
                title_he=title,
                url=PAGE_URL + quote(title.replace(" ", "_")),
                kind="law",
            )

    def fetch(self, doc: SourceDoc) -> tuple[bytes, dict]:
        self._throttle()
        params = {
            "action": "query",
            "prop": "revisions",
            "titles": doc.title_he,
            "rvprop": "content|timestamp|ids",
            "rvslots": "main",
            "format": "json",
        }
        with self._client() as client:
            response = client.get(API_URL, params=params)
        response.raise_for_status()
        pages = response.json()["query"]["pages"]
        page = next(iter(pages.values()))
        if "revisions" not in page:
            raise LookupError(f"страница отсутствует: {doc.title_he}")
        revision = page["revisions"][0]
        content = revision["slots"]["main"]["*"]
        origin = {
            "url": doc.url,
            "api_url": API_URL,
            "title": page["title"],
            "pageid": page.get("pageid"),
            "revid": revision["revid"],
            "revision_timestamp": revision.get("timestamp"),
        }
        return content.encode("utf-8"), origin

    def health(self) -> tuple[bool, str]:
        doc = next(iter(self.discover()))
        try:
            data, origin = self.fetch(doc)
        except Exception as exc:  # noqa: BLE001 — отчёт о доступности, не поток управления
            return False, f"{doc.title_he}: {exc}"
        text = data.decode("utf-8")
        if START_TEMPLATE not in text:
            return False, f"{doc.title_he}: не найден шаблон {START_TEMPLATE}"
        return True, f"{doc.title_he}: {len(text)} символов, revid {origin['revid']}"
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_wikisource.py -v`
Expected: PASS, `3 passed`

- [ ] **Step 5: Проверить работу на живом источнике**

Run: `uv run taxa sources check`
Expected: строка вида `[OK ] wikisource: פקודת מס הכנסה: 919592 символов, revid 3025767`

- [ ] **Step 6: Коммит**

```bash
git add src/taxa/sources/wikisource.py tests/test_wikisource.py
git commit -m "Добавь адаптер ויקיטקסט с проверкой доступности"
```

---

### Task 9: Разбор шаблонов вики-текста

**Files:**
- Create: `src/taxa/parse/__init__.py`, `src/taxa/parse/wikitext.py`, `tests/test_wikitext_templates.py`

**Interfaces:**
- Consumes: ничего
- Produces:
  - `taxa.parse.wikitext.Template` — датакласс `(name: str, args: list[str], named: dict[str, str], start: int, end: int)`
  - `taxa.parse.wikitext.iter_templates(text: str) -> Iterator[Template]`

Разбор ручной, а не регулярным выражением: шаблоны вкладываются друг в друга (`{{ח:הערה|פורסם {{ח:חיצוני|...}}.}}`), и регулярка на такой вложенности молча режет текст.

- [ ] **Step 1: Написать падающий тест**

`tests/test_wikitext_templates.py`:

```python
from taxa.parse.wikitext import iter_templates


def test_parses_positional_args():
    (tpl,) = list(iter_templates("{{ח:סעיף|1|הגדרות}}"))
    assert tpl.name == "ח:סעיף"
    assert tpl.args == ["1", "הגדרות"]


def test_parses_named_args():
    (tpl,) = list(iter_templates("{{ח:ת|סוג=הגדרה}}"))
    assert tpl.args == []
    assert tpl.named == {"סוג": "הגדרה"}


def test_keeps_empty_positional_args():
    (tpl,) = list(iter_templates("{{ח:סעיף*|||תיקון: תשכ״ח־2|עוגן=סעיף 2.3}}"))
    assert tpl.args == ["", "", "תיקון: תשכ״ח־2"]
    assert tpl.named == {"עוגן": "סעיף 2.3"}


def test_nested_template_is_not_split():
    text = "{{ח:הערה|פורסם {{ח:חיצוני|צו מס הכנסה|הצו}}.}}"
    outer = next(iter_templates(text))
    assert outer.name == "ח:הערה"
    assert outer.args == ["פורסם {{ח:חיצוני|צו מס הכנסה|הצו}}."]


def test_reports_offsets_in_source():
    text = "שלום {{ח:ת}} עולם"
    (tpl,) = list(iter_templates(text))
    assert text[tpl.start : tpl.end] == "{{ח:ת}}"


def test_unclosed_template_is_skipped():
    assert list(iter_templates("{{ח:ת")) == []
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_wikitext_templates.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.parse'`

- [ ] **Step 3: Реализовать**

`src/taxa/parse/__init__.py`: пустой файл.

`src/taxa/parse/wikitext.py`:

```python
from collections.abc import Iterator
from dataclasses import dataclass, field


@dataclass
class Template:
    name: str
    args: list[str] = field(default_factory=list)
    named: dict[str, str] = field(default_factory=dict)
    start: int = 0
    end: int = 0


def _split_top_level(body: str) -> list[str]:
    """Делит тело шаблона по `|`, не заходя внутрь вложенных шаблонов."""
    parts, depth, current = [], 0, []
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if ch == "|" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    parts.append("".join(current))
    return parts


def iter_templates(text: str) -> Iterator[Template]:
    """Перечисляет шаблоны верхнего уровня в порядке появления."""
    i = 0
    while True:
        start = text.find("{{", i)
        if start == -1:
            return
        depth, pos = 0, start
        end = -1
        while pos < len(text) - 1:
            pair = text[pos : pos + 2]
            if pair == "{{":
                depth += 1
                pos += 2
                continue
            if pair == "}}":
                depth -= 1
                pos += 2
                if depth == 0:
                    end = pos
                    break
                continue
            pos += 1
        if end == -1:
            return
        parts = _split_top_level(text[start + 2 : end - 2])
        template = Template(name=parts[0].strip(), start=start, end=end)
        for part in parts[1:]:
            key, sep, value = part.partition("=")
            if sep and "{{" not in key:
                template.named[key.strip()] = value.strip()
            else:
                template.args.append(part.strip())
        yield template
        i = end
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_wikitext_templates.py -v`
Expected: PASS, `6 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/parse/ tests/test_wikitext_templates.py
git commit -m "Добавь разбор шаблонов вики-текста с учётом вложенности"
```

---

### Task 10: Дерево закона

**Files:**
- Modify: `src/taxa/parse/wikitext.py`
- Create: `tests/test_wikitext_tree.py`, `tests/fixtures/pmh_sample.wiki`

**Interfaces:**
- Consumes: `iter_templates` из Task 9; `taxa.hebrew.normalize` из Task 4
- Produces:
  - `taxa.parse.wikitext.Node` — датакласс `(level: str, number_he: str|None, anchor: str|None, title_he: str|None, amendments: list[str], text_he: str, raw_he: str, children: list[Node], depth: int)`
  - `taxa.parse.wikitext.LawDoc` — датакласс `(title_he: str, registry_id: str|None, preamble: list[Template], nodes: list[Node])`
  - `taxa.parse.wikitext.parse_law(wikitext: str) -> LawDoc`
  - `taxa.parse.wikitext.section_text(node: Node) -> str`

Соответствие уровней: `ח:קטע1` → `part`, `ח:קטע2` → `chapter`, `ח:קטע3` и `ח:קטע4` → `sign`, `ח:סעיף` и `ח:סעיף*` → `section`, `ח:תת…` → `subsection` с глубиной по числу букв `ת`.

**Две тонкости, на которых наивная реализация теряет данные.**

`{{ח:פנימי|...}}` и `{{ח:חיצוני|...}}` стоят *внутри* абзацев, но разбираются как самостоятельные шаблоны верхнего уровня. Если просто резать текст по границам шаблонов, абзац обрывается перед ссылкой и её видимый текст пропадает — в определении `”בן זוג רשום“` исчезнет `סעיף 64ב`. Поэтому такие шаблоны считаются частью текста: их видимая часть дописывается в текущий абзац.

Текст подпунктов (`ח:תת…`) принадлежит статье. `section_text` собирает статью целиком, включая подпункты, потому что чанк по спеке — это один `סעיף`. Поле `raw_he` хранит исходный фрагмент вики-текста статьи со всеми подпунктами: из него Task 11 извлекает ссылки, не разбирая текст повторно.

- [ ] **Step 1: Создать фикстуру**

`tests/fixtures/pmh_sample.wiki` — сокращённый фрагмент реальной страницы:

```
{{ח:התחלה}}
{{ח:כותרת|פקודת מס הכנסה [נוסח חדש]}}

{{ח:פתיח-התחלה}}
{{ח:מאגר|2000944}} {{ח:תיבה|דמ״י תשכ״א, 120|פקודת מס הכנסה [נוסח חדש]|https://fs.knesset.gov.il/4/law/4_lsr_vn_525693.pdf}}; {{ח:תיבה|ס״ח תשע״ו, 47|תיקון מס׳ 234|https://fs.knesset.gov.il/20/law/20_lsr_339305.pdf}}

{{ח:קטע1|חלק א|חלק א׳: פרשנות}}

{{ח:סעיף|1|הגדרות|תיקון: תשל״ג, תשע״ו}}
{{ח:ת}} בפקודה זו –
{{ח:ת|סוג=הגדרה}} ”אדם“ – לרבות חברה וחבר בני־אדם;
{{ח:ת|סוג=הגדרה}} ”בן זוג רשום“ – בן זוג שנקבע לפי {{ח:פנימי|סעיף 64ב|סעיף 64ב}};

{{ח:קטע1|חלק ב|חלק ב׳: הטלת המס}}

{{ח:קטע2|חלק ב פרק 1|פרק ראשון: המקור}}

{{ח:סעיף|2|הכנסה|תיקון: תשס״ב־3}}
{{ח:ת}} מס הכנסה יהא משתלם על הכנסתו של אדם.
{{ח:תת|(1)}} עסק ומשלח־יד, לרבות {{ח:חיצוני|חוק ניירות ערך|בחוק ניירות ערך}};
{{ח:תתת|(א)}} הכנסה מעסק;
```

- [ ] **Step 2: Написать падающий тест**

`tests/test_wikitext_tree.py`:

```python
from pathlib import Path

import pytest

from taxa.parse.wikitext import parse_law

FIXTURE = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"


@pytest.fixture
def law():
    return parse_law(FIXTURE.read_text(encoding="utf-8"))


def test_reads_title_and_registry_id(law):
    assert law.title_he == "פקודת מס הכנסה [נוסח חדש]"
    assert law.registry_id == "2000944"


def test_top_level_nodes_are_parts(law):
    assert [n.level for n in law.nodes] == ["part", "part"]
    assert law.nodes[0].title_he == "חלק א': פרשנות"


def test_section_carries_number_and_amendments(law):
    section = law.nodes[0].children[0]
    assert section.level == "section"
    assert section.number_he == "1"
    assert section.title_he == "הגדרות"
    assert section.amendments == ["תשל\"ג", "תשע\"ו"]


def test_section_text_is_normalized_and_joined(law):
    section = law.nodes[0].children[0]
    assert "בפקודה זו" in section.text_he
    assert '"אדם"' in section.text_he
    assert "חבר בני-אדם" in section.text_he


def test_chapter_nests_under_part(law):
    chapter = law.nodes[1].children[0]
    assert chapter.level == "chapter"
    assert chapter.title_he == "פרק ראשון: המקור"
    assert chapter.children[0].number_he == "2"


def test_subsection_depth_follows_tav_count(law):
    section = law.nodes[1].children[0].children[0]
    sub = section.children[0]
    assert sub.level == "subsection"
    assert sub.number_he == "(1)"
    assert sub.children[0].number_he == "(א)"


def test_link_surface_text_stays_in_paragraph(law):
    section = law.nodes[0].children[0]
    assert "סעיף 64ב" in section.text_he


def test_section_text_includes_subsections(law):
    from taxa.parse.wikitext import section_text

    section = law.nodes[1].children[0].children[0]
    full = section_text(section)
    assert "מס הכנסה יהא משתלם" in full
    assert "(1)" in full
    assert "עסק ומשלח-יד" in full
    assert "הכנסה מעסק" in full


def test_raw_he_covers_subsections(law):
    section = law.nodes[1].children[0].children[0]
    assert "{{ח:חיצוני|חוק ניירות ערך" in section.raw_he
    assert "{{ח:סעיף|1|" not in section.raw_he
```

- [ ] **Step 3: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_wikitext_tree.py -v`
Expected: FAIL, `ImportError: cannot import name 'parse_law'`

- [ ] **Step 4: Реализовать**

Добавить в `src/taxa/parse/wikitext.py`:

```python
from taxa.hebrew import normalize

_LEVEL_BY_TEMPLATE = {
    "ח:קטע1": "part",
    "ח:קטע2": "chapter",
    "ח:קטע3": "sign",
    "ח:קטע4": "sign",
}
_SECTION_TEMPLATES = {"ח:סעיף", "ח:סעיף*"}
_TEXT_TEMPLATES = {"ח:ת", "ח:הערה"}
_INLINE_TEMPLATES = {"ח:פנימי", "ח:חיצוני"}
_AMENDMENT_PREFIX = "תיקון:"


@dataclass
class Node:
    level: str
    number_he: str | None = None
    anchor: str | None = None
    title_he: str | None = None
    amendments: list[str] = field(default_factory=list)
    text_he: str = ""
    raw_he: str = ""
    children: list["Node"] = field(default_factory=list)
    depth: int = 0


@dataclass
class LawDoc:
    title_he: str
    registry_id: str | None
    preamble: list[Template] = field(default_factory=list)
    nodes: list[Node] = field(default_factory=list)


def _subsection_depth(name: str) -> int | None:
    body = name.removeprefix("ח:")
    return len(body) if body and set(body) == {"ת"} and len(body) > 1 else None


def _parse_amendments(raw: str) -> list[str]:
    if not raw.startswith(_AMENDMENT_PREFIX):
        return []
    tail = raw[len(_AMENDMENT_PREFIX) :]
    return [normalize(part) for part in tail.split(",") if part.strip()]


def _tail_text(text: str, template: Template, next_start: int) -> str:
    return normalize(text[template.end : next_start])


def _append(node: Node, addition: str) -> None:
    if addition:
        node.text_he = normalize(f"{node.text_he} {addition}".strip())


def section_text(node: Node) -> str:
    """Полный текст статьи вместе с подпунктами — единица цитирования по спеке."""
    parts = [node.text_he]
    for child in node.children:
        label = f"{child.number_he} " if child.number_he else ""
        parts.append(f"{label}{section_text(child)}")
    return normalize(" ".join(p for p in parts if p))


def parse_law(wikitext: str) -> LawDoc:
    """Разбирает страницу «ספר החוקים הפתוח» в дерево узлов."""
    templates = list(iter_templates(wikitext))
    title, registry_id = "", None
    preamble: list[Template] = []
    for tpl in templates:
        if tpl.name == "ח:כותרת" and tpl.args:
            title = normalize(tpl.args[0])
        elif tpl.name == "ח:מאגר" and tpl.args:
            registry_id = tpl.args[0].strip()
        elif tpl.name == "ח:תיבה":
            preamble.append(tpl)

    roots: list[Node] = []
    stack: list[Node] = []
    current_text_owner: Node | None = None
    section_marks: list[tuple[Node, int]] = []
    block_starts: list[int] = []

    def attach(node: Node, rank: int) -> None:
        while stack and _rank(stack[-1]) >= rank:
            stack.pop()
        (stack[-1].children if stack else roots).append(node)
        stack.append(node)

    def _rank(node: Node) -> int:
        order = {"part": 1, "chapter": 2, "sign": 3, "section": 4}
        return order.get(node.level, 4 + node.depth)

    for index, tpl in enumerate(templates):
        next_start = templates[index + 1].start if index + 1 < len(templates) else len(wikitext)

        if tpl.name in _LEVEL_BY_TEMPLATE:
            level = _LEVEL_BY_TEMPLATE[tpl.name]
            anchor = tpl.args[0].strip() if tpl.args else None
            heading = normalize(tpl.args[1]) if len(tpl.args) > 1 else None
            node = Node(level=level, anchor=anchor or None, title_he=heading)
            attach(node, _rank(node))
            block_starts.append(tpl.start)
            current_text_owner = None
            continue

        if tpl.name in _SECTION_TEMPLATES:
            number = normalize(tpl.args[0]) if tpl.args else ""
            heading = normalize(tpl.args[1]) if len(tpl.args) > 1 else None
            amendments: list[str] = []
            for arg in tpl.args[2:]:
                amendments.extend(_parse_amendments(normalize(arg)))
            node = Node(
                level="section",
                number_he=number or None,
                anchor=tpl.named.get("עוגן"),
                title_he=heading or None,
                amendments=amendments,
            )
            attach(node, 4)
            block_starts.append(tpl.start)
            section_marks.append((node, tpl.start))
            current_text_owner = node
            node.text_he = _tail_text(wikitext, tpl, next_start)
            continue

        depth = _subsection_depth(tpl.name)
        if depth is not None:
            number = normalize(tpl.args[0]) if tpl.args else None
            node = Node(level="subsection", number_he=number or None, depth=depth)
            attach(node, 4 + depth)
            current_text_owner = node
            node.text_he = _tail_text(wikitext, tpl, next_start)
            continue

        if current_text_owner is None:
            continue

        if tpl.name in _INLINE_TEMPLATES:
            # Ссылка стоит внутри абзаца: сохраняем её видимый текст и продолжение абзаца.
            surface = normalize(tpl.args[1]) if len(tpl.args) > 1 else (
                normalize(tpl.args[0]) if tpl.args else ""
            )
            _append(current_text_owner, surface)
            _append(current_text_owner, _tail_text(wikitext, tpl, next_start))
            continue

        if tpl.name in _TEXT_TEMPLATES:
            _append(current_text_owner, _tail_text(wikitext, tpl, next_start))

    for node, start in section_marks:
        later = [s for s in block_starts if s > start]
        node.raw_he = wikitext[start : min(later)] if later else wikitext[start:]

    return LawDoc(title_he=title, registry_id=registry_id, preamble=preamble, nodes=roots)
```

- [ ] **Step 5: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_wikitext_tree.py -v`
Expected: PASS, `9 passed`

- [ ] **Step 6: Прогнать на полном тексте закона**

Создать `scripts/inspect_law.py`:

```python
"""Сверка разбора с замерами источника. Запуск: uv run python scripts/inspect_law.py"""

from taxa.parse.wikitext import Node, parse_law
from taxa.sources.wikisource import WikisourceSource


def walk(nodes: list[Node]):
    for node in nodes:
        yield node
        yield from walk(node.children)


def main() -> None:
    source = WikisourceSource()
    doc = next(source.discover())
    data, _ = source.fetch(doc)
    law = parse_law(data.decode("utf-8"))
    sections = [n for n in walk(law.nodes) if n.level == "section"]
    print(f"название:        {law.title_he}")
    print(f"מאגר:            {law.registry_id}")
    print(f"верхний уровень: {len(law.nodes)}")
    print(f"преамбула:       {len(law.preamble)}")
    print(f"статей:          {len(sections)}")
    print(f"без текста:      {sum(1 for s in sections if not s.text_he)}")


if __name__ == "__main__":
    main()
```

Run: `uv run python scripts/inspect_law.py`
Expected: `верхний уровень: 16`, `преамбула: 341`, `статей: 704` — совпадает с замером источника из шапки плана (16 шаблонов `ח:קטע1`, 341 `ח:תיבה`, 577 `ח:סעיף` плюс 127 `ח:סעיף*`). Расхождение по любой строке означает ошибку разбора и разбирается до перехода к следующей задаче.

- [ ] **Step 7: Коммит**

```bash
git add src/taxa/parse/wikitext.py tests/test_wikitext_tree.py tests/fixtures/pmh_sample.wiki scripts/inspect_law.py
git commit -m "Добавь построение дерева закона из шаблонов"
```

---

### Task 11: Извлечение перекрёстных ссылок

**Files:**
- Create: `src/taxa/parse/refs.py`, `tests/test_refs.py`

**Interfaces:**
- Consumes: `iter_templates` из Task 9; `normalize` из Task 4
- Produces:
  - `taxa.parse.refs.Ref` — датакласс `(kind: str, target_raw: str, surface_text: str)`, `kind` ∈ `{"internal", "external"}`
  - `taxa.parse.refs.extract_refs(wikitext: str) -> list[Ref]`

Ссылки собираются сейчас, потому что источник даёт их явными шаблонами — 2054 внутренних и 929 внешних только в פקודת מס הכנסה. Восстанавливать эту связь позже по тексту пришлось бы эвристиками.

Функция работает по `Node.raw_he` из Task 10 — исходному фрагменту статьи вместе с подпунктами, поэтому ссылка, стоящая внутри подпункта, тоже попадает в результат.

- [ ] **Step 1: Написать падающий тест**

`tests/test_refs.py`:

```python
from taxa.parse.refs import extract_refs


def test_extracts_internal_ref():
    (ref,) = extract_refs("{{ח:פנימי|סעיף 64ב|סעיף 64ב}}")
    assert ref.kind == "internal"
    assert ref.target_raw == "סעיף 64ב"
    assert ref.surface_text == "סעיף 64ב"


def test_extracts_external_ref():
    (ref,) = extract_refs("{{ח:חיצוני|חוק ניירות ערך|בחוק ניירות ערך}}")
    assert ref.kind == "external"
    assert ref.target_raw == "חוק ניירות ערך"


def test_target_is_normalized():
    (ref,) = extract_refs("{{ח:פנימי|סעיף כ״א|שם}}")
    assert ref.target_raw == 'סעיף כ"א'


def test_nested_refs_inside_note_are_found():
    text = "{{ח:הערה|פורסם {{ח:חיצוני|צו מס הכנסה|הצו}}.}}"
    assert [r.kind for r in extract_refs(text)] == ["external"]


def test_other_templates_ignored():
    assert extract_refs("{{ח:ת|סוג=הגדרה}}") == []
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_refs.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.parse.refs'`

- [ ] **Step 3: Реализовать**

`src/taxa/parse/refs.py`:

```python
from dataclasses import dataclass

from taxa.hebrew import normalize
from taxa.parse.wikitext import iter_templates

_KINDS = {"ח:פנימי": "internal", "ח:חיצוני": "external"}


@dataclass(frozen=True)
class Ref:
    kind: str
    target_raw: str
    surface_text: str


def extract_refs(wikitext: str) -> list[Ref]:
    """Собирает ссылки из шаблонов, включая вложенные в примечания."""
    refs: list[Ref] = []
    for tpl in iter_templates(wikitext):
        kind = _KINDS.get(tpl.name)
        if kind and tpl.args:
            target = normalize(tpl.args[0])
            surface = normalize(tpl.args[1]) if len(tpl.args) > 1 else target
            refs.append(Ref(kind=kind, target_raw=target, surface_text=surface))
            continue
        for arg in tpl.args:
            if "{{" in arg:
                refs.extend(extract_refs(arg))
    return refs
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_refs.py -v`
Expected: PASS, `5 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/parse/refs.py tests/test_refs.py
git commit -m "Добавь извлечение перекрёстных ссылок"
```

---

### Task 12: Реестр תיקונים

**Files:**
- Create: `src/taxa/temporal/__init__.py`, `src/taxa/temporal/amendments.py`, `tests/test_amendments.py`

**Interfaces:**
- Consumes: `Template` из Task 9; `hebrew_year_to_gregorian`, `normalize` из Tasks 4–5
- Produces:
  - `taxa.temporal.amendments.AmendmentRef` — датакласс `(label: str, gazette: str, hebrew_year: str, gregorian_year: int, title_he: str, url: str | None)`
  - `taxa.temporal.amendments.build_registry(preamble: list[Template]) -> dict[str, AmendmentRef]` — ключ `hebrew_year`
  - `taxa.temporal.amendments.valid_from(amendments: list[str], registry: dict[str, AmendmentRef], fallback: date) -> tuple[date, str | None]`

`fallback` — дата первой публикации закона: у статей без списка תיקון редакция действует с момента принятия закона.

- [ ] **Step 1: Написать падающий тест**

`tests/test_amendments.py`:

```python
from datetime import date

from taxa.parse.wikitext import iter_templates
from taxa.temporal.amendments import build_registry, valid_from

PREAMBLE = (
    "{{ח:תיבה|דמ״י תשכ״א, 120|פקודת מס הכנסה|https://fs.knesset.gov.il/a.pdf}}; "
    "{{ח:תיבה|ס״ח תשע״ו, 47|תיקון מס׳ 234|https://fs.knesset.gov.il/b.pdf}}"
)
FALLBACK = date(1961, 1, 1)


def _registry():
    return build_registry([t for t in iter_templates(PREAMBLE) if t.name == "ח:תיבה"])


def test_registry_keyed_by_hebrew_year():
    registry = _registry()
    assert set(registry) == {'תשכ"א', 'תשע"ו'}


def test_registry_entry_fields():
    entry = _registry()['תשע"ו']
    assert entry.gazette == 'ס"ח'
    assert entry.gregorian_year == 2016
    assert entry.title_he == "תיקון מס' 234"
    assert entry.url == "https://fs.knesset.gov.il/b.pdf"


def test_valid_from_uses_latest_amendment():
    when, label = valid_from(['תשל"ג', 'תשע"ו'], _registry(), FALLBACK)
    assert when == date(2016, 1, 1)
    assert label == 'תשע"ו'


def test_unknown_amendment_still_dated_by_year():
    when, label = valid_from(['תשפ"ג'], _registry(), FALLBACK)
    assert when == date(2023, 1, 1)
    assert label == 'תשפ"ג'


def test_no_amendments_falls_back_to_enactment():
    when, label = valid_from([], _registry(), FALLBACK)
    assert when == FALLBACK
    assert label is None
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_amendments.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.temporal'`

- [ ] **Step 3: Реализовать**

`src/taxa/temporal/__init__.py`: пустой файл.

`src/taxa/temporal/amendments.py`:

```python
from dataclasses import dataclass
from datetime import date

from taxa.hebrew import hebrew_year_to_gregorian, normalize
from taxa.parse.wikitext import Template


@dataclass(frozen=True)
class AmendmentRef:
    label: str
    gazette: str
    hebrew_year: str
    gregorian_year: int
    title_he: str
    url: str | None


def _split_citation(raw: str) -> tuple[str, str]:
    """`ס"ח תשע"ו, 47` → (`ס"ח`, `תשע"ו`)."""
    head = normalize(raw).split(",")[0]
    parts = head.split()
    if len(parts) >= 2:
        return parts[0], parts[1]
    return "", head


def build_registry(preamble: list[Template]) -> dict[str, AmendmentRef]:
    """Строит реестр תיקונים из шаблонов `ח:תיבה` преамбулы."""
    registry: dict[str, AmendmentRef] = {}
    for tpl in preamble:
        if not tpl.args:
            continue
        gazette, hebrew_year = _split_citation(tpl.args[0])
        if not hebrew_year:
            continue
        try:
            gregorian = hebrew_year_to_gregorian(hebrew_year)
        except ValueError:
            continue
        title = normalize(tpl.args[1]) if len(tpl.args) > 1 else ""
        url = tpl.args[2].strip() if len(tpl.args) > 2 and tpl.args[2].strip() else None
        registry[hebrew_year] = AmendmentRef(
            label=hebrew_year,
            gazette=gazette,
            hebrew_year=hebrew_year,
            gregorian_year=gregorian,
            title_he=title,
            url=url,
        )
    return registry


def valid_from(
    amendments: list[str],
    registry: dict[str, AmendmentRef],
    fallback: date,
) -> tuple[date, str | None]:
    """Дата последней редакции статьи и метка внёсшего её תיקון.

    Викитекст не хранит точный день вступления в силу, поэтому берётся 1 января
    григорианского года. Точные даты приходят из PDF Кнессета на вехе M4.
    """
    best: tuple[int, str] | None = None
    for raw in amendments:
        label = normalize(raw)
        entry = registry.get(label.split("-")[0])
        try:
            year = entry.gregorian_year if entry else hebrew_year_to_gregorian(label)
        except ValueError:
            continue
        if best is None or year > best[0]:
            best = (year, label)
    if best is None:
        return fallback, None
    return date(best[0], 1, 1), best[1]
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_amendments.py -v`
Expected: PASS, `5 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/temporal/ tests/test_amendments.py
git commit -m "Добавь реестр תיקונים и расчёт даты редакции"
```

---

### Task 13: Структурные инварианты

**Files:**
- Create: `src/taxa/structure/__init__.py`, `src/taxa/structure/invariants.py`, `tests/test_invariants.py`

**Interfaces:**
- Consumes: `Node`, `LawDoc` из Task 10
- Produces:
  - `taxa.structure.invariants.Violation` — датакласс `(rule: str, detail: str)`
  - `taxa.structure.invariants.check(law: LawDoc) -> list[Violation]`

Проверяются: у закона есть название; хотя бы одна статья; у каждой статьи есть номер или якорь; текст статьи непустой; номера статей не повторяются.

**Отклонение от спеки, обоснованное источником.** Раздел 9.1 спеки требует проверки «нет пропусков в нумерации статей». В израильском законодательстве пропуск — штатное явление: отменённая статья исчезает из сводного текста, а вставленные статьи нумеруются буквами (`64ב` между `64` и `65`), так что арифметической последовательности не существует в принципе. Жёсткая проверка давала бы сотни ложных срабатываний и была бы отключена в первую же неделю. Обнаружение пропусков переносится в M4, где появляется сверка с официальным текстом Кнессета: там пропуск можно отличить от отмены, потому что известно, какой תיקון статью отменил. До тех пор роль защиты от молчаливой порчи корпуса играют остальные четыре инварианта.

- [ ] **Step 1: Написать падающий тест**

`tests/test_invariants.py`:

```python
from taxa.parse.wikitext import LawDoc, Node
from taxa.structure.invariants import check


def _law(nodes):
    return LawDoc(title_he="חוק", registry_id="1", preamble=[], nodes=nodes)


def _section(number="1", text="טקסט", anchor=None):
    return Node(level="section", number_he=number, anchor=anchor, text_he=text)


def test_valid_law_has_no_violations():
    assert check(_law([_section()])) == []


def test_missing_title_reported():
    law = _law([_section()])
    law.title_he = ""
    assert any(v.rule == "title_missing" for v in check(law))


def test_law_without_sections_reported():
    assert any(v.rule == "no_sections" for v in check(_law([])))


def test_section_without_number_or_anchor_reported():
    assert any(v.rule == "section_unaddressable" for v in check(_law([_section(number=None)])))


def test_section_with_anchor_only_is_valid():
    assert check(_law([_section(number=None, anchor="סעיף 2.1")])) == []


def test_empty_section_text_reported():
    assert any(v.rule == "section_empty" for v in check(_law([_section(text="")])))


def test_duplicate_numbers_reported():
    assert any(v.rule == "duplicate_number" for v in check(_law([_section(), _section()])))
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_invariants.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.structure'`

- [ ] **Step 3: Реализовать**

`src/taxa/structure/__init__.py`: пустой файл.

`src/taxa/structure/invariants.py`:

```python
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

from taxa.parse.wikitext import LawDoc, Node, section_text


@dataclass(frozen=True)
class Violation:
    rule: str
    detail: str


def walk(nodes: list[Node]) -> Iterator[Node]:
    for node in nodes:
        yield node
        yield from walk(node.children)


def check(law: LawDoc) -> list[Violation]:
    """Возвращает нарушения структурных инвариантов. Пустой список — корпус пригоден."""
    violations: list[Violation] = []
    if not law.title_he:
        violations.append(Violation("title_missing", "у закона нет названия"))

    sections = [n for n in walk(law.nodes) if n.level == "section"]
    if not sections:
        violations.append(Violation("no_sections", "в законе не найдено ни одной статьи"))

    for section in sections:
        address = section.number_he or section.anchor
        if not address:
            violations.append(
                Violation("section_unaddressable", f"статья без номера и якоря: {section.title_he}")
            )
        if not section_text(section).strip():
            violations.append(Violation("section_empty", f"пустой текст статьи: {address}"))

    numbers = Counter(s.number_he for s in sections if s.number_he)
    for number, count in numbers.items():
        if count > 1:
            violations.append(Violation("duplicate_number", f"номер {number} встречается {count} раз"))

    return violations
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_invariants.py -v`
Expected: PASS, `7 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/structure/ tests/test_invariants.py
git commit -m "Добавь проверку структурных инвариантов закона"
```

---

### Task 14: Запись корпуса в базу

**Files:**
- Create: `src/taxa/structure/persist.py`, `tests/test_persist.py`

**Interfaces:**
- Consumes: `LawDoc`, `Node` (Task 10); `extract_refs` (Task 11); `build_registry`, `valid_from` (Task 12); `check` (Task 13); `apply_migrations`, `connect` (Tasks 2–3)
- Produces:
  - `taxa.structure.persist.CorpusError` — исключение
  - `taxa.structure.persist.store_law(conn, law: LawDoc, *, source_slug: str, url: str, raw_sha256: str, enacted: date) -> int` — возвращает `document.id`

Ключевое поведение: при любом нарушении инвариантов — `CorpusError` и полный откат. Половина закона в поиске хуже его отсутствия.

Текст редакции берётся из `section_text` — статья целиком, вместе с подпунктами. Ссылки извлекаются из `raw_he`, поэтому ссылка внутри подпункта записывается на его статью: связь «статья ↔ статья» нужна именно на этом уровне.

- [ ] **Step 1: Написать падающий тест**

`tests/test_persist.py`:

```python
import os
from datetime import date
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.parse.wikitext import parse_law
from taxa.structure.persist import CorpusError, store_law

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_DATABASE_URL"), reason="БД недоступна")

FIXTURE = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"
ENACTED = date(1961, 1, 1)


@pytest.fixture
def conn():
    with connect(load_settings()) as connection:
        apply_migrations(connection, Path("migrations"))
        connection.execute("TRUNCATE document, provision, provision_version, citation, chunk, source CASCADE")
        connection.commit()
        yield connection


def _store(conn):
    law = parse_law(FIXTURE.read_text(encoding="utf-8"))
    return store_law(
        conn, law, source_slug="wikisource", url="https://he.wikisource.org/x",
        raw_sha256="0" * 64, enacted=ENACTED,
    )


def test_stores_sections_with_versions(conn):
    document_id = _store(conn)
    count = conn.execute(
        "SELECT count(*) FROM provision WHERE document_id = %s AND level = 'section'",
        (document_id,),
    ).fetchone()[0]
    assert count == 2

    versions = conn.execute("SELECT count(*) FROM provision_version").fetchone()[0]
    assert versions == count


def test_section_one_dated_by_latest_amendment(conn):
    _store(conn)
    row = conn.execute(
        "SELECT pv.valid_from, pv.valid_to, pv.amended_by FROM provision_version pv"
        " JOIN provision p ON p.id = pv.provision_id WHERE p.number_he = '1'"
    ).fetchone()
    assert row[0] == date(2016, 1, 1)
    assert row[1] is None
    assert row[2] == 'תשע"ו'


def test_path_contains_parent_hierarchy(conn):
    _store(conn)
    path = conn.execute("SELECT path_he FROM provision WHERE number_he = '2'").fetchone()[0]
    assert "חלק ב'" in path
    assert "פרק ראשון" in path


def test_citations_recorded(conn):
    _store(conn)
    kinds = conn.execute("SELECT kind, count(*) FROM citation GROUP BY kind").fetchall()
    assert dict(kinds) == {"internal": 1, "external": 1}


def test_broken_law_is_rejected_entirely(conn):
    law = parse_law(FIXTURE.read_text(encoding="utf-8"))
    law.title_he = ""
    with pytest.raises(CorpusError):
        store_law(
            conn, law, source_slug="wikisource", url="https://he.wikisource.org/y",
            raw_sha256="1" * 64, enacted=ENACTED,
        )
    conn.rollback()
    assert conn.execute("SELECT count(*) FROM document").fetchone()[0] == 0
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_persist.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.structure.persist'`

- [ ] **Step 3: Реализовать**

`src/taxa/structure/persist.py`:

```python
from datetime import date

import psycopg

from taxa.parse.refs import extract_refs
from taxa.parse.wikitext import LawDoc, Node, section_text
from taxa.structure.invariants import check
from taxa.temporal.amendments import build_registry, valid_from

PATH_SEPARATOR = " › "


class CorpusError(RuntimeError):
    """Закон не прошёл структурную проверку и не записан."""


def _ensure_source(conn: psycopg.Connection, slug: str) -> int:
    row = conn.execute("SELECT id FROM source WHERE slug = %s", (slug,)).fetchone()
    if row:
        return row[0]
    return conn.execute(
        "INSERT INTO source (slug, title_he, base_url) VALUES (%s, %s, %s) RETURNING id",
        (slug, slug, "https://he.wikisource.org"),
    ).fetchone()[0]


def _label(node: Node) -> str:
    parts = [p for p in (node.number_he, node.title_he) if p]
    return " ".join(parts) or (node.anchor or node.level)


def store_law(
    conn: psycopg.Connection,
    law: LawDoc,
    *,
    source_slug: str,
    url: str,
    raw_sha256: str,
    enacted: date,
) -> int:
    violations = check(law)
    if violations:
        raise CorpusError("; ".join(f"{v.rule}: {v.detail}" for v in violations))

    registry = build_registry(law.preamble)
    source_id = _ensure_source(conn, source_slug)
    document_id = conn.execute(
        "INSERT INTO document (source_id, kind, title_he, external_id, url, raw_sha256)"
        " VALUES (%s, 'law', %s, %s, %s, %s) RETURNING id",
        (source_id, law.title_he, law.registry_id, url, raw_sha256),
    ).fetchone()[0]

    ordinal = 0

    def insert(node: Node, parent_id: int | None, prefix: str) -> None:
        nonlocal ordinal
        ordinal += 1
        path = f"{prefix}{PATH_SEPARATOR}{_label(node)}" if prefix else _label(node)
        provision_id = conn.execute(
            "INSERT INTO provision"
            " (document_id, parent_id, level, number_he, anchor, title_he, path_he, ordinal)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                document_id, parent_id, node.level, node.number_he,
                node.anchor, node.title_he, path, ordinal,
            ),
        ).fetchone()[0]

        if node.level == "section":
            when, label = valid_from(node.amendments, registry, enacted)
            conn.execute(
                "INSERT INTO provision_version"
                " (provision_id, text_he, valid_from, valid_to, amended_by, source_ref)"
                " VALUES (%s, %s, %s, NULL, %s, %s)",
                (provision_id, section_text(node), when, label, f"{url}#{raw_sha256[:12]}"),
            )
            for ref in extract_refs(node.raw_he):
                conn.execute(
                    "INSERT INTO citation (from_provision, kind, target_raw, surface_text)"
                    " VALUES (%s, %s, %s, %s)",
                    (provision_id, ref.kind, ref.target_raw, ref.surface_text),
                )

        for child in node.children:
            insert(child, provision_id, path)

    for root in law.nodes:
        insert(root, None, law.title_he)

    conn.commit()
    return document_id
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_persist.py -v`
Expected: PASS, `5 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/structure/persist.py tests/test_persist.py
git commit -m "Добавь запись корпуса в БД с откатом при нарушении инвариантов"
```

---

### Task 15: Чанки

**Files:**
- Create: `src/taxa/index/__init__.py`, `src/taxa/index/chunks.py`, `tests/test_chunks.py`

**Interfaces:**
- Consumes: таблицы `provision`, `provision_version` из Task 14
- Produces: `taxa.index.chunks.build_chunks(conn, document_id: int) -> int` — число созданных чанков

Чанк = одна редакция статьи. Текст чанка предваряется родительским путём, чтобы поиск видел контекст (`פקודת מס הכנסה › חלק ב' › פרק ראשון › 2 הכנסה`), а фильтр по дате работал на этапе выборки.

- [ ] **Step 1: Написать падающий тест**

`tests/test_chunks.py`:

```python
import os
from datetime import date
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.index.chunks import build_chunks
from taxa.parse.wikitext import parse_law
from taxa.structure.persist import store_law

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_DATABASE_URL"), reason="БД недоступна")

FIXTURE = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"


@pytest.fixture
def document_id():
    with connect(load_settings()) as conn:
        apply_migrations(conn, Path("migrations"))
        conn.execute("TRUNCATE document, provision, provision_version, citation, chunk, source CASCADE")
        conn.commit()
        law = parse_law(FIXTURE.read_text(encoding="utf-8"))
        doc_id = store_law(
            conn, law, source_slug="wikisource", url="https://x",
            raw_sha256="0" * 64, enacted=date(1961, 1, 1),
        )
        yield conn, doc_id


def test_creates_one_chunk_per_version(document_id):
    conn, doc_id = document_id
    assert build_chunks(conn, doc_id) == 2
    assert conn.execute("SELECT count(*) FROM chunk").fetchone()[0] == 2


def test_chunk_text_starts_with_path(document_id):
    conn, doc_id = document_id
    build_chunks(conn, doc_id)
    text = conn.execute(
        "SELECT text_he FROM chunk WHERE path_he LIKE %s", ("%פרק ראשון%",)
    ).fetchone()[0]
    assert text.startswith("פקודת מס הכנסה")
    assert "מס הכנסה יהא משתלם" in text


def test_chunk_copies_validity_period(document_id):
    conn, doc_id = document_id
    build_chunks(conn, doc_id)
    row = conn.execute(
        "SELECT valid_from, valid_to FROM chunk WHERE path_he LIKE %s", ("%הגדרות%",)
    ).fetchone()
    assert row == (date(2016, 1, 1), None)


def test_rebuild_is_idempotent(document_id):
    conn, doc_id = document_id
    build_chunks(conn, doc_id)
    build_chunks(conn, doc_id)
    assert conn.execute("SELECT count(*) FROM chunk").fetchone()[0] == 2
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_chunks.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.index'`

- [ ] **Step 3: Реализовать**

`src/taxa/index/__init__.py`: пустой файл.

`src/taxa/index/chunks.py`:

```python
import psycopg


def build_chunks(conn: psycopg.Connection, document_id: int) -> int:
    """Пересобирает чанки документа. Один чанк на редакцию статьи."""
    conn.execute(
        "DELETE FROM chunk WHERE version_id IN ("
        "  SELECT pv.id FROM provision_version pv"
        "  JOIN provision p ON p.id = pv.provision_id WHERE p.document_id = %s)",
        (document_id,),
    )
    rows = conn.execute(
        "SELECT pv.id, p.path_he, pv.text_he, pv.valid_from, pv.valid_to"
        " FROM provision_version pv JOIN provision p ON p.id = pv.provision_id"
        " WHERE p.document_id = %s ORDER BY p.ordinal",
        (document_id,),
    ).fetchall()

    for version_id, path, text, valid_from, valid_to in rows:
        conn.execute(
            "INSERT INTO chunk (version_id, text_he, path_he, valid_from, valid_to)"
            " VALUES (%s, %s, %s, %s, %s)",
            (version_id, f"{path}\n{text}", path, valid_from, valid_to),
        )
    conn.commit()
    return len(rows)
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_chunks.py -v`
Expected: PASS, `4 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/index/ tests/test_chunks.py
git commit -m "Добавь сборку чанков с родительским путём"
```

---

### Task 16: Векторизация

**Files:**
- Create: `src/taxa/index/embed.py`, `tests/test_embed.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Consumes: таблица `chunk` из Task 15; `normalize` из Task 4
- Produces:
  - `taxa.index.embed.Embedder` — протокол с `encode(texts: list[str]) -> list[EmbeddingResult]`
  - `taxa.index.embed.EmbeddingResult` — датакласс `(dense: list[float], sparse: dict[str, float])`
  - `taxa.index.embed.BGEM3Embedder` — реальная модель, `DIMENSION = 1024`
  - `taxa.index.embed.embed_document(conn, document_id: int, embedder: Embedder, batch_size: int = 16) -> int`

Тесты идут на подставном `Embedder`: загружать 2 ГБ весов ради проверки записи в БД незачем, а реальная модель проверяется отдельным шагом вручную.

- [ ] **Step 1: Добавить зависимость**

В `pyproject.toml`, секция `[project.optional-dependencies]`:

```toml
embed = ["FlagEmbedding>=1.3", "torch>=2.4"]
```

- [ ] **Step 2: Написать падающий тест**

`tests/test_embed.py`:

```python
import os
from datetime import date
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.index.chunks import build_chunks
from taxa.index.embed import DIMENSION, EmbeddingResult, embed_document
from taxa.parse.wikitext import parse_law
from taxa.structure.persist import store_law

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_DATABASE_URL"), reason="БД недоступна")

FIXTURE = Path(__file__).parent / "fixtures" / "pmh_sample.wiki"


class FakeEmbedder:
    def __init__(self):
        self.seen: list[str] = []

    def encode(self, texts: list[str]) -> list[EmbeddingResult]:
        self.seen.extend(texts)
        return [
            EmbeddingResult(dense=[float(len(t) % 7)] * DIMENSION, sparse={"מס": 0.9})
            for t in texts
        ]


@pytest.fixture
def prepared():
    with connect(load_settings()) as conn:
        apply_migrations(conn, Path("migrations"))
        conn.execute("TRUNCATE document, provision, provision_version, citation, chunk, source CASCADE")
        conn.commit()
        law = parse_law(FIXTURE.read_text(encoding="utf-8"))
        doc_id = store_law(
            conn, law, source_slug="wikisource", url="https://x",
            raw_sha256="0" * 64, enacted=date(1961, 1, 1),
        )
        build_chunks(conn, doc_id)
        yield conn, doc_id


def test_writes_dense_and_sparse(prepared):
    conn, doc_id = prepared
    assert embed_document(conn, doc_id, FakeEmbedder()) == 2
    row = conn.execute("SELECT dense, sparse FROM chunk LIMIT 1").fetchone()
    assert len(row[0]) == DIMENSION
    assert row[1] == {"מס": 0.9}


def test_skips_already_embedded(prepared):
    conn, doc_id = prepared
    embedder = FakeEmbedder()
    embed_document(conn, doc_id, embedder)
    first_pass = len(embedder.seen)
    assert embed_document(conn, doc_id, embedder) == 0
    assert len(embedder.seen) == first_pass


def test_respects_batch_size(prepared):
    conn, doc_id = prepared

    class Counting(FakeEmbedder):
        batches = 0

        def encode(self, texts):
            Counting.batches += 1
            return super().encode(texts)

    embed_document(conn, doc_id, Counting(), batch_size=1)
    assert Counting.batches == 2
```

- [ ] **Step 3: Запустить и убедиться, что падает**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_embed.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.index.embed'`

- [ ] **Step 4: Реализовать**

`src/taxa/index/embed.py`:

```python
import json
from dataclasses import dataclass
from typing import Protocol

import psycopg

DIMENSION = 1024
MODEL_NAME = "BAAI/bge-m3"


@dataclass(frozen=True)
class EmbeddingResult:
    dense: list[float]
    sparse: dict[str, float]


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> list[EmbeddingResult]: ...


class BGEM3Embedder:
    """Плотные и разреженные веса одной моделью — иврит без отдельного стеммера."""

    def __init__(self, use_fp16: bool = True) -> None:
        from FlagEmbedding import BGEM3FlagModel

        self._model = BGEM3FlagModel(MODEL_NAME, use_fp16=use_fp16)

    def encode(self, texts: list[str]) -> list[EmbeddingResult]:
        output = self._model.encode(texts, return_dense=True, return_sparse=True)
        results = []
        for dense, sparse in zip(output["dense_vecs"], output["lexical_weights"], strict=True):
            results.append(
                EmbeddingResult(
                    dense=[float(x) for x in dense],
                    sparse={str(k): float(v) for k, v in sparse.items()},
                )
            )
        return results


def embed_document(
    conn: psycopg.Connection,
    document_id: int,
    embedder: Embedder,
    batch_size: int = 16,
) -> int:
    """Векторизует чанки документа, у которых ещё нет вектора."""
    rows = conn.execute(
        "SELECT c.id, c.text_he FROM chunk c"
        " JOIN provision_version pv ON pv.id = c.version_id"
        " JOIN provision p ON p.id = pv.provision_id"
        " WHERE p.document_id = %s AND c.dense IS NULL ORDER BY c.id",
        (document_id,),
    ).fetchall()

    done = 0
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        for (chunk_id, _), result in zip(batch, embedder.encode([t for _, t in batch]), strict=True):
            conn.execute(
                "UPDATE chunk SET dense = %s, sparse = %s WHERE id = %s",
                (str(result.dense), json.dumps(result.sparse, ensure_ascii=False), chunk_id),
            )
            done += 1
    conn.commit()
    return done
```

- [ ] **Step 5: Прогнать тесты — должны пройти**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_embed.py -v`
Expected: PASS, `3 passed`

- [ ] **Step 6: Коммит**

```bash
git add src/taxa/index/embed.py tests/test_embed.py pyproject.toml
git commit -m "Добавь векторизацию чанков моделью BGE-M3"
```

---

### Task 17: Гибридный поиск с фильтром по дате

**Files:**
- Create: `src/taxa/retrieve/__init__.py`, `src/taxa/retrieve/search.py`, `tests/test_search.py`

**Interfaces:**
- Consumes: таблица `chunk` с векторами (Task 16); `Embedder` (Task 16); `normalize` (Task 4)
- Produces:
  - `taxa.retrieve.search.Hit` — датакласс `(chunk_id: int, path_he: str, text_he: str, valid_from: date, score: float)`
  - `taxa.retrieve.search.search(conn, query: str, *, as_of: date, embedder: Embedder, k: int = 10) -> list[Hit]`

Гибрид: косинусная близость `pgvector` и лексическое совпадение по триграммам, сведённые обратным ранговым слиянием. Фильтр `as_of` применяется в `WHERE`, а не постфильтрацией — иначе он вытесняет релевантное из выдачи.

- [ ] **Step 1: Написать падающий тест**

`tests/test_search.py`:

```python
import json
import os
from datetime import date
from pathlib import Path

import pytest

from taxa.config import load_settings
from taxa.db import apply_migrations, connect
from taxa.index.embed import DIMENSION, EmbeddingResult
from taxa.retrieve.search import search

pytestmark = pytest.mark.skipif(not os.getenv("TAXA_DATABASE_URL"), reason="БД недоступна")


class StubEmbedder:
    def __init__(self, vector: list[float]):
        self._vector = vector

    def encode(self, texts):
        return [EmbeddingResult(dense=self._vector, sparse={}) for _ in texts]


def _insert_chunk(conn, text, path, valid_from, valid_to, dense_value):
    version_id = conn.execute(
        "INSERT INTO source (slug, title_he, base_url) VALUES (%s, 'x', 'x') RETURNING id",
        (f"s{dense_value}{valid_from}",),
    ).fetchone()[0]
    document_id = conn.execute(
        "INSERT INTO document (source_id, kind, title_he, url, raw_sha256)"
        " VALUES (%s, 'law', 'חוק', %s, '0') RETURNING id",
        (version_id, f"https://x/{dense_value}/{valid_from}"),
    ).fetchone()[0]
    provision_id = conn.execute(
        "INSERT INTO provision (document_id, level, number_he, path_he, ordinal)"
        " VALUES (%s, 'section', '1', %s, 1) RETURNING id",
        (document_id, path),
    ).fetchone()[0]
    pv_id = conn.execute(
        "INSERT INTO provision_version (provision_id, text_he, valid_from, valid_to, source_ref)"
        " VALUES (%s, %s, %s, %s, 'ref') RETURNING id",
        (provision_id, text, valid_from, valid_to),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO chunk (version_id, text_he, path_he, valid_from, valid_to, dense, sparse)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (pv_id, text, path, valid_from, valid_to, str([dense_value] * DIMENSION), json.dumps({})),
    )


@pytest.fixture
def conn():
    with connect(load_settings()) as connection:
        apply_migrations(connection, Path("migrations"))
        connection.execute("TRUNCATE document, provision, provision_version, citation, chunk, source CASCADE")
        _insert_chunk(connection, "שיעור המס הוא 25 אחוזים", "ישן", date(2015, 1, 1), date(2020, 1, 1), 0.1)
        _insert_chunk(connection, "שיעור המס הוא 23 אחוזים", "חדש", date(2020, 1, 1), None, 0.1)
        connection.commit()
        yield connection


def test_as_of_selects_the_edition_in_force(conn):
    hits = search(conn, "שיעור המס", as_of=date(2018, 6, 1), embedder=StubEmbedder([0.1] * DIMENSION))
    assert [h.path_he for h in hits] == ["ישן"]


def test_as_of_today_selects_current_edition(conn):
    hits = search(conn, "שיעור המס", as_of=date(2026, 1, 1), embedder=StubEmbedder([0.1] * DIMENSION))
    assert [h.path_he for h in hits] == ["חדש"]


def test_k_limits_results(conn):
    hits = search(conn, "מס", as_of=date(2018, 6, 1), embedder=StubEmbedder([0.1] * DIMENSION), k=1)
    assert len(hits) == 1


def test_query_is_normalized_before_search(conn):
    hits = search(conn, "  שיעור   המס  ", as_of=date(2026, 1, 1), embedder=StubEmbedder([0.1] * DIMENSION))
    assert hits and hits[0].path_he == "חדש"
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_search.py -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'taxa.retrieve'`

- [ ] **Step 3: Реализовать**

`src/taxa/retrieve/__init__.py`: пустой файл.

`src/taxa/retrieve/search.py`:

```python
from dataclasses import dataclass
from datetime import date

import psycopg

from taxa.hebrew import normalize
from taxa.index.embed import Embedder

RRF_K = 60
CANDIDATE_MULTIPLIER = 5


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    path_he: str
    text_he: str
    valid_from: date
    score: float


_PERIOD_FILTER = "c.valid_from <= %(as_of)s AND (c.valid_to IS NULL OR c.valid_to > %(as_of)s)"

_DENSE_SQL = f"""
SELECT c.id, c.path_he, c.text_he, c.valid_from
FROM chunk c
WHERE {_PERIOD_FILTER} AND c.dense IS NOT NULL
ORDER BY c.dense <=> %(vector)s
LIMIT %(limit)s
"""

_LEXICAL_SQL = f"""
SELECT c.id, c.path_he, c.text_he, c.valid_from
FROM chunk c
WHERE {_PERIOD_FILTER}
ORDER BY similarity(c.text_he, %(query)s) DESC
LIMIT %(limit)s
"""


def search(
    conn: psycopg.Connection,
    query: str,
    *,
    as_of: date,
    embedder: Embedder,
    k: int = 10,
) -> list[Hit]:
    """Гибридный поиск по редакциям, действовавшим на дату `as_of`."""
    normalized = normalize(query)
    vector = embedder.encode([normalized])[0].dense
    limit = k * CANDIDATE_MULTIPLIER

    dense_rows = conn.execute(
        _DENSE_SQL, {"as_of": as_of, "vector": str(vector), "limit": limit}
    ).fetchall()
    lexical_rows = conn.execute(
        _LEXICAL_SQL, {"as_of": as_of, "query": normalized, "limit": limit}
    ).fetchall()

    scores: dict[int, float] = {}
    payload: dict[int, tuple] = {}
    for rows in (dense_rows, lexical_rows):
        for rank, row in enumerate(rows, start=1):
            scores[row[0]] = scores.get(row[0], 0.0) + 1.0 / (RRF_K + rank)
            payload[row[0]] = row

    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:k]
    return [
        Hit(
            chunk_id=chunk_id,
            path_he=payload[chunk_id][1],
            text_he=payload[chunk_id][2],
            valid_from=payload[chunk_id][3],
            score=score,
        )
        for chunk_id, score in ordered
    ]
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa uv run pytest tests/test_search.py -v`
Expected: PASS, `4 passed`

- [ ] **Step 5: Коммит**

```bash
git add src/taxa/retrieve/ tests/test_search.py
git commit -m "Добавь гибридный поиск с фильтром по дате действия"
```

---

### Task 18: Сквозной конвейер в CLI

**Files:**
- Modify: `src/taxa/cli.py`
- Create: `tests/test_cli.py`, `README.md`

**Interfaces:**
- Consumes: всё предыдущее
- Produces: команды `taxa ingest [--law НАЗВАНИЕ]` и `taxa search ЗАПРОС --as-of ГГГГ-ММ-ДД [-k N]`

- [ ] **Step 1: Написать падающий тест**

`tests/test_cli.py`:

```python
from click.testing import CliRunner

from taxa.cli import main


def test_help_lists_commands():
    result = CliRunner().invoke(main, ["--help"])
    assert result.exit_code == 0
    for command in ("ingest", "search", "sources"):
        assert command in result.output


def test_search_requires_as_of():
    result = CliRunner().invoke(main, ["search", "מס הכנסה"])
    assert result.exit_code != 0
    assert "as-of" in result.output


def test_ingest_help_mentions_law_option():
    result = CliRunner().invoke(main, ["ingest", "--help"])
    assert result.exit_code == 0
    assert "--law" in result.output
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `uv run pytest tests/test_cli.py -v`
Expected: FAIL — команд `ingest` и `search` нет

- [ ] **Step 3: Реализовать**

Добавить в `src/taxa/cli.py`:

```python
from datetime import date, datetime
from pathlib import Path

ENACTMENT_FALLBACK = date(1961, 1, 1)


@main.command()
@click.option("--law", "law_title", default=None, help="Название закона; по умолчанию — все.")
def ingest(law_title: str | None) -> None:
    """Скачивает, разбирает и индексирует законы."""
    from taxa.archive.store import Archive
    from taxa.config import load_settings
    from taxa.db import apply_migrations, connect
    from taxa.index.chunks import build_chunks
    from taxa.parse.wikitext import parse_law
    from taxa.sources.wikisource import WikisourceSource
    from taxa.structure.persist import CorpusError, store_law

    settings = load_settings()
    archive = Archive(settings.data_dir / "archive")
    source = WikisourceSource()

    with connect(settings) as conn:
        apply_migrations(conn, Path("migrations"))
        for doc in source.discover():
            if law_title and doc.title_he != law_title:
                continue
            data, origin = source.fetch(doc)
            digest = archive.put(data, origin)
            law = parse_law(data.decode("utf-8"))
            try:
                document_id = store_law(
                    conn, law, source_slug=source.slug, url=doc.url,
                    raw_sha256=digest, enacted=ENACTMENT_FALLBACK,
                )
            except CorpusError as exc:
                conn.rollback()
                click.echo(f"[ПРОПУСК] {doc.title_he}: {exc}", err=True)
                continue
            count = build_chunks(conn, document_id)
            click.echo(f"[OK] {doc.title_he}: чанков {count}, sha256 {digest[:12]}")


@main.command()
@click.argument("query")
@click.option("--as-of", "as_of", required=True, help="Дата в формате ГГГГ-ММ-ДД.")
@click.option("-k", "limit", default=10, show_default=True, help="Сколько результатов вернуть.")
def search(query: str, as_of: str, limit: int) -> None:
    """Ищет статьи, действовавшие на указанную дату."""
    from taxa.config import load_settings
    from taxa.db import connect
    from taxa.index.embed import BGEM3Embedder
    from taxa.retrieve.search import search as run_search

    when = datetime.strptime(as_of, "%Y-%m-%d").date()
    embedder = BGEM3Embedder()
    with connect(load_settings()) as conn:
        for hit in run_search(conn, query, as_of=when, embedder=embedder, k=limit):
            click.echo(f"{hit.score:.4f}  {hit.path_he}  (с {hit.valid_from})")
            click.echo(f"        {hit.text_he[:200]}")
```

- [ ] **Step 4: Прогнать тесты — должны пройти**

Run: `uv run pytest tests/test_cli.py -v`
Expected: PASS, `3 passed`

- [ ] **Step 5: Прогнать конвейер целиком**

Run:
```bash
docker compose up -d
export TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa
uv run taxa ingest --law "פקודת מס הכנסה"
uv run taxa search "ניכוי הוצאות" --as-of 2023-06-01 -k 5
```
Expected: `ingest` печатает `[OK] פקודת מס הכנסה: чанков 704` (577 нумерованных статей плюс 127 без номера); `search` выводит пять статей с путями, начинающимися с `פקודת מס הכנסה`.

- [ ] **Step 6: Написать README**

`README.md`:

````markdown
# Taxa

Корпус израильского налогового права и поиск по нему с учётом даты действия редакции.

**Это справочно-информационный инструмент.** Он не заменяет консультацию
представляющего налогового консультанта (יועץ מס מייצג) или бухгалтера (רואה חשבון).

## Запуск

```bash
docker compose up -d
export TAXA_DATABASE_URL=postgresql://taxa:taxa@localhost:5433/taxa
uv sync --all-extras
uv run taxa sources check
uv run taxa ingest
uv run taxa search "ניכוי הוצאות" --as-of 2023-06-01
```

## Документация

- Дизайн: `docs/superpowers/specs/2026-07-30-taxa-israeli-tax-corpus-design.md`
- План M0–M1: `docs/superpowers/plans/2026-07-30-taxa-m0-m1-corpus-and-search.md`
````

- [ ] **Step 7: Коммит**

```bash
git add src/taxa/cli.py tests/test_cli.py README.md
git commit -m "Добавь команды ingest и search, опиши запуск в README"
```

---

## Что остаётся за рамками этого плана

- **M2** — слой ответа с цитатами и Telegram-бот в закрытом доступе. Отдельный план пишется после того, как M1 сдан и качество поиска на живых запросах увидено.
- **M4** — исторические редакции статей из истории правок MediaWiki и точные даты вступления в силу из PDF Кнессета. Схема БД к этому готова: `provision_version` принимает строки задним числом, `valid_to` перестаёт быть `NULL`.
- Реранкер `BGE-reranker-v2-m3` — добавляется после того, как измерено качество слияния без него. Ставить реранкер до появления золотого набора значит настраивать вслепую.
