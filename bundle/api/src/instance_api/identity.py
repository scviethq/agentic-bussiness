import sqlalchemy as sa

from instance_api.settings import Settings


class IdentityMismatch(RuntimeError):
    """Database này thuộc về một bản chạy khác."""


def ensure_identity(engine: sa.Engine, settings: Settings) -> None:
    with engine.begin() as c:
        c.execute(
            sa.text(
                "INSERT INTO registry.instance_identity (id, business_name) "
                "VALUES (:id, :name) ON CONFLICT DO NOTHING"
            ),
            {"id": settings.instance_id, "name": settings.business_name},
        )
        stored = c.execute(sa.text("SELECT id FROM registry.instance_identity")).scalars().all()
    if stored != [settings.instance_id]:
        raise IdentityMismatch(
            f"Database thuộc bản chạy {stored}, không phải {settings.instance_id}; từ chối khởi động"
        )
