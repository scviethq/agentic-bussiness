import { useState } from "react";
import type { Param, ParamCheck } from "../../api";
import { Form, Pick, Text } from "./Form";
import { Duration, isNumber, partKey, shown } from "./parts";
import { filled, newKey, type Draft } from "./useDraft";

const TYPES: [Param["type"], string][] = [["percent", "Phần trăm"], ["money", "Số tiền"], ["number", "Con số"], ["duration", "Khoảng thời gian"], ["time", "Giờ trong ngày"], ["boolean", "Có hoặc không"], ["choice", "Chọn trong danh sách"]];
const OPS: [ParamCheck["op"], string][] = [["lt", "nhỏ hơn"], ["lte", "không vượt quá"], ["gt", "lớn hơn"], ["gte", "ít nhất bằng"], ["ne", "khác"]];
const FIRST: Record<Param["type"], Param["default"]> = { percent: 0, money: 0, number: 0, duration: "1d", time: "08:00", boolean: false, choice: "" };
const UNIT: Partial<Record<Param["type"], string>> = { percent: "%", money: "đồng" };

const TIME: Record<string, string> = { m: "phút", h: "giờ", d: "ngày", wh: "giờ làm việc", wd: "ngày làm việc" };
export function say(p: Param, v: unknown = p.default): string {
  if (typeof v === "boolean") return v ? "có" : "không";
  if (typeof v === "number") return `${shown(v)}${p.unit === "%" ? "%" : p.unit ? ` ${p.unit}` : ""}`;
  const m = p.type === "duration" && String(v).match(/^(\d+)([a-z]+)$/);
  return m ? `${m[1]} ${TIME[m[2]]}` : String(v);
}

/** Tham số này đang được nhắc tới ở quy tắc, luồng, việc hay màn hình nào. */
export function usedBy(key: string, doc: Draft["doc"]): string[] {
  const has = (x: unknown) => JSON.stringify(x).includes(`"$params.${key}"`);
  return [...Object.values(doc.rules ?? {}).filter(has).map((r) => r.name), ...Object.values(doc.workflows ?? {}).filter(has).map((w) => w.name),
    ...Object.values(doc.roles).flatMap((r) => Object.values(r.duties ?? {}).filter(has).map((d) => d.name)), ...Object.values(doc.views ?? {}).filter(has).map((v) => v.label)];
}

export function Params({ draft }: { draft: Draft }) {
  const { params = {}, param_checks: checks = {} } = draft.doc;
  const [open, setOpen] = useState<string | null>(null);
  const close = () => setOpen(null);
  return (
    <section className="stack section">
      <h2>Con số doanh nghiệp tự đổi</h2>
      <p className="muted">Mức chiết khấu, hạn mức, thời hạn… mà người có quyền của doanh nghiệp được đổi sau này, không cần phát hành lại. Quy tắc và luồng gọi chúng bằng tên.</p>
      <ul className="plain">
        {Object.entries(params).map(([k, p]) => {
          const at = usedBy(k, draft.doc);
          return <li key={k}>{open === k ? <ParamForm draft={draft} id={k} onClose={close} /> : (
            <div className="row unit"><span className="grow">{p.label}: <b>{say(p)}</b> <span className="muted small">{[p.min !== undefined || p.max !== undefined ? `cho phép ${[p.min !== undefined && `từ ${say(p, p.min)}`, p.max !== undefined && `đến ${say(p, p.max)}`].filter(Boolean).join(" ")}` : "", at.length ? `dùng ở ${at.join(", ")}` : "chưa dùng ở đâu"].filter(Boolean).join("; ")}</span></span>
              <button className="link" aria-label={`Sửa ${p.label}`} onClick={() => setOpen(k)}>Sửa</button></div>
          )}</li>;
        })}
      </ul>
      {open === "new" ? <ParamForm draft={draft} onClose={close} /> : <div><button onClick={() => setOpen("new")}>Thêm con số</button></div>}
      {(Object.keys(checks).length > 0 || Object.keys(params).length > 1) && (
        <>
          <h3>Hai con số phải hợp nhau</h3>
          <ul className="plain">
            {Object.entries(checks).map(([k, c]) => <li key={k}>{open === k ? <CheckForm draft={draft} id={k} onClose={close} /> : (
              <div className="row unit"><span className="grow">{params[c.left]?.label ?? c.left} phải {OPS.find(([o]) => o === c.op)?.[1]} {params[c.right]?.label ?? c.right}</span><button className="link" aria-label={`Sửa ràng buộc ${c.message}`} onClick={() => setOpen(k)}>Sửa</button></div>
            )}</li>)}
          </ul>
          {open === "check" ? <CheckForm draft={draft} onClose={close} /> : <div><button onClick={() => setOpen("check")}>Thêm ràng buộc</button></div>}
        </>
      )}
    </section>
  );
}

function ParamForm({ draft, id, onClose }: { draft: Draft; id?: string; onClose: () => void }) {
  const { params = {}, param_checks: checks = {} } = draft.doc;
  const [before] = useState<Param | null>(id ? params[id] : null);
  const [p, setP] = useState<Param>(before ?? { label: "", type: "percent", unit: "%", default: 0, apply: "on_start" });
  const [options, setOptions] = useState((before?.options ?? []).join(", "));
  const set = (change: Partial<Param>) => setP({ ...p, ...change });
  const number = isNumber(p.type), num = (x: string) => (x === "" ? undefined : Number(x));
  const at = id ? usedBy(id, draft.doc) : [];
  async function save() {
    const list = options.split(",").map((x) => x.trim()).filter(Boolean).map((x) => (number ? Number(x) : x));
    if (p.type === "choice" && list.length < 2) return "Ghi ít nhất hai lựa chọn, cách nhau bằng dấu phẩy";
    if (list.length === 1) return "Ghi ít nhất hai lựa chọn, hoặc để trống";
    if (list.some((x) => typeof x === "number" && !Number.isFinite(x))) return "Các lựa chọn phải là con số";
    const { options: was, ...rest } = p;
    const same = was && was.join(", ") === options;
    const value = filled({ ...rest, label: p.label.trim(), unit: p.unit?.trim(), ...(p.type !== "boolean" && (same || list.length) ? { options: same ? was : list } : {}) });
    return draft.save([{ section: "params", key: id ?? partKey(p.label, params), before, value: { ...value, default: p.default } }]);
  }
  const remove = () => draft.save([...Object.entries(checks).filter(([, c]) => c.left === id || c.right === id).map(([key, c]) => ({ section: "param_checks" as const, key, before: c, value: null })), { section: "params" as const, key: id!, before, value: null }]);
  return (
    <Form title={before ? `Sửa ${before.label}` : "Thêm con số"} onSave={save} onClose={onClose} onRemove={before ? remove : undefined}
      removeWarning={at.length ? `Bỏ ${before?.label}? ${at.join(", ")} đang dùng số này và sẽ báo lỗi cho tới khi sửa xong.` : `Bỏ ${before?.label}?`}>
      <Text label="Tên" value={p.label} required maxLength={120} autoFocus onChange={(label) => set({ label })} />
      <Pick label="Loại" value={p.type} options={TYPES} onChange={(t) => { const type = t as Param["type"], { min: _, max: __, unit: ___, ...rest } = p; setP({ ...rest, type, default: FIRST[type], ...(UNIT[type] ? { unit: UNIT[type] } : {}) }); setOptions(""); }} />
      {p.type === "duration" ? <Duration label="Mức ban đầu" value={String(p.default)} onChange={(x) => x && set({ default: x })} />
        : p.type === "boolean" ? <Pick label="Ban đầu là" value={String(p.default)} options={[["false", "Không"], ["true", "Có"]]} onChange={(x) => set({ default: x === "true" })} />
          : <Text label="Mức ban đầu" type={number ? "number" : p.type === "time" ? "time" : "text"} step="any" required value={String(p.default)} onChange={(x) => set({ default: number ? Number(x) : x })} hint={number && typeof p.default === "number" && p.default >= 10_000 ? say(p) : undefined} />}
      {number && <div className="two"><Text label="Không được dưới" type="number" step="any" value={String(p.min ?? "")} onChange={(x) => set({ min: num(x) })} /><Text label="Không được quá" type="number" step="any" value={String(p.max ?? "")} onChange={(x) => set({ max: num(x) })} /></div>}
      {number && p.type !== "percent" && <Text label="Đơn vị tính" value={p.unit ?? ""} maxLength={30} onChange={(unit) => set({ unit })} />}
      {p.type !== "boolean" && <Text label={p.type === "choice" ? "Các lựa chọn" : "Chỉ cho chọn trong"} value={options} onChange={setOptions} hint={`Cách nhau bằng dấu phẩy${p.type === "duration" ? ", viết như 24h, 48h hoặc 2wd là hai ngày làm việc" : ""}${p.type === "choice" ? "." : ". Để trống thì tự nhập."}`} />}
      <Pick label="Khi đổi số" value={p.apply} options={[["on_start", "Chỉ hồ sơ mới dùng số mới"], ["immediately", "Hồ sơ đang chạy cũng dùng số mới"]]} onChange={(x) => set({ apply: x as Param["apply"] })} />
      <label className="check"><input type="checkbox" checked={!!p.second_approval} onChange={(e) => set({ second_approval: e.target.checked || undefined })} />Đổi số phải có người thứ hai xác nhận</label>
      <label className="check"><input type="checkbox" checked={!!p.per_org_unit} onChange={(e) => set({ per_org_unit: e.target.checked || undefined })} />Mỗi công ty, chi nhánh đặt được số riêng</label>
      <Text label="Ghi chú" value={p.description ?? ""} maxLength={2000} onChange={(description) => set({ description })} />
    </Form>
  );
}

function CheckForm({ draft, id, onClose }: { draft: Draft; id?: string; onClose: () => void }) {
  const { params = {}, param_checks: checks = {} } = draft.doc;
  const keys = Object.keys(params), options = keys.map((k): [string, string] => [k, params[k].label]);
  const [before] = useState<ParamCheck | null>(id ? checks[id] : null);
  const [c, setC] = useState<ParamCheck>(before ?? { left: keys[0], op: "lt", right: keys[1], message: "" });
  const auto = `${params[c.left]?.label} phải ${OPS.find(([o]) => o === c.op)?.[1]} ${params[c.right]?.label}.`;
  return (
    <Form title={before ? "Sửa ràng buộc" : "Thêm ràng buộc"} onClose={onClose} onRemove={before ? () => draft.save([{ section: "param_checks", key: id!, before, value: null }]) : undefined}
      onSave={async () => (c.left === c.right ? "Chọn hai con số khác nhau" : draft.save([{ section: "param_checks", key: id ?? newKey("chk_", `${c.left} ${c.right}`, checks), before, value: { ...c, message: c.message.trim() || auto } }]))}>
      <Pick label="Con số" value={c.left} options={options} onChange={(left) => setC({ ...c, left })} />
      <Pick label="Phải" value={c.op} options={OPS} onChange={(op) => setC({ ...c, op: op as ParamCheck["op"] })} />
      <Pick label="So với" value={c.right} options={options} onChange={(right) => setC({ ...c, right })} />
      <Text label="Báo cho người đặt số" value={c.message} maxLength={300} placeholder={auto} onChange={(message) => setC({ ...c, message })} />
    </Form>
  );
}
