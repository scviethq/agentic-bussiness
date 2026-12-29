"""Bản chạy này là ai, và bộ máy của nó có đang chạy không."""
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


BEAT_SECONDS = 45  # worker ghi nhịp mỗi 10 giây


def engine_state(engine: sa.Engine, bundle_version: str) -> str:
    """ok: worker đúng phiên bản này còn sống và còn nối được Temporal."""
    try:
        with engine.connect() as c:
            alive = c.execute(sa.text("SELECT at > now() - make_interval(secs => :s) FROM runtime.worker_beat WHERE bundle_version = :v"),
                              {"s": BEAT_SECONDS, "v": bundle_version}).scalar_one_or_none()
    except sa.exc.ProgrammingError:  # vừa khôi phục bản sao lưu lấy từ trước khi có bộ máy
        return "down"
    return "ok" if alive else "down"
