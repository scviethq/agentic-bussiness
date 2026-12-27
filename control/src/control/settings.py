from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode


class Settings(BaseSettings):
    """Đọc từ biến môi trường cùng tên viết hoa. Khóa công khai cách nhau bằng dấu phẩy."""

    database_url: str
    temporal_address: str = "localhost:7233"
    control_admin_token: str
    bootstrap_admin_email: str
    signing_private_key: str
    signing_public_keys: Annotated[list[str], NoDecode]
    default_server: str = "local"
    bundle_dir: Path = Path("bundle")
    runtime_dir: Path = Path(".runtime/instances")
    port_range: tuple[int, int] = (20000, 20999)
    bundle_version: str = "0.1.0"
    keep_removed_days: int = 30

    @field_validator("control_admin_token")
    @classmethod
    def _token_required(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("CONTROL_ADMIN_TOKEN không được để trống")
        return v

    @field_validator("signing_public_keys", mode="before")
    @classmethod
    def _split_keys(cls, v):
        if isinstance(v, str):
            return [k.strip() for k in v.split(",") if k.strip()]
        return v
