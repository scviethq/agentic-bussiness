"""Các bước cấp phát. Tham số chỉ là id; bí mật không bao giờ đi qua đây."""
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import sqlalchemy as sa
from fastapi import HTTPException
from release_signing import key_id_of, sign
from sqlalchemy.orm import Session, sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError

from control import audit
from control.drivers.site import Desk, SiteTransport
from deploy_driver.base import DeployDriver, DriverError, InstanceSpec
from control.models import Business, Deployment, Instance, Release, Server
from control.operations import begin_operation
from control.ports import allocate_port
from control.settings import Settings
from deploy_driver.versions import is_newer

SYSTEM_ACTOR = "system:provisioning"
ENGINE_WAIT = timedelta(minutes=2)  # trang đã trả lời mà bộ máy vẫn chưa lên: thôi chờ để còn lùi bản
ASK_SECONDS = 52  # chạy thử lâu nhất: bản chạy tự bỏ cuộc sau 45 giây; nginx của Studio cắt ở 60 giây
CHANGEABLE = {"bundle_version", "removed_at", "purged_at"}


def project_name(slug: str, environment: str) -> str:
    return f"biz-{slug}-{environment}"


class EngineDown(RuntimeError):
    """Trang của bản chạy trả lời, nhưng Temporal hoặc worker chưa làm việc."""


@contextmanager
def driver_errors():
    try:
        yield
    except DriverError as e:
        raise ApplicationError(e.reason, type=type(e).__name__) from e


def _said(r: httpx.Response) -> str:
    """Câu trả lời của bản chạy, viết cho người đọc."""
    try:
        detail = r.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return f"Bản chạy trả lời mã {r.status_code}"
    if not isinstance(detail, dict):
        return str(detail)[:400]
    found = [f"{f['code']} {f['message']}" for f in detail.get("findings", [])]
    more = f" ({'; '.join(found[:3])}{'; …' if len(found) > 3 else ''})" if found else ""
    return f"{detail.get('message', '')}{more}"[:400]


class ProvisionActivities:
    def __init__(self, session_factory: sessionmaker[Session], driver_for: Callable[[Server], DeployDriver], settings: Settings,
                 http: httpx.Client | None = None):
        self.session_factory = session_factory
        self.driver_for = driver_for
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

    def _driver(self, session: Session, inst: Instance) -> tuple[DeployDriver, Server]:
        server = session.get(Server, inst.server_key)
        with driver_errors():
            return self.driver_for(server), server

    def _client(self, session: Session, inst: Instance) -> httpx.Client:
        """Đường gọi tới bản chạy. Server của khách không cho gọi vào, nên đi nhờ trạm trên đó."""
        server = session.get(Server, inst.server_key)
        if server.driver != "site":
            return self.http
        return httpx.Client(transport=SiteTransport(Desk(self.session_factory, server.key, self.settings.signing_private_key)))

    def _health(self, http: httpx.Client, url: str) -> dict:
        r = http.get(f"{url}/api/health", timeout=5)
        r.raise_for_status()
        return r.json()

    @activity.defn
    def load_operation(self, instance_id: str, operation: str) -> dict | None:
        """Trạng thái lúc bắt đầu. None: thao tác này đã xong từ trước, workflow không được làm gì nữa."""
        with self.session_factory() as s:
            inst, _ = self._load(s, instance_id)
            if inst.operation != operation:
                return None
            return {"status": inst.status, "bundle_version": inst.bundle_version, "args": inst.operation_args}

    @activity.defn
    def reserve_endpoint(self, instance_id: str) -> str:
        with self.session_factory() as s:
            inst, business = self._load(s, instance_id)
            project = project_name(business.slug, inst.environment)
            driver, server = self._driver(s, inst)
            if server.driver == "site":
                inst.url = server.address
                s.commit()
                return inst.url
            if server.driver == "coolify":
                name = business.slug if inst.environment == "live" else f"{business.slug}-{inst.environment}"
                inst.url = f"https://{name}.{server.base_domain}"
                s.commit()
                return inst.url
            own_running = inst.port is not None and driver.holds_port(project, inst.port)
            port = allocate_port(s, inst.id, self.settings.port_range, own_running=own_running)
            inst.url = f"http://127.0.0.1:{port}"
            s.commit()
            return inst.url

    @activity.defn
    def create_instance(self, instance_id: str, bundle_version: str | None = None) -> None:
        """bundle_version: dùng khi nâng cấp và lùi bản; để trống là phiên bản đang ghi trong sổ."""
        with self.session_factory() as s:
            inst, business = self._load(s, instance_id)
            driver, server = self._driver(s, inst)
            spec = InstanceSpec(
                project=project_name(business.slug, inst.environment),
                instance_id=str(inst.id),
                business_name=business.name,
                port=inst.port,
                bundle_version=bundle_version or inst.bundle_version,
                release_public_keys=tuple(self.settings.signing_public_keys),
                image_prefix=server.image_prefix,
                url=inst.url,
            )
        with driver_errors():
            driver.create(spec, beat=activity.heartbeat)

    def _target(self, instance_id: str) -> tuple[DeployDriver, str]:
        with self.session_factory() as s:
            inst, business = self._load(s, instance_id)
            return self._driver(s, inst)[0], project_name(business.slug, inst.environment)

    @activity.defn
    def backup_instance(self, instance_id: str, label: str, keep: str | None = None) -> str:
        driver, project = self._target(instance_id)
        with driver_errors():
            return driver.backup(project, label, beat=activity.heartbeat, keep=keep)

    @activity.defn
    def restore_instance(self, instance_id: str, name: str) -> None:
        driver, project = self._target(instance_id)
        with driver_errors():
            driver.restore(project, name, beat=activity.heartbeat)

    @activity.defn
    def list_backups(self, instance_id: str) -> list[dict]:
        driver, project = self._target(instance_id)
        with driver_errors():
            return [asdict(b) for b in driver.list_backups(project)]

    @activity.defn
    def stop_instance(self, instance_id: str) -> None:
        driver, project = self._target(instance_id)
        with driver_errors():
            driver.stop(project, beat=activity.heartbeat)

    @activity.defn
    def destroy_instance(self, instance_id: str, remove_data: bool) -> None:
        driver, project = self._target(instance_id)
        with driver_errors():
            driver.destroy(project, remove_data=remove_data, beat=activity.heartbeat)

    @activity.defn
    def wait_healthy(self, instance_id: str) -> None:
        with self.session_factory() as s:
            inst, _ = self._load(s, instance_id)
            http, url = self._client(s, inst), inst.url
        self._check_health(http, url, instance_id)

    def _check_health(self, http: httpx.Client, url: str, instance_id: str) -> dict:
        health = self._health(http, url)
        if health.get("status") != "ok":
            raise RuntimeError(f"Bản chạy chưa sẵn sàng: {health.get('status')}")
        if health.get("instance_id") != instance_id:
            raise RuntimeError(f"Địa chỉ {url} trả về bản chạy {health.get('instance_id')}, không phải {instance_id}")
        if health.get("engine", "ok") != "ok":  # bản 0.3.0 trở về trước chưa có bộ máy nên không có trường này
            raise EngineDown("Bộ máy chạy luồng của bản chạy chưa lên")
        return health

    @staticmethod
    def _check_readable(release: Release, readable: list[str]) -> None:
        if release.schema_version not in readable:
            raise ApplicationError(
                f"Bản chạy chỉ đọc được phiên bản schema {', '.join(readable) or '(không rõ)'}, "
                f"bản phát hành dùng {release.schema_version}",
                non_retryable=True,
            )

    @staticmethod
    def _last_deployment(session: Session, inst: Instance, *, lock: bool = False) -> Deployment:
        """Lần gửi mới nhất mà bản chạy chưa từ chối. Gửi lại bản đã bị từ chối thì chỉ bị từ chối lần nữa."""
        rejected = sa.func.coalesce(Deployment.result, "").startswith("rejected")
        query = sa.select(Deployment).where(Deployment.instance_id == inst.id, ~rejected).order_by(Deployment.seq.desc()).limit(1)
        dep = session.scalars(query.with_for_update() if lock else query).one_or_none()
        if dep is None:
            raise ApplicationError("Bản chạy chưa nhận bản phát hành nào. Hãy sửa bản thiết kế rồi phát hành lại", non_retryable=True)
        return dep

    @activity.defn
    def wait_version(self, instance_id: str, bundle_version: str, rolled_back: bool = False) -> None:
        """Bản chạy trả lời, đúng phiên bản phần mềm này, và đọc được bản phát hành đang dùng.

        rolled_back: vừa lùi về, CSDL được phép mới hơn phần mềm. Lúc nâng lên thì không: phần mềm không biết CSDL đang ở
        đâu sẽ bỏ qua luôn migration của chính nó.
        """
        with self.session_factory() as s:
            inst, _ = self._load(s, instance_id)
            http, url = self._client(s, inst), inst.url
            release = s.get(Release, self._last_deployment(s, inst).release_id)
        try:
            health = self._check_health(http, url, instance_id)
        except EngineDown as e:
            if activity.in_activity():
                info = activity.info()
                if info.started_time - info.scheduled_time > ENGINE_WAIT:
                    raise ApplicationError(str(e), non_retryable=True) from e
            raise
        if health.get("bundle_version") != bundle_version:
            raise RuntimeError(f"Bản chạy đang ở phiên bản {health.get('bundle_version')}, chưa phải {bundle_version}")
        self._check_readable(release, health.get("blueprint_versions", []))
        if not rolled_back and not health.get("database_known", True):
            raise ApplicationError(f"CSDL đã qua một migration mà phiên bản {bundle_version} không có. "
                                   "Migration đã đóng gói thì không được sửa hay bỏ", non_retryable=True)

    @activity.defn
    def instance_state(self, instance_id: str) -> str:
        driver, project = self._target(instance_id)
        with driver_errors():
            return driver.status(project)

    @activity.defn
    def check_running(self, instance_id: str) -> None:
        """Mọi dịch vụ đều chạy và trang trả lời đúng. Dịch vụ sao lưu chết mà trang còn mở được vẫn là hỏng."""
        try:
            state = self.instance_state(instance_id)
        except ApplicationError as e:
            if not isinstance(e.__cause__, DriverError):
                raise
            state = "running"  # không hỏi được server thì chỉ còn trang của bản chạy để dựa vào
        if state != "running":
            raise RuntimeError(f"Bản chạy đang ở trạng thái {state}")
        self.wait_healthy(instance_id)

    @activity.defn
    def mark(self, instance_id: str, operation: str, args: dict) -> None:
        """Ghi lại một bước đã làm xong, để workflow chạy lại từ đầu thì không làm bước đó lần nữa."""
        with self.session_factory() as s:
            inst, _ = self._load(s, instance_id, lock=True)
            if inst.operation == operation:
                inst.operation_args = {**inst.operation_args, **args}
                s.commit()

    @activity.defn
    def push_release(self, instance_id: str) -> int:
        with self.session_factory() as s:
            inst, _ = self._load(s, instance_id)
            dep = self._last_deployment(s, inst, lock=True)
            http = self._client(s, inst)
            readable = self._health(http, inst.url).get("blueprint_versions", [])
            try:
                self._check_readable(s.get(Release, dep.release_id), readable)
            except ApplicationError as e:
                if readable and dep.result is None:  # lần Chạy lại, Khôi phục tới không được vấp lại ở bản này
                    dep.result = f"rejected: {e.message}"
                    s.commit()
                raise
            # Ký một lần rồi giữ nguyên; chỉ ký lại khi khóa đã ký không còn trong danh sách khóa đang tin.
            if dep.signature is None or dep.key_id not in {key_id_of(k) for k in self.settings.signing_public_keys}:
                signed = sign(dep.payload, self.settings.signing_private_key)
                dep.signature, dep.key_id = signed.signature, signed.key_id
                s.commit()
            body = {"payload": dep.payload, "signature": dep.signature, "key_id": dep.key_id}
            r = http.post(f"{inst.url}/internal/release", json=body, timeout=30)
            if r.status_code == 401:  # không phải lỗi của bản thiết kế, nên không ghi là bị từ chối
                raise ApplicationError("Bản chạy chưa biết khóa ký đang dùng. Hãy bấm Tạm dừng rồi Chạy lại để nó nhận "
                                       "khóa mới", non_retryable=True)
            if 400 <= r.status_code < 500:
                if not (dep.result or "").startswith("accepted"):
                    dep.result = f"rejected {r.status_code}: {r.text[:400]}"
                s.commit()
                old = is_newer(self.settings.bundle_version, inst.bundle_version)  # Studio có thể dùng thứ mà bản chạy cũ chưa biết
                hint = f". Bản chạy đang ở phiên bản {inst.bundle_version}, hãy bấm Nâng cấp rồi phát hành lại" if old else ""
                raise ApplicationError(f"Bản chạy từ chối: {_said(r)}{hint}", non_retryable=True)
            r.raise_for_status()
            version = r.json()["version"]
            dep.result = f"accepted v{version}"
            s.commit()
            return version

    @activity.defn
    def ask_instance(self, instance_id: str, command: str, args: dict) -> dict:
        """Ký một lệnh và chờ bản chạy làm xong. Mỗi lần gọi là một chữ ký mới, tức một lần làm mới, nên không tự gọi lại."""
        with self.session_factory() as s:
            inst, _ = self._load(s, instance_id)
            http, url = self._client(s, inst), inst.url
        payload = {"command": command, "instance_id": instance_id, "issued_at": datetime.now(UTC).isoformat(),
                   "args": args}
        try:
            r = http.post(f"{url}/internal/command", json=sign(payload, self.settings.signing_private_key).model_dump(),
                               timeout=ASK_SECONDS)
        except httpx.HTTPError:
            return {"status": 503, "problem": "Không gọi được bản chạy, hoặc nó trả lời quá lâu", "body": None}
        if r.status_code != 200:
            return {"status": r.status_code, "problem": _said(r), "body": None}
        return {"status": 200, "problem": None, "body": r.json()}

    @activity.defn
    def begin_upgrade(self, slug: str, target: str) -> str | None:
        """Nhận một bản chạy cho đợt nâng cấp cả nhóm, trả id. None: bản này không còn nâng được, bỏ qua."""
        with self.session_factory() as s:
            inst = s.scalars(sa.select(Instance).join(Business).where(Business.slug == slug,
                                                                      Instance.environment == "live")).one_or_none()
            if inst is None:
                return None
            if inst.operation == "upgrade" and inst.operation_args == {"target": target}:
                return str(inst.id)
            try:
                begin_operation(s, inst, "upgrade", allowed={"running"}, args={"target": target})
            except HTTPException:
                return None
            if not is_newer(target, inst.bundle_version):
                return None
            s.commit()
            return str(inst.id)

    @activity.defn
    def note(self, action: str, data: dict, instance_id: str | None = None) -> None:
        with self.session_factory() as s:
            business_id = self._load(s, instance_id)[1].id if instance_id else None
            audit.record(s, SYSTEM_ACTOR, action, business_id, data)
            s.commit()

    @activity.defn
    def finish_operation(self, instance_id: str, operation: str, status: str, reason: str | None,
                         changes: dict) -> None:
        """Ghi kết quả và nhả bản chạy, trong một transaction. Gọi lại sau khi đã xong thì không làm gì."""
        if unknown := changes.keys() - CHANGEABLE:
            raise ApplicationError(f"Cột không đổi được: {', '.join(sorted(unknown))}", non_retryable=True)
        with self.session_factory() as s:
            inst, business = self._load(s, instance_id, lock=True)
            if inst.operation != operation:
                return
            inst.status, inst.status_reason = status, reason
            inst.operation, inst.operation_args = None, {}
            for column, value in changes.items():
                is_time = column.endswith("_at") and value is not None
                setattr(inst, column, datetime.fromisoformat(value) if is_time else value)
            audit.record(s, SYSTEM_ACTOR, f"instance.{status}", business.id,
                         {"instance_id": instance_id, "operation": operation, "reason": reason, "changes": changes})
            s.commit()

    def all(self) -> list:
        return [self.load_operation, self.reserve_endpoint, self.create_instance, self.wait_healthy, self.push_release,
                self.backup_instance, self.stop_instance, self.destroy_instance, self.wait_version, self.begin_upgrade, self.note,
                self.restore_instance, self.list_backups, self.instance_state, self.check_running, self.mark,
                self.finish_operation, self.ask_instance]
