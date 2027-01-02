"""Những gì trạm nhớ về server này, ở file site.json: địa chỉ Studio, khóa của trạm, khóa ký được tin."""
import json
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from site_agent.driver import write

# Khóa của trạm đi trên đường này, nên phải là https. Hai tên còn lại là chính máy này, để chạy thử.
STUDIO = re.compile(r"https://[a-z0-9.-]+(:\d+)?|http://(localhost|host\.docker\.internal)(:\d+)?")


@dataclass(frozen=True)
class Site:
    studio: str
    server: str
    token: str
    address: str
    image_prefix: str
    release_public_keys: tuple[str, ...]
    recovery_recipient: str  # khóa công khai; khóa khôi phục chỉ khách giữ
    network: str = "agentic-front"

    @classmethod
    def load(cls, folder: Path) -> "Site":
        raw = json.loads((folder / "site.json").read_text(encoding="utf-8"))
        return cls(**{**raw, "release_public_keys": tuple(raw["release_public_keys"])})

    def save(self, folder: Path) -> None:
        write(folder / "site.json", json.dumps(asdict(self), ensure_ascii=False, indent=1))

    def trusting(self, keys: tuple[str, ...]) -> "Site":
        return replace(self, release_public_keys=keys)
