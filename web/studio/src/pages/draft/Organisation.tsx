import { useState } from "react";
import type { Catalog, OrgUnit, Profile } from "../../api";
import { Checks, Form, Pick, Text } from "./Form";
import { filled, newKey, type Draft } from "./useDraft";

const KIND: Record<OrgUnit["kind"], string> = { group: "Nhóm công ty", company: "Công ty (pháp nhân)", branch: "Chi nhánh", department: "Phòng ban, xưởng, kho" };
const STRUCTURE: [string, string][] = [
  ["small_company", "Một công ty, không chia phòng ban"], ["single_company", "Một công ty, nhiều phòng ban hoặc chi nhánh"], ["multi_company", "Nhiều công ty trong một nhóm"],
];
export const DAYS: [string, string][] = [["mon", "Thứ Hai"], ["tue", "Thứ Ba"], ["wed", "Thứ Tư"], ["thu", "Thứ Năm"], ["fri", "Thứ Sáu"], ["sat", "Thứ Bảy"], ["sun", "Chủ nhật"]];

type Units = Record<string, OrgUnit>;
type Open = { id: string } | { under: string } | "profile" | null;

const childrenOf = (units: Units, id: string | null) => Object.entries(units).filter(([, u]) => u.parent_id === id)
  .sort(([, a], [, b]) => (a.order ?? 0) - (b.order ?? 0) || a.name.localeCompare(b.name, "vi"));

/** Đơn vị này và mọi đơn vị bên dưới. */
function below(units: Units, id: string, seen = new Set<string>()): Set<string> {
  if (seen.has(id)) return seen; // file tải lên có thể khai cây thành vòng
  seen.add(id);
  for (const [child] of childrenOf(units, id)) below(units, child, seen);
  return seen;
}

export function Organisation({ draft, catalog }: { draft: Draft; catalog: Catalog }) {
  const [open, setOpen] = useState<Open>(null);
  const { business: b, org_units: units } = draft.doc;
  const close = () => setOpen(null);
  const root = Object.keys(units).find((id) => units[id].parent_id === null);
  const reached = root ? below(units, root) : new Set<string>();
  const lost = Object.keys(units).filter((id) => !reached.has(id));
  const types = b.business_types.map((k) => catalog.business_types.find((t) => t.key === k)?.label ?? k).join(", ");
  const row = (id: string) => (
    <div className="row unit">
      <span className="grow"><b>{units[id].name}</b> <span className="muted small">{KIND[units[id].kind]}{units[id].tax_code && `, mã số thuế ${units[id].tax_code}`}</span></span>
      <button className="link" aria-label={`Sửa ${units[id].name}`} onClick={() => setOpen({ id })}>Sửa</button>
      <button className="link" aria-label={`Thêm đơn vị dưới ${units[id].name}`} onClick={() => setOpen({ under: id })}>Thêm bên dưới</button>
    </div>
  );
  const branch = (id: string) => (
    <li key={id}>
      {open && typeof open === "object" && "id" in open && open.id === id ? <UnitForm draft={draft} id={id} onClose={close} /> : row(id)}
      {open && typeof open === "object" && "under" in open && open.under === id && <UnitForm draft={draft} under={id} onClose={close} />}
      {childrenOf(units, id).length > 0 && <ul className="tree">{childrenOf(units, id).map(([child]) => branch(child))}</ul>}
    </li>
  );
  return (
    <>
      <section className="stack section">
        <h2>Hồ sơ</h2>
        {open === "profile" ? <ProfileForm draft={draft} catalog={catalog} onClose={close} /> : (
          <>
            <dl className="facts">
              <dt>Loại hình</dt><dd>{types}</dd>
              <dt>Cơ cấu</dt><dd>{STRUCTURE.find(([k]) => k === b.structure)?.[1]}</dd>
              <dt>Giờ làm việc</dt><dd>{b.working_time ? `${DAYS.filter(([d]) => b.working_time!.days.includes(d)).map(([, l]) => l).join(", ")}, ${b.working_time.start} đến ${b.working_time.end}` : "chưa khai"}</dd>
            </dl>
            <div><button onClick={() => setOpen("profile")}>Sửa hồ sơ</button></div>
          </>
        )}
      </section>
      <section className="stack section">
        <h2>Cơ cấu tổ chức</h2>
        {root && <ul className="tree top-level">{branch(root)}</ul>}
        {lost.length > 0 && <><h3>Chưa nằm dưới đơn vị gốc</h3><ul className="tree top-level">{lost.map((id) => <li key={id}>{open && typeof open === "object" && "id" in open && open.id === id ? <UnitForm draft={draft} id={id} onClose={close} /> : row(id)}</li>)}</ul></>}
      </section>
    </>
  );
}

function UnitForm({ draft, id, under, onClose }: { draft: Draft; id?: string; under?: string; onClose: () => void }) {
  const units = draft.doc.org_units;
  const [before] = useState<OrgUnit | null>(id ? units[id] : null); // đúng bản lúc mở ra, để biết có người sửa trong lúc đó
  const [u, setU] = useState<OrgUnit>(before ?? { kind: "department", name: "", parent_id: under! });
  const set = (change: Partial<OrgUnit>) => setU({ ...u, ...change });
  const inside = id ? below(units, id) : new Set<string>();
  const hasChildren = inside.size > 1;
  const { tax_code, ...rest } = u;
  const value = filled({ ...rest, name: u.name.trim(), ...(u.kind === "company" ? { tax_code: tax_code?.trim() } : {}) });
  return (
    <Form title={before ? `Sửa ${before.name}` : `Thêm đơn vị dưới ${units[under!].name}`} onClose={onClose}
      onSave={() => draft.save([{ section: "org_units", key: id ?? newKey("ou_", u.name, units), before, value }])}
      onRemove={before && before.parent_id !== null && !hasChildren ? () => draft.save([{ section: "org_units", key: id, before, value: null }]) : undefined}
      removeWarning={`Bỏ ${before?.name} khỏi bản nháp?`}>
      <Text label="Tên" value={u.name} required maxLength={120} autoFocus onChange={(name) => set({ name })} />
      <Pick label="Loại" value={u.kind} options={Object.entries(KIND)} onChange={(kind) => set({ kind: kind as OrgUnit["kind"] })} />
      {u.parent_id !== null && <Pick label="Nằm dưới" value={u.parent_id} options={Object.entries(units).filter(([k]) => !inside.has(k)).map(([k, x]) => [k, x.name])} onChange={(parent_id) => set({ parent_id })} />}
      {u.kind === "company" && <Text label="Mã số thuế" value={u.tax_code ?? ""} pattern="[0-9]{10}(-[0-9]{3})?" title="10 số, chi nhánh thêm gạch nối và 3 số" onChange={(tax_code) => set({ tax_code })} />}
      <Text label="Mô tả" value={u.description ?? ""} maxLength={2000} hint="Để người và AI biết đơn vị này làm gì." onChange={(description) => set({ description })} />
      {hasChildren && <p className="muted small">Muốn bỏ đơn vị này thì chuyển các đơn vị bên dưới đi trước.</p>}
    </Form>
  );
}

function ProfileForm({ draft, catalog, onClose }: { draft: Draft; catalog: Catalog; onClose: () => void }) {
  const [before] = useState<Profile>(draft.doc.business);
  const [b, setB] = useState<Profile>(before);
  const set = (change: Partial<Profile>) => setB({ ...b, ...change });
  const time = b.working_time ?? { days: [], start: "08:00", end: "17:00" };
  const { working_time: _, ...rest } = b;
  const value = filled({ ...rest, ...(time.days.length ? { working_time: { ...time, days: DAYS.map(([d]) => d).filter((d) => time.days.includes(d)) } } : {}) });
  return (
    <Form title="Sửa hồ sơ" onClose={onClose}
      onSave={async () => (b.business_types.length ? draft.save([{ section: "business", before, value }]) : "Hãy chọn ít nhất một loại hình")}>
      <Checks legend="Loại hình kinh doanh" value={b.business_types} options={catalog.business_types.map((t) => [t.key, t.label])} onChange={(business_types) => set({ business_types })} />
      <Pick label="Cơ cấu" value={b.structure} options={STRUCTURE} onChange={(x) => set({ structure: x as Profile["structure"] })} />
      <Pick label="Số người dùng" value={b.expected_users ?? ""} options={[["", "Chưa rõ"], ["1-10", "1 đến 10"], ["11-50", "11 đến 50"], ["51-200", "51 đến 200"], ["200+", "Trên 200"]]} onChange={(expected_users) => set({ expected_users })} />
      <Checks legend="Ngày làm việc" value={time.days} options={DAYS} onChange={(days) => set({ working_time: { ...time, days } })} hint="Dùng để tính hạn duyệt. Ngày nghỉ lễ khai ở Con số của doanh nghiệp." />
      {time.days.length > 0 && (
        <div className="row">
          <Text label="Từ" type="time" required value={time.start} onChange={(start) => set({ working_time: { ...time, start } })} />
          <Text label="Đến" type="time" required value={time.end} onChange={(end) => set({ working_time: { ...time, end } })} />
        </div>
      )}
      <Text label="Mô tả" value={b.description ?? ""} maxLength={2000} onChange={(description) => set({ description })} />
    </Form>
  );
}
