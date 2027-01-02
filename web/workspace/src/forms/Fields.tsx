import { useState } from "react";
import type { FieldSpec, Values } from "../api";
import { fromLocal, localTime, today, vn } from "../format";
import { Pick } from "./Pick";

type Line = { product_id: string; quantity: string };
/** Giá trị đang gõ. Ô số giữ dạng chữ, tới lúc gửi mới đổi ra số. */
export type Typed = Record<string, string | boolean | Line[]>;

const NUMBERS = ["number", "money", "percent"];
const EMPTY: Line = { product_id: "", quantity: "" };

export function begin(fields: FieldSpec[], given: Values = {}): Typed {
  return Object.fromEntries(fields.map((f) => {
    const v = given[f.key] ?? f.default;
    if (f.type === "boolean") return [f.key, v === true];
    if (f.type === "list") return [f.key, Array.isArray(v) && v.length ? v.map((x) => ({ product_id: String(x.product_id ?? ""), quantity: typeof x.quantity === "number" ? write(x.quantity) : "" })) : [EMPTY]];
    if (f.type === "date" && v === "today") return [f.key, today()];
    if (f.type === "datetime") return [f.key, typeof v === "string" ? localTime(v) : ""];
    if (NUMBERS.includes(f.type)) return [f.key, typeof v === "number" ? write(v) : ""];
    return [f.key, v === null || v === undefined ? "" : String(v)];
  }));
}

const write = (n: number) => vn(n);

/** Số viết kiểu Việt Nam: chấm ngăn nghìn, phẩy ngăn phần lẻ. "2.5" không rõ là 2,5 hay 25 nên không nhận. */
export function readNumber(text: string): number | null {
  const s = text.trim().replace(/\s/g, "");
  if (!/^-?(\d+|\d{1,3}(\.\d{3})+)(,\d+)?$/.test(s)) return null;
  return Number(s.replace(/\./g, "").replace(",", "."));
}

/** Đổi những gì đang gõ thành dữ liệu để gửi, hoặc câu nói rõ ô nào chưa được. */
export function finish(fields: FieldSpec[], typed: Typed): { data: Values } | { problem: string } {
  const data: Values = {};
  for (const f of fields) {
    const v = typed[f.key];
    if (f.type === "list") {
      const lines = (v as Line[]).filter((l) => l.product_id || l.quantity.trim());
      if (!lines.length) {
        if (f.required) return { problem: `Chưa nhập ${f.label}` };
        continue;
      }
      const read = lines.map((l) => ({ product_id: l.product_id, quantity: readNumber(l.quantity) }));
      if (read.some((l) => !l.product_id)) return { problem: `${f.label}: có dòng chưa chọn hàng` };
      if (read.some((l) => l.quantity === null || l.quantity <= 0)) return { problem: `${f.label}: số lượng phải là số lớn hơn 0` };
      if (new Set(read.map((l) => l.product_id)).size < read.length) return { problem: `${f.label}: một mặt hàng đang nằm ở hai dòng, hãy gộp lại` };
      data[f.key] = read;
    } else if (typeof v === "boolean") data[f.key] = v;
    else if (!(v as string).trim()) {
      if (f.required) return { problem: `Chưa nhập ${f.label}` };
    } else if (NUMBERS.includes(f.type)) {
      const n = readNumber(v as string);
      if (n === null) return { problem: `${f.label} phải là số, ví dụ 1.200 hoặc 2,5` };
      if (f.type === "money" && !Number.isInteger(n)) return { problem: `${f.label} phải là số tiền nguyên đồng` };
      if (f.type === "percent" && (n < 0 || n > 100)) return { problem: `${f.label} phải từ 0 đến 100` };
      data[f.key] = n;
    } else data[f.key] = f.type === "datetime" ? fromLocal(v as string) : (v as string).trim();
  }
  return { data };
}

const UNIT: Record<string, string> = { money: " (đồng)", percent: " (%)" };

export function Fields({ fields, typed, onChange, known = {} }: { fields: FieldSpec[]; typed: Typed; onChange: (t: Typed) => void; known?: Record<string, string[]> }) { // known: gợi ý cho ô chữ
  const put = (key: string, v: Typed[string]) => onChange({ ...typed, [key]: v });
  return (
    <>
      {fields.map((f) => {
        const v = typed[f.key];
        if (f.type === "list") return <Lines key={f.key} spec={f} lines={v as Line[]} onChange={(l) => put(f.key, l)} />;
        if (f.pick) return <Pick key={f.key} kind={f.pick} label={f.label} required={f.required} value={v as string} onChange={(id) => put(f.key, id)} />;
        if (f.type === "boolean") return <label key={f.key} className="check"><input type="checkbox" checked={v as boolean} onChange={(e) => put(f.key, e.target.checked)} />{f.label}</label>;
        return (
          <label key={f.key} className="field">
            <span>{f.label}{UNIT[f.type]}</span>
            <input type={f.type === "date" ? "date" : f.type === "datetime" ? "datetime-local" : "text"} list={known[f.key] && `known-${f.key}`} inputMode={NUMBERS.includes(f.type) ? "decimal" : undefined} className={NUMBERS.includes(f.type) ? "short" : undefined}
              required={f.required} maxLength={5000} value={v as string} onChange={(e) => put(f.key, e.target.value)} />
            {known[f.key] && <datalist id={`known-${f.key}`}>{known[f.key].map((x) => <option key={x} value={x} />)}</datalist>}
          </label>
        );
      })}
    </>
  );
}

let made = 0;

function Lines({ spec, lines, onChange }: { spec: FieldSpec; lines: Line[]; onChange: (l: Line[]) => void }) {
  // Mỗi dòng có mã riêng, để xóa dòng giữa không làm ô chọn của dòng dưới nhảy theo.
  const [ids, setIds] = useState(() => lines.map(() => ++made));
  const put = (i: number, change: Partial<Line>) => onChange(lines.map((l, n) => (n === i ? { ...l, ...change } : l)));
  return (
    <fieldset className="lines"><legend>{spec.label}</legend>
      {lines.map((l, i) => (
        <div className="line" key={ids[i]}>
          <Pick kind={spec.pick!} label={`Hàng, dòng ${i + 1}`} hideLabel value={l.product_id} required={spec.required && i === 0} onChange={(product_id) => put(i, { product_id })} />
          <input aria-label={`Số lượng, dòng ${i + 1}`} placeholder="Số lượng" inputMode="decimal" maxLength={20} value={l.quantity} onChange={(e) => put(i, { quantity: e.target.value })} />
          <button type="button" className="link" aria-label={`Bỏ dòng ${i + 1}`} disabled={lines.length === 1}
            onClick={() => { setIds(ids.filter((_, n) => n !== i)); onChange(lines.filter((_, n) => n !== i)); }}>Bỏ</button>
        </div>
      ))}
      <button type="button" disabled={lines.length >= 200} onClick={() => { setIds([...ids, ++made]); onChange([...lines, EMPTY]); }}>Thêm dòng</button>
    </fieldset>
  );
}
