"""Bộ quét: thao tác kẹt quá lâu (starter lỗi, worker mất) thì gọi lại workflow."""
import logging

import sqlalchemy as sa
from sqlalchemy.orm import Session, sessionmaker

from control.models import Errand, Instance
from control.provisioning.starter import AlreadyRunning, ProvisionStarter

log = logging.getLogger(__name__)
STUCK_AFTER_SECONDS = 60


def run_once(session_factory: sessionmaker[Session], starter: ProvisionStarter) -> int:
    with session_factory.begin() as s:
        # Worker tự xóa việc nó đã chờ; còn lại là của worker bị tắt giữa chừng.
        s.execute(sa.delete(Errand).where(Errand.created_at < sa.func.now() - sa.text("interval '1 day'")))
        stuck = s.execute(sa.select(Instance.id, Instance.operation).where(
            Instance.operation.is_not(None),
            Instance.updated_at < sa.func.now() - sa.text(f"interval '{STUCK_AFTER_SECONDS} seconds'"),
        )).all()
    restarted = 0
    for iid, operation in stuck:
        try:
            starter.start(str(iid), operation)
            restarted += 1
        except AlreadyRunning:
            pass
        except Exception:
            log.warning("Bộ quét không gọi lại được thao tác %s cho %s", operation, iid, exc_info=True)
    return restarted
