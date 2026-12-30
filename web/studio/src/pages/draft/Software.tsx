import { useState } from "react";
import type { Catalog, ModuleInstance, SourceSystem } from "../../api";
import { Checks, Form, Pick, Text } from "./Form";
import { filled, newKey, type Draft } from "./useDraft";

type Open = { system: string | null } | { module: string } | { into: string } | null;

/** Bản đồ doanh nghiệp: mỗi phần mềm giữ những phân hệ nào. */
export function Software({ draft, catalog }: { draft: Draft; catalog: Catalog }) {
  const [open, setOpen] = useState<Open>(null);
  const { systems, module_instances: modules, org_units: units } = draft.doc;
  const close = () => setOpen(null);
  const type = (key: string) => catalog.module_types.find((t) => t.key === key)?.label ?? key;
  const inside = (id: string) => Object.entries(modules).filter(([, m]) => m.system_id === id);
  const feeding = (id: string) => Object.values(modules).filter((m) => m.system_id !== id && Object.values(m.data ?? {}).some((d) => d.system_id === id)).map((m) => m.code);
  const homeless = Object.entries(modules).filter(([, m]) => !systems[m.system_id]);
  const line = ([id, m]: [string, ModuleInstance]) => (
    <li key={id}>
      {open && "module" in open && open.module === id ? <ModuleForm draft={draft} catalog={catalog} id={id} onClose={close} /> : (
        <div className="row unit">
          <span className="grow"><b>{type(m.type)}</b>{m.label && ` ${m.label}`} <span className="muted small">{m.code}, {m.org_unit_ids?.length ? m.org_unit_ids.map((u) => units[u]?.name ?? u).join(", ") : "cả doanh nghiệp"}</span></span>
          <button className="link" aria-label={`Sửa ${m.code}`} onClick={() => setOpen({ module: id })}>Sửa</button>
        </div>
      )}
    </li>
  );
  return (
    <section className="stack section">
      <h2>Phần mềm và phân hệ</h2>
      <p className="muted">Mỗi phần mềm công ty đang dùng là một khối. Phân hệ nào chạy trên phần mềm nào thì xếp vào khối đó.</p>
      {Object.entries(systems).sort(([, a], [, b]) => a.no - b.no).map(([id, s]) => (
        <article key={id} className="panel stack" aria-label={s.name}>
          {open && "system" in open && open.system === id ? <SystemForm draft={draft} id={id} empty={inside(id).length === 0 && feeding(id).length === 0} onClose={close} /> : (
            <div className="row"><h2 className="grow">{s.no}. {s.name}</h2><button className="link" aria-label={`Sửa ${s.name}`} onClick={() => setOpen({ system: id })}>Sửa</button></div>
          )}
          {feeding(id).length > 0 && <p className="muted">Đang cấp số liệu cho {feeding(id).join(", ")}.</p>}
          {inside(id).length === 0 && feeding(id).length === 0 && <p className="muted">Chưa có phân hệ nào.</p>}
          <ul className="tree top-level">{inside(id).map(line)}</ul>
          {open && "into" in open && open.into === id ? <ModuleForm draft={draft} catalog={catalog} into={id} onClose={close} />
            : <div><button aria-label={`Thêm phân hệ vào ${s.name}`} onClick={() => setOpen({ into: id })}>Thêm phân hệ</button></div>}
        </article>
      ))}
      {homeless.length > 0 && <><h3>Chưa thuộc phần mềm nào</h3><ul className="tree top-level">{homeless.map(line)}</ul></>}
      {open && "system" in open && open.system === null ? <SystemForm draft={draft} id={null} empty onClose={close} /> : <div><button onClick={() => setOpen({ system: null })}>Thêm phần mềm</button></div>}
    </section>
  );
}

function SystemForm({ draft, id, empty, onClose }: { draft: Draft; id: string | null; empty: boolean; onClose: () => void }) {
  const systems = draft.doc.systems;
  const [before] = useState<SourceSystem | null>(id ? systems[id] : null);
  const [s, setS] = useState<SourceSystem>(before ?? { no: Math.max(0, ...Object.values(systems).map((x) => x.no)) + 1, name: "" });
  const only = Object.keys(systems).length === 1;
  return (
    <Form title={before ? `Sửa ${before.name}` : "Thêm phần mềm"} onClose={onClose}
      onSave={() => draft.save([{ section: "systems", key: id ?? newKey("sys_", s.name, systems), before, value: filled({ ...s, name: s.name.trim() }) }])}
      onRemove={before && empty && !only ? () => draft.save([{ section: "systems", key: id!, before, value: null }]) : undefined}
      removeWarning={`Bỏ ${before?.name} khỏi bản nháp?`}>
      <Text label="Tên" value={s.name} required maxLength={120} autoFocus hint="Gọi theo cách công ty đang gọi, ví dụ “Bán buôn” hay “Kế toán”." onChange={(name) => setS({ ...s, name })} />
      <Text label="Mô tả" value={s.description ?? ""} maxLength={2000} onChange={(description) => setS({ ...s, description })} />
      {before && !empty && <p className="muted small">Phần mềm này đang có phân hệ hoặc đang cấp số liệu, nên chưa bỏ được.</p>}
    </Form>
  );
}

function ModuleForm({ draft, catalog, id, into, onClose }: { draft: Draft; catalog: Catalog; id?: string; into?: string; onClose: () => void }) {
  const { module_instances: modules, systems, org_units: units } = draft.doc;
  const [before] = useState<ModuleInstance | null>(id ? modules[id] : null);
  const [m, setM] = useState<ModuleInstance>(before ?? { type: catalog.module_types[0].key, code: "", system_id: into! });
  const set = (change: Partial<ModuleInstance>) => setM({ ...m, ...change });
  const prefix = catalog.module_types.find((t) => t.key === m.type)?.code_prefix ?? "";
  const no = Math.max(0, ...Object.values(modules).filter((x) => x.code.startsWith(`${prefix}-`)).map((x) => Number(x.code.slice(prefix.length + 1)) || 0)) + 1;
  const code = before?.code ?? `${prefix}-${String(no).padStart(2, "0")}`;
  return (
    <Form title={before ? `Sửa ${before.code}` : "Thêm phân hệ"} onClose={onClose}
      onSave={() => draft.save([{ section: "module_instances", key: id ?? newKey("mi_", `${prefix}${no}`, modules), before, value: filled({ ...m, code, label: m.label?.trim() }) }])}
      onRemove={before ? () => draft.save([{ section: "module_instances", key: id, before, value: null }]) : undefined}
      removeWarning={`Bỏ ${before?.code}? Vai trò, màn hình và luồng đang dùng nó sẽ báo lỗi cho tới khi sửa xong.`}>
      {!before && <Pick label="Loại phân hệ" value={m.type} options={catalog.module_types.map((t) => [t.key, t.label])} onChange={(type) => set({ type })} hint={`Mã sẽ là ${code}.`} />}
      <Text label="Tên riêng" value={m.label ?? ""} maxLength={80} hint="Chỉ cần khi có nhiều bản cùng loại, ví dụ “Bán lẻ”." onChange={(label) => set({ label })} />
      <Pick label="Chạy trên phần mềm" value={m.system_id} options={Object.entries(systems).map(([k, s]) => [k, s.name])} onChange={(system_id) => set({ system_id })} />
      <Checks legend="Đơn vị dùng" value={m.org_unit_ids ?? []} options={Object.entries(units).map(([k, u]) => [k, u.name])} onChange={(org_unit_ids) => set({ org_unit_ids })} hint="Không chọn gì là cả doanh nghiệp. Chọn công ty hoặc chi nhánh thì gồm cả đơn vị bên dưới." />
    </Form>
  );
}
