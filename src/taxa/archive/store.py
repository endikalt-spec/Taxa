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
