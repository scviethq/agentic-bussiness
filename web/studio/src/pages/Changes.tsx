import type { Change } from "../api";

const KIND: Record<Change["kind"], string> = { added: "Thêm", changed: "Sửa", removed: "Bỏ" };
const SECTION: Record<string, string> = {
  business: "thông tin doanh nghiệp", org_units: "đơn vị", systems: "phần mềm nguồn", module_instances: "phân hệ",
  roles: "vai trò", data_objects: "bảng dữ liệu", params: "tham số", param_checks: "điều kiện của tham số", rules: "quy tắc",
  workflows: "luồng", agents: "agent", ai: "cấu hình AI", views: "màn hình", tests: "kịch bản mẫu",
};

export function changeText(c: Change): string {
  const what = `${KIND[c.kind]} ${SECTION[c.section] ?? c.section}`;
  return c.name ? `${what}: ${c.name}` : what;
}

/** Từng chỗ đổi, trước và sau. Nhiều quá thì gập lại. */
export function Details({ change: c }: { change: Change }) {
  if (!c.details.length) return null;
  const fresh = c.kind === "added";
  const list = (
    <ul className="bullets small-list">
      {c.details.map((d, i) => <li key={i}>{d.where}{d.where && ": "}{fresh ? d.after : d.before === null ? <>thêm {d.after}</> : d.after === null ? <>bỏ {d.before}</> : <>{d.before} → <b>{d.after}</b></>}</li>)}
      {c.more > 0 && <li className="muted">và {c.more} chỗ nữa</li>}
    </ul>
  );
  return c.details.length > 4 ? <details><summary>{fresh ? "Xem nội dung" : `${c.details.length + c.more} chỗ đổi`}</summary>{list}</details> : list;
}
