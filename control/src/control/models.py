import uuid
from datetime import datetime

from sqlalchemy import CHAR, BigInteger, DateTime, ForeignKey, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Server(Base):
    __tablename__ = "server"
    __table_args__ = {"schema": "registry"}

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    driver: Mapped[str] = mapped_column(Text)
    country: Mapped[str] = mapped_column(CHAR(2))
    base_domain: Mapped[str | None] = mapped_column(Text)
    image_prefix: Mapped[str] = mapped_column(Text)
    coolify_url: Mapped[str | None] = mapped_column(Text)
    coolify_server_uuid: Mapped[str | None] = mapped_column(Text)
    coolify_project_uuid: Mapped[str | None] = mapped_column(Text)
    coolify_environment: Mapped[str | None] = mapped_column(Text)
    proxy_network: Mapped[str | None] = mapped_column(Text)
    proxy_entrypoint: Mapped[str | None] = mapped_column(Text)
    proxy_cert_resolver: Mapped[str | None] = mapped_column(Text)
    # Từ đây chỉ dùng cho driver "site": server của khách, có trạm tự gọi về Studio.
    address: Mapped[str | None] = mapped_column(Text)  # địa chỉ trang, người của khách mở trong mạng của họ
    join_hash: Mapped[str | None] = mapped_column(Text)
    join_expires_at: Mapped[datetime | None]
    token_hash: Mapped[str | None] = mapped_column(Text)
    seen_at: Mapped[datetime | None]
    agent: Mapped[dict] = mapped_column(JSONB, default=dict)


class Errand(Base):
    """Một việc đã ký, chờ trạm trên server của khách tới lấy. Worker đọc kết quả xong là xóa."""
    __tablename__ = "errand"
    __table_args__ = {"schema": "registry"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    server_key: Mapped[str] = mapped_column(ForeignKey("registry.server.key"))
    signed: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    taken_at: Mapped[datetime | None]
    beat_at: Mapped[datetime | None]
    done_at: Mapped[datetime | None]
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class Business(Base):
    __tablename__ = "business"
    __table_args__ = {"schema": "registry"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    admin_email: Mapped[str | None] = mapped_column(Text)
    release_version: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Instance(Base):
    __tablename__ = "instance"
    __table_args__ = {"schema": "registry"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registry.business.id"))
    environment: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    status_reason: Mapped[str | None] = mapped_column(Text)
    server_key: Mapped[str] = mapped_column(ForeignKey("registry.server.key"))
    operation: Mapped[str | None] = mapped_column(Text)
    operation_args: Mapped[dict] = mapped_column(JSONB, default=dict)
    port: Mapped[int | None] = mapped_column(unique=True)
    url: Mapped[str | None] = mapped_column(Text)
    bundle_version: Mapped[str] = mapped_column(Text)
    removed_at: Mapped[datetime | None]
    purged_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Watch(Base):
    """Lần hỏi thăm gần nhất của một bản chạy. Worker ghi, trang Vận hành đọc."""
    __tablename__ = "watch"
    __table_args__ = {"schema": "registry"}

    instance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registry.instance.id"), primary_key=True)
    asked_at: Mapped[datetime]
    misses: Mapped[int] = mapped_column(default=0)
    partial: Mapped[bool] = mapped_column(default=False)
    problems: Mapped[list] = mapped_column(JSONB, default=list)
    backup_asked_at: Mapped[datetime | None]
    backup_at: Mapped[datetime | None]
    told: Mapped[list] = mapped_column(JSONB, default=list)


class Draft(Base):
    __tablename__ = "draft"
    __table_args__ = {"schema": "design"}

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registry.business.id"), primary_key=True)
    doc: Mapped[dict] = mapped_column(JSONB)
    schema_version: Mapped[str] = mapped_column(Text)
    revision: Mapped[int]
    template_key: Mapped[str | None] = mapped_column(Text)
    template_version: Mapped[str | None] = mapped_column(Text)
    removed: Mapped[list] = mapped_column(JSONB, default=list)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Release(Base):
    __tablename__ = "release"
    __table_args__ = {"schema": "design"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registry.business.id"))
    version: Mapped[int]
    doc: Mapped[dict] = mapped_column(JSONB)
    schema_version: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(Text)
    draft_revision: Mapped[int]
    template_key: Mapped[str | None] = mapped_column(Text)
    template_version: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Deployment(Base):
    __tablename__ = "deployment"
    __table_args__ = {"schema": "design"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    instance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registry.instance.id"))
    release_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("design.release.id"))
    seq: Mapped[int]
    payload: Mapped[dict] = mapped_column(JSONB)
    signature: Mapped[str | None] = mapped_column(Text)
    key_id: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)  # chỉ ghi khi dùng lại một bản cũ
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Assist(Base):
    """Một câu hỏi với trợ lý thiết kế, và đề xuất của nó nếu có."""
    __tablename__ = "assist"
    __table_args__ = {"schema": "design"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registry.business.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.user.id"))
    asked_at: Mapped[datetime] = mapped_column(server_default=func.now())
    question: Mapped[str] = mapped_column(Text)
    revision: Mapped[int]  # bản nháp lúc trợ lý đọc; đã đổi thì đề xuất phải làm lại
    status: Mapped[str] = mapped_column(Text, default="running")
    steps: Mapped[list] = mapped_column(JSONB, default=list)
    said: Mapped[str | None] = mapped_column(Text)
    proposal: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    model: Mapped[str | None] = mapped_column(Text)
    cost_vnd: Mapped[float] = mapped_column(Numeric(14, 2, asdecimal=False), default=0)
    decided: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None]


class User(Base):
    __tablename__ = "user"
    __table_args__ = {"schema": "identity"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(default=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    is_admin: Mapped[bool] = mapped_column(default=False)
    totp_sealed: Mapped[str | None] = mapped_column(Text)  # mã hóa bằng STUDIO_SECRET_KEY; trống là chưa cài bước hai
    totp_step: Mapped[int | None] = mapped_column(BigInteger)  # mã đã dùng gần nhất, không nhận lại
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class LoginSession(Base):
    __tablename__ = "session"
    __table_args__ = {"schema": "identity"}

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.user.id"))
    created_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    complete: Mapped[bool] = mapped_column(default=True)  # false: đúng mật khẩu rồi, còn thiếu bước hai


class PasswordLink(Base):
    __tablename__ = "password_link"
    __table_args__ = {"schema": "identity"}

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.user.id"))
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class BusinessMember(Base):
    __tablename__ = "business_member"
    __table_args__ = {"schema": "identity"}

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity.user.id"), primary_key=True)
    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("registry.business.id"), primary_key=True)
    can_edit: Mapped[bool] = mapped_column(default=False)
    can_publish: Mapped[bool] = mapped_column(default=False)
    can_operate: Mapped[bool] = mapped_column(default=False)


class AuditEntry(Base):
    __tablename__ = "entry"
    __table_args__ = {"schema": "audit"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    actor: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    business_id: Mapped[uuid.UUID | None]
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
