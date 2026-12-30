from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode


class Settings(BaseSettings):
    """Đọc từ biến môi trường cùng tên viết hoa (DATABASE_URL, INSTANCE_ID, ...)."""

    database_url: str
    instance_id: str
    business_name: str
    bundle_version: str = "dev"
    deploy_id: str = ""  # mỗi lần triển khai một mã
    temporal_address: str = "localhost:7233"
    secrets_dir: str = "/secrets"  # volume riêng giữ khóa mã hóa, không vào bản sao lưu
    release_public_keys: Annotated[list[str], NoDecode] = []

    @field_validator("release_public_keys", mode="before")
    @classmethod
    def _split_keys(cls, v):
        if isinstance(v, str):
            return [k.strip() for k in v.split(",") if k.strip()]
        return v
