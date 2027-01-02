import re
from pathlib import Path
from typing import Annotated

from login import Box
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode


class Settings(BaseSettings):
    """Đọc từ biến môi trường cùng tên viết hoa. Khóa công khai cách nhau bằng dấu phẩy."""

    database_url: str
    temporal_address: str = "localhost:7233"
    studio_origin: str = "http://localhost:5173"
    studio_secret_key: str = ""  # khóa AES để giữ xác thực hai bước; trống là chưa bật bước hai
    signing_private_key: str = ""
    signing_public_keys: Annotated[list[str], NoDecode] = []
    default_server: str = "local"
    bundle_dir: Path = Path("bundle")
    runtime_dir: Path = Path(".runtime/instances")
    port_range: tuple[int, int] = (20000, 20999)
    bundle_version: str = "0.1.0"
    keep_removed_days: int = 30
    watch_every_seconds: float = 300  # bao lâu hỏi thăm mọi bản chạy một lần
    alert_webhook_url: str = ""  # nơi nhận tin khi một doanh nghiệp có vấn đề; trống là chỉ hiện ở trang Vận hành
    ai_url: str = ""  # cổng AI của Studio; trống là Studio này không có trợ lý thiết kế
    assist_max_steps: int = 16  # số lần hỏi model cho một câu
    assist_max_cost_vnd: int = 20_000  # cho một câu
    assist_month_vnd: int = 1_000_000  # cho cả Studio trong một tháng

    @field_validator("studio_origin")
    @classmethod
    def _origin(cls, v: str) -> str:
        """So nguyên văn với header Origin của trình duyệt, nên không được có dấu gạch cuối hay chữ hoa."""
        if not re.fullmatch(r"(https://[a-z0-9]([a-z0-9.-]*[a-z0-9])?|http://(localhost|127\.0\.0\.1))(:\d{1,5})?", v):
            raise ValueError("STUDIO_ORIGIN phải có dạng https://tên-miền, không có dấu / ở cuối; "
                             "http chỉ dùng được với localhost")
        return v

    @field_validator("studio_secret_key")
    @classmethod
    def _secret_key(cls, v: str) -> str:
        if v:
            Box(v)  # khóa sai thì hỏng ngay lúc khởi động, không đợi tới lúc có người đăng nhập
        return v

    @field_validator("alert_webhook_url")
    @classmethod
    def _webhook(cls, v: str) -> str:
        if v and not v.startswith("https://"):
            raise ValueError("ALERT_WEBHOOK_URL phải bắt đầu bằng https://")
        return v

    @field_validator("signing_public_keys", mode="before")
    @classmethod
    def _split_keys(cls, v):
        if isinstance(v, str):
            return [k.strip() for k in v.split(",") if k.strip()]
        return v

    def require_signing_keys(self) -> None:
        """Chỉ worker gọi. api không ký gì nên chạy được mà không cầm khóa."""
        if not self.signing_private_key or not self.signing_public_keys:
            raise ValueError("Worker cần SIGNING_PRIVATE_KEY và SIGNING_PUBLIC_KEYS")
