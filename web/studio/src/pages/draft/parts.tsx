import { useState } from "react";
import type { Approver, Conditions, DesignCatalog, Doc, FieldType, InputField, Op, Rule, Scalar } from "../../api";
import { newKey } from "./useDraft";

export type Named = { label: string; type: string };
export type Names = Record<string, Named>;
type Any = Scalar | Scalar[];

export const AT: [Approver["at"], string][] = [["unit", "của đơn vị lập hồ sơ"], ["branch", "của chi nhánh"], ["company", "của công ty"], ["group", "của cả nhóm công ty"]];
/** "Trưởng phòng của đơn vị lập hồ sơ". Cấp công ty là hiển nhiên nên không nhắc. */
export const approver = (a: Approver, doc: Doc) => [doc.roles[a.role_id]?.label ?? a.role_id, a.at !== "company" && AT.find(([k]) => k === a.at)?.[1]].filter(Boolean).join(" ");
export const TYPES: [FieldType, string][] = [["money", "Số tiền"], ["percent", "Phần trăm"], ["number", "Con số"], ["boolean", "Có hoặc không"], ["string", "Chữ, mã"], ["date", "Ngày"], ["list", "Danh sách"], ["object", "Nhóm thông tin"]];
const OPS: [Op, string][] = [["gt", "lớn hơn"], ["gte", "từ … trở lên"], ["lt", "nhỏ hơn"], ["lte", "đến … trở xuống"], ["eq", "bằng"], ["ne", "khác"], ["in", "là một trong"]];
const NUMERIC = ["money", "percent", "number"];
export const isNumber = (type?: string) => NUMERIC.includes(type ?? "");

/** Phép tính trong bản ví dụ đặt khóa bằng tiếng Anh. */
const SAMPLE: Record<string, string> = { exposure: "Tổng nợ kể cả đơn này", day_total: "Tổng chi trong ngày" };
export const plainKey = (key: string) => SAMPLE[key] ?? key.replace(/_/g, " ");
/** Khóa trong phạm vi một phần tử, đặt theo tên người dùng gõ. */
export const partKey = (name: string, taken: object) => newKey("", name, taken);

/** Tên người đọc hiểu của một đầu vào: tên BA đặt, hoặc tên công cụ vẫn dùng cho khóa ấy. */
export function inputName(key: string, field: InputField | undefined, known: DesignCatalog): string {
  return field?.label ?? Object.values(known.tools).find((t) => t.inputs[key])?.inputs[key].label ?? plainKey(key);
}

/** Mọi con số một quy tắc dùng được, theo đường dẫn `$`. Phép tính thì gọi thẳng bằng khóa. */
export function sourcesOf(rule: Rule, doc: Doc, known: DesignCatalog): { inputs: Names; facts: Names; calc: Names; params: Names } {
  const inputs = Object.fromEntries(Object.entries(rule.input ?? {}).map(([k, f]) => [k, { label: inputName(k, f, known), type: f.type }]));
  const facts: Names = {};
  for (const [k, f] of Object.entries(rule.facts ?? {})) {
    const out = known.tools[f.tool]?.outputs[f.field], label = out?.label ?? plainKey(k), twice = Object.values(rule.facts!).filter((x) => known.tools[x.tool]?.outputs[x.field]?.label === out?.label).length > 1;
    facts[k] = { label: twice ? `${label} (${known.tools[f.tool]?.label.toLowerCase()})` : label, type: out?.type ?? "number" };
  }
  return { inputs, facts, calc: Object.fromEntries(Object.keys(rule.calc ?? {}).map((k) => [k, { label: plainKey(k), type: "money" }])), params: Object.fromEntries(Object.entries(doc.params ?? {}).map(([k, p]) => [k, { label: p.label, type: p.type }])) };
}

export const shown = (n: number) => n.toLocaleString("vi-VN");

/** Giá trị cố định, hoặc trỏ tới một con số có tên. */
export function Value({ label, value, type, refs, onChange }: { label: string; value: Any | undefined; type?: string; refs: [string, string][]; onChange: (v: Any) => void }) {
  const ref = typeof value === "string" && value.startsWith("$") ? value : "";
  const fixed = isNumber(type) ? "Số cố định" : "Giá trị cố định";
  const list = Array.isArray(value);
  return (
    <>
      {(refs.length > 0 || ref) && (
        <select aria-label={`${label} lấy từ`} value={ref} onChange={(e) => onChange(e.target.value || (isNumber(type) ? 0 : type === "boolean" ? true : ""))}>
          <option value="">{fixed}</option>
          {ref && !refs.some(([k]) => k === ref) && <option value={ref}>{ref}</option>}
          {refs.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
      )}
      {!ref && (type === "boolean" ? <select aria-label={label} value={String(value ?? true)} onChange={(e) => onChange(e.target.value === "true")}><option value="true">có</option><option value="false">không</option></select>
        : <input aria-label={label} className="value" type={isNumber(type) && !list ? "number" : type === "date" ? "date" : "text"} step="any" required value={list ? value.join(", ") : value === null || value === undefined ? "" : String(value)}
          onChange={(e) => { const t = e.target.value, as = (x: string) => (isNumber(type) && x.trim() !== "" && Number.isFinite(Number(x)) ? Number(x) : x); onChange(list ? t.split(",").map((x) => as(x.trim())) : as(t)); }} />)}
      {!ref && isNumber(type) && typeof value === "number" && value >= 10_000 && <span className="muted small">{shown(value)}</span>}
    </>
  );
}

/** Các điều kiện phải cùng đúng. */
export function When({ value, names, refs, onChange }: { value: Conditions; names: Names; refs: [string, string][]; onChange: (v: Conditions) => void }) {
  const all = Object.entries(value).flatMap(([name, c]) => Object.entries(c).map(([op, x]) => ({ name, op: op as Op, x: x as Any })));
  type One = (typeof all)[number];
  const put = (list: One[]) => { const out: Conditions = {}; for (const { name, op, x } of list) (out[name] ??= {})[op] = x; onChange(out); };
  const swap = (i: number, one: One) => put(all.map((x, n) => (n === i ? one : x)));
  const ops = (type?: string) => OPS.filter(([op]) => isNumber(type) ? op !== "in" : ["eq", "ne", "in"].includes(op));
  const taken = (name: string, op: Op, i = -1) => all.some((x, n) => n !== i && x.name === name && x.op === op);
  const first = (type?: string): Any => (isNumber(type) ? 0 : type === "boolean" ? true : "");
  function add(name: string) {
    const free = ops(names[name]?.type).find(([op]) => !taken(name, op));
    if (free) put([...all, { name, op: free[0], x: first(names[name]?.type) }]);
  }
  return (
    <div className="stack tight">
      {all.map(({ name, op, x }, i) => {
        const type = names[name]?.type, label = names[name]?.label ?? name;
        return (
          <div key={`${name}${op}`} className="row condition">
            <span>{i ? "và " : "Nếu "}<b>{label}</b></span>
            <select aria-label={`${label} so sánh`} value={op} onChange={(e) => { const to = e.target.value as Op; swap(i, { name, op: to, x: to === "in" ? [x as Scalar] : Array.isArray(x) ? x[0] : x }); }}>
              {[...ops(type), ...OPS.filter(([o]) => o === op && !ops(type).some(([y]) => y === o))].map(([o, l]) => <option key={o} value={o} disabled={taken(name, o, i)}>{l}</option>)}
            </select>
            <Value label={`Mức của ${label}`} value={x} type={type} refs={refs.filter(([k]) => !k.endsWith(`.${name}`))} onChange={(to) => swap(i, { name, op, x: to })} />
            <button type="button" className="link" aria-label={`Bỏ điều kiện ${label}`} onClick={() => put(all.filter((_, n) => n !== i))}>Bỏ</button>
          </div>
        );
      })}
      <select aria-label="Thêm điều kiện" className="fit" value="" onChange={(e) => add(e.target.value)}>
        <option value="">{all.length ? "Thêm điều kiện nữa" : "Chọn điều kiện"}</option>
        {Object.entries(names).filter(([, n]) => !["list", "object"].includes(n.type)).map(([k, n]) => <option key={k} value={k}>{n.label}</option>)}
      </select>
    </div>
  );
}

export function Approvers({ value, doc, onChange, name }: { value: Approver[]; doc: Doc; onChange: (v: Approver[]) => void; name: string }) {
  const roles = Object.entries(doc.roles), put = (i: number, a: Approver) => onChange(value.map((x, n) => (n === i ? a : x)));
  return (
    <>
      {value.map((a, i) => (
        <div key={i} className="row condition">
          {i > 0 && <span>hoặc</span>}
          <select aria-label={`${name}, người ${i + 1}`} value={a.role_id} onChange={(e) => put(i, { ...a, role_id: e.target.value })}>
            {!doc.roles[a.role_id] && <option value={a.role_id}>Chọn vai trò</option>}
            {roles.map(([k, r]) => <option key={k} value={k}>{r.label}</option>)}
          </select>
          <select aria-label={`${name}, người ${i + 1} ở đâu`} value={a.at} onChange={(e) => put(i, { ...a, at: e.target.value as Approver["at"] })}>{AT.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          {value.length > 1 && <button type="button" className="link" aria-label={`Bỏ ${name}, người ${i + 1}`} onClick={() => onChange(value.filter((_, n) => n !== i))}>Bỏ</button>}
        </div>
      ))}
      <div><button type="button" className="link" aria-label={`Thêm người cho ${name}`} disabled={!roles.length} onClick={() => onChange([...value, { role_id: roles[0][0], at: "company" }])}>Thêm người khác cũng duyệt được</button></div>
    </>
  );
}

export function Levels({ value, doc, onChange }: { value: Approver[][]; doc: Doc; onChange: (v: Approver[][]) => void }) {
  const first = Object.keys(doc.roles)[0];
  return (
    <div className="stack tight">
      {value.map((level, i) => (
        <fieldset key={i} className="stack tight">
          <legend>Cấp duyệt {i + 1}</legend>
          <Approvers name={`cấp ${i + 1}`} value={level} doc={doc} onChange={(l) => onChange(value.map((x, n) => (n === i ? l : x)))} />
          {value.length > 1 && <div><button type="button" className="link" onClick={() => onChange(value.filter((_, n) => n !== i))}>Bỏ cấp {i + 1}</button></div>}
        </fieldset>
      ))}
      {first ? <div><button type="button" onClick={() => onChange([...value, [{ role_id: first, at: "company" }]])}>Thêm cấp duyệt</button></div> : <p className="note">Chưa có vai trò nào để duyệt. Hãy thêm ở trang Vai trò trước.</p>}
    </div>
  );
}

const UNITS: [string, string][] = [["m", "phút"], ["h", "giờ"], ["d", "ngày"], ["wh", "giờ làm việc"], ["wd", "ngày làm việc"]];

/** Khoảng thời gian, hoặc một con số thời hạn doanh nghiệp tự đặt. */
export function Duration({ label, value, onChange, refs = [], work = true, optional, hint }: { label: string; value: string | undefined; onChange: (v: string | undefined) => void; refs?: [string, string][]; work?: boolean; optional?: boolean; hint?: string }) {
  const m = value?.match(/^(\d+)([a-z]+)$/), [n, setN] = useState(m?.[1] ?? "");
  const unit = m?.[2] ?? "h", ref = value?.startsWith("$") ? value : "", use = ref || (value ? "fixed" : "");
  return (
    <div className="field" role="group" aria-label={label}><span>{label}</span>
      <div className="row condition">
        {(optional || refs.length > 0 || ref) && (
          <select aria-label={`${label} đặt thế nào`} value={use} onChange={(e) => { const x = e.target.value; if (x === "fixed") setN("1"); onChange(x === "fixed" ? "1h" : x || undefined); }}>
            {optional && <option value="">Không đặt</option>}<option value="fixed">Khoảng cố định</option>
            {refs.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        )}
        {!ref && (value !== undefined || !optional) && (
          <>
            <input aria-label={`${label}, bao nhiêu`} className="value short" type="number" min={1} max={9999} required value={n} onChange={(e) => { setN(e.target.value); if (/^[1-9]\d{0,3}$/.test(e.target.value)) onChange(`${e.target.value}${unit}`); }} />
            <select aria-label={`${label}, đơn vị`} value={unit} onChange={(e) => onChange(`${n || 1}${e.target.value}`)}>{UNITS.filter(([u]) => work || !u.startsWith("w")).map(([u, l]) => <option key={u} value={u}>{l}</option>)}</select>
          </>
        )}
      </div>
      {hint && <span className="muted small">{hint}</span>}
    </div>
  );
}

/** Các con số trỏ tới được, để đưa vào ô chọn. */
export const refsOf = (names: Names, root: string, keep: (n: Named) => boolean = () => true): [string, string][] => Object.entries(names).filter(([, n]) => keep(n)).map(([k, n]) => [`$${root}.${k}`, n.label]);
