"""Các bước cấp phát. Tham số chỉ là id; bí mật không bao giờ đi qua đây."""
from uuid import UUID

import httpx
import sqlalchemy as sa
from release_signing import key_id_of, sign
from sqlalchemy.orm import Session, sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError

from control import audit
from control.drivers.base import DeployDriver, DriverError, InstanceSpec
from control.models import Business, Deployment, Instance, Release
from control.ports import allocate_port
from control.settings import Settings

SYSTEM_ACTOR = "system:provisioning"


def project_name(slug: str, environment: str) -> str:
    return f"biz-{slug}-{environment}"


class ProvisionActivities:
    def __init__(self, session_factory: sessionmaker[Session], driver: DeployDriver, settings: Settings,
                 http: httpx.Client | None = None):
        self.session_factory = session_factory
        self.driver = driver
        self.settings = settings
        self.http = http or httpx.Client(timeout=10)

    def _load(self, session: Session, instance_id: str, *, lock: bool = False) -> tuple[Instance, Business]:
        try:
            iid = UUID(instance_id)
        except ValueError as e:
            raise ApplicationError(f"instance_id không hợp lệ: {instance_id}", non_retryable=True) from e
        inst = session.get(Instance, iid, with_for_update=lock)
        if inst is None:
            raise ApplicationError(f"Không có bản chạy {instance_id}", non_retryable=True)
        return inst, session.get(Business, inst.business_id)

    def _health(self, url: str) -> dict:
        r = self.http.get(f"{url}/api/health", timeout=5)
        r.raise_for_status()
        return r.json()

    @activity.defn
    def reserve_endpoint(self, instance_id: str) -> str:
        with self.session_factory() as s:
            inst, business = self._load(s, instance_id)
            project = project_name(business.slug, inst.environment)
            own_running = inst.port is not None and self.driver.holds_port(project, inst.port)
            port = allocate_port(s, inst.id, self.settings.port_range, own_running=own_running)
            inst.url = f"http://127.0.0.1:{port}"
            s.commit()
            return inst.url

    @activity.defn
    def create_instance(self, instance_id: str) -> None:
        with self.session_factory() as s:
            inst, business = self._load(s, instance_id)
            spec = InstanceSpec(
                project=project_name(business.slug, inst.environment),
                instance_id=str(inst.id),
                business_name=business.name,
                port=inst.port,
                bundle_version=inst.bundle_version,
                release_public_keys=tuple(self.settings.signing_public_keys),
            )
        try:
            self.driver.create(spec, beat=activity.heartbeat)
        except DriverError as e:
            raise ApplicationError(e.reason, type="DriverError") from e

    @activity.defn
    def wait_healthy(self, instance_id: str) -> None:
        with self.session_factory() as s:
            inst, _ = self._load(s, instance_id)
            url = inst.url
        health = self._health(url)
        if health.get("status") != "ok":
            raise RuntimeError(f"Bản chạy chưa sẵn sàng: {health.get('status')}")
        if health.get("instance_id") != instance_id:
            raise RuntimeError(f"Địa chỉ {url} trả về bản chạy {health.get('instance_id')}, không phải {instance_id}")

    @activity.defn
    def push_release(self, instance_id: str) -> int:
        with self.session_factory() as s:
            inst, _ = self._load(s, instance_id)
            dep = s.scalars(sa.select(Deployment).where(Deployment.instance_id == inst.id)
                            .order_by(Deployment.seq.desc()).limit(1).with_for_update()).one_or_none()
            if dep is None:
                raise ApplicationError("Chưa có lần gửi nào cho bản chạy này", non_retryable=True)
            release = s.get(Release, dep.release_id)
            readable = self._health(inst.url).get("blueprint_versions", [])
            if release.schema_version not in readable:
                raise ApplicationError(
                    f"Bản chạy chỉ đọc được phiên bản schema {', '.join(readable) or '(không rõ)'}, "
                    f"bản phát hành dùng {release.schema_version}",
                    non_retryable=True,
                )
            # Ký một lần rồi giữ nguyên; chỉ ký lại khi khóa đã ký không còn trong danh sách khóa đang tin.
            if dep.signature is None or dep.key_id not in {key_id_of(k) for k in self.settings.signing_public_keys}:
                signed = sign(dep.payload, self.settings.signing_private_key)
                dep.signature, dep.key_id = signed.signature, signed.key_id
                s.commit()
            body = {"payload": dep.payload, "signature": dep.signature, "key_id": dep.key_id}
            r = self.http.post(f"{inst.url}/internal/release", json=body, timeout=30)
            if 400 <= r.status_code < 500:
                dep.result = f"rejected {r.status_code}: {r.text[:400]}"
                s.commit()
                raise ApplicationError(f"Bản chạy từ chối bản phát hành ({r.status_code}): {r.text[:400]}",
                                       non_retryable=True)
            r.raise_for_status()
            version = r.json()["version"]
            dep.result = f"accepted v{version}"
            s.commit()
            return version

    @activity.defn
    def mark_status(self, instance_id: str, status: str, reason: str | None) -> None:
        with self.session_factory() as s:
            inst, business = self._load(s, instance_id, lock=True)
            inst.status, inst.status_reason = status, reason
            audit.record(s, SYSTEM_ACTOR, f"instance.{status}", business.id,
                         {"instance_id": instance_id, "reason": reason})
            s.commit()

    def all(self) -> list:
        return [self.reserve_endpoint, self.create_instance, self.wait_healthy, self.push_release, self.mark_status]
