import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DATABASE_URL = "postgresql://taxa:taxa@127.0.0.1:5433/taxa"


@dataclass(frozen=True)
class Settings:
    database_url: str
    data_dir: Path


def load_settings(database_url: str | None = None) -> Settings:
    return Settings(
        database_url=database_url or os.getenv("TAXA_DATABASE_URL", DEFAULT_DATABASE_URL),
        data_dir=Path(os.getenv("TAXA_DATA_DIR", "data")),
    )
