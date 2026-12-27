"""Bộ quét: thao tác kẹt quá lâu (starter lỗi, worker mất) thì gọi lại workflow."""
import logging

import sqlalchemy as sa
from sqlalchemy.orm import Session, sessionmaker

from control.models import Instance
from control.provisioning.starter import AlreadyRunning, ProvisionStarter

log = logging.getLogger(__name__)
STUCK_AFTER_SECONDS = 60


def run_once(session_factory: sessionmaker[Session], starter: ProvisionStarter) -> int:
    with session_factory() as s:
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
