from uuid import UUID

from sqlalchemy.orm import Session

from control.models import AuditEntry


def record(session: Session, actor: str, action: str, business_id: UUID | None, data: dict) -> None:
    """Thêm một dòng nhật ký vào transaction của session; người gọi tự commit."""
    session.add(AuditEntry(actor=actor, action=action, business_id=business_id, data=data))
