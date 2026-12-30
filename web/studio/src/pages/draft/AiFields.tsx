import { useState } from "react";
import type { AiField, DataObject, DesignCatalog } from "../../api";
import { Form, Pick, Text } from "./Form";
import { suggestions } from "./suggest";
import { newKey, type Draft } from "./useDraft";

const HOW: [AiField["ai"], string][] = [["token", "Thay bằng mã"], ["scan", "Chỉ thay tên và số đã biết"], ["hide", "AI không thấy"]];
const PART: Record<string, string> = { name: "Tên", phone: "Điện thoại", email: "Email", address: "Địa chỉ", id_number: "Số CCCD", tax_code: "Mã số thuế", bank_account: "Số tài khoản", birth_date: "Ngày sinh", vehicle_plate: "Biển số xe", other: "Khác" };
const KIND: [string, string][] = [["customer", "Khách hàng"], ["employee", "Nhân viên"], ["contact", "Người liên hệ"]];
type Editing = { key: string | null; object: DataObject } | null;

export function AiFields({ draft, known }: { draft: Draft; known: DesignCatalog }) {
  const [open, setOpen] = useState<Editing>(null);
  const { data_objects: objects = {}, module_instances: modules, systems } = draft.doc;
  const missing = suggestions(draft.doc, known);
  const close = () => setOpen(null);
  const first = Object.keys(modules)[0];
  return (
    <section className="stack section">
      <h2>Dữ liệu cá nhân trước khi gửi AI</h2>
      <p className="muted">Trường khai ở đây được đổi thành mã, hoặc giấu đi, trước khi gửi cho AI. Người dùng vẫn thấy tên thật. <b>Trường không khai thì gửi nguyên.</b></p>
      {missing.length > 0 && !open && (
        <div className="note stack tight">
          <h3>Có vẻ là dữ liệu cá nhân mà chưa khai</h3>
          {missing.map((m) => (
            <div key={m.system + m.object.table} className="row unit">
              <span className="grow">{m.system}, bảng <span className="mono">{m.object.table}</span>: <span className="mono">{m.fields.join(", ")}</span></span>
              <button aria-label={`Khai bảng ${m.object.table} của ${m.system}`} onClick={() => setOpen({ key: m.key, object: m.object })}>Xem và khai</button>
            </div>
          ))}
        </div>
      )}
      {open && !(open.key && objects[open.key]) && <ObjectForm key="new" draft={draft} start={open} onClose={close} />}
      {Object.entries(objects).map(([key, o]) => (
        open?.key === key ? <ObjectForm key={key} draft={draft} start={open} onClose={close} /> : (
          <article key={key} className="panel stack tight" aria-label={o.label ?? o.table}>
            <div className="row"><h2 className="grow">{o.label ?? o.table}</h2><button className="link" aria-label={`Sửa ${o.label ?? o.table}`} onClick={() => setOpen({ key, object: o })}>Sửa</button></div>
            <span className="muted small">{systems[modules[o.module_instance_id]?.system_id]?.name ?? o.module_instance_id}, bảng <span className="mono">{o.table}</span></span>
            <ul className="plain">{HOW.map(([how, label]) => {
              const f = Object.keys(o.fields).filter((x) => o.fields[x].ai === how);
              return f.length > 0 && <li key={how}>{label}: <span className="mono">{f.join(", ")}</span></li>;
            })}</ul>
          </article>
        )
      ))}
      {!open && first && <div><button onClick={() => setOpen({ key: null, object: { module_instance_id: first, table: "", fields: {} } })}>Khai bảng khác</button></div>}
    </section>
  );
}

type Person = { name: string; kind: string; key: string };
type Row = { field: string } & AiField;

function ObjectForm({ draft, start, onClose }: { draft: Draft; start: NonNullable<Editing>; onClose: () => void }) {
  const { module_instances: modules, systems, data_objects: objects = {} } = draft.doc;
  const [before] = useState<DataObject | null>(start.key ? objects[start.key] : null);
  const [o, setO] = useState(start.object);
  const [people, setPeople] = useState<Person[]>(Object.entries(start.object.people ?? {}).map(([name, p]) => ({ name, ...p })));
  const [rows, setRows] = useState<Row[]>(Object.entries(start.object.fields).map(([field, x]) => ({ field, ...x })));
  const title = o.label || o.table || "bảng mới";
  const row = (i: number, change: Partial<Row>) => setRows(rows.map((r, j) => (i === j ? { ...r, ...change } : r)));
  const who = (p: Person) => `${KIND.find(([k]) => k === p.kind)![1]} theo ${p.key || "…"}`;
  async function save() {
    const fields: DataObject["fields"] = {};
    for (const { field, ai, person, part, description } of rows) {
      const f = field.trim();
      if (!f) continue;
      if (fields[f]) return `Trường ${f} bị khai hai lần`;
      if (ai === "token" && !people.some((p) => p.name === person)) return `Trường ${f}: chọn đây là thông tin của ai`;
      fields[f] = { ai, ...(ai === "token" ? { person, part: part ?? "name" } : {}), ...(description ? { description } : {}) };
    }
    if (!Object.keys(fields).length) return "Khai ít nhất một trường";
    const { people: _, label, ...rest } = o;
    const value: DataObject = { ...rest, table: o.table.trim(), ...(label?.trim() ? { label: label.trim() } : {}), ...(people.length ? { people: Object.fromEntries(people.map(({ name, kind, key }) => [name, { kind, key: key.trim() }])) as DataObject["people"] } : {}), fields };
    return draft.save([{ section: "data_objects", key: start.key ?? newKey("obj_", value.table, objects), before, value }]);
  }
  const source = { pattern: "[A-Za-z_][A-Za-z0-9_.]{0,127}", title: "Tên đúng như trong phần mềm nguồn: chữ không dấu, số, gạch dưới và dấu chấm", required: true, className: "mono" };
  return (
    <Form title={`Khai ${title}`} onSave={save} onClose={onClose}
      onRemove={before ? () => draft.save([{ section: "data_objects", key: start.key!, before, value: null }]) : undefined} removeWarning="Bỏ thì các trường này sẽ gửi nguyên cho AI.">
      <Text label="Tên gọi" value={o.label ?? ""} maxLength={80} onChange={(label) => setO({ ...o, label })} />
      <Pick label="Thuộc phân hệ" value={o.module_instance_id} options={Object.entries(modules).map(([k, m]) => [k, `${m.code}, ${systems[m.system_id]?.name ?? ""}`])} onChange={(module_instance_id) => setO({ ...o, module_instance_id })} />
      <Text label="Tên bảng" value={o.table} {...source} onChange={(table) => setO({ ...o, table })} />
      <fieldset className="stack tight">
        <legend>Bảng này nói về ai</legend>
        {people.map((p, i) => (
          <div key={p.name} className="row">
            <select aria-label={`Người ${i + 1}`} value={p.kind} onChange={(e) => setPeople(people.map((x, j) => (i === j ? { ...x, kind: e.target.value } : x)))}>{KIND.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
            <span>nhận ra bằng cột</span>
            <input aria-label={`Cột nhận ra người ${i + 1}`} {...source} value={p.key} onChange={(e) => setPeople(people.map((x, j) => (i === j ? { ...x, key: e.target.value } : x)))} />
            <button type="button" className="link" aria-label={`Bỏ người ${i + 1}`} onClick={() => setPeople(people.filter((_, j) => i !== j))}>Bỏ</button>
          </div>
        ))}
        <div><button type="button" onClick={() => setPeople([...people, { name: newKey("nguoi", "", Object.fromEntries(people.map((p) => [p.name, 1]))), kind: "customer", key: "" }])}>Thêm người</button></div>
        <p className="muted small">Cột mã, ví dụ <span className="mono">id</span> hay <span className="mono">customerId</span>. Nhờ nó một người luôn về cùng một mã.</p>
      </fieldset>
      <fieldset className="stack">
        <legend>Các trường</legend>
        {rows.map((r, i) => (
          <div key={i} className="stack tight field-row">
            <div className="row">
              <input aria-label={`Trường ${i + 1}`} {...source} value={r.field} onChange={(e) => row(i, { field: e.target.value })} />
              <button type="button" className="link" aria-label={`Bỏ trường ${r.field || i + 1}`} onClick={() => setRows(rows.filter((_, j) => i !== j))}>Bỏ</button>
            </div>
            <div className="row">
              <select aria-label={`Cách gửi ${r.field || i + 1}`} value={r.ai} onChange={(e) => row(i, { ai: e.target.value as AiField["ai"] })}>{HOW.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
              {r.ai === "token" && <>
                <select aria-label={`Loại thông tin ${r.field || i + 1}`} value={r.part ?? "name"} onChange={(e) => row(i, { part: e.target.value })}>{Object.entries(PART).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
                <select aria-label={`Của ai ${r.field || i + 1}`} value={people.some((p) => p.name === r.person) ? r.person : ""} onChange={(e) => row(i, { person: e.target.value })}><option value="">của ai?</option>{people.map((p) => <option key={p.name} value={p.name}>{who(p)}</option>)}</select>
              </>}
            </div>
          </div>
        ))}
        <div><button type="button" onClick={() => setRows([...rows, { field: "", ai: "token", part: "name", person: people[0]?.name }])}>Thêm trường</button></div>
      </fieldset>
    </Form>
  );
}
