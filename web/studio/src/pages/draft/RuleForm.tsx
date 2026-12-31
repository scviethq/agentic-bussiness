import { useState } from "react";
import type { Calc, DesignCatalog, Edit, Fact, FieldType, InputField, Rule, RuleRow, Scalar } from "../../api";
import { Checks, Form, Pick, Text } from "./Form";
import { Approvers, Duration, inputName, isNumber, Levels, partKey, refsOf, sourcesOf, TYPES, Value, When } from "./parts";
import { Move, moved } from "./Screens";
import { TryRule } from "./TryRule";
import { filled, newKey, type Draft } from "./useDraft";

const ACTIONS: [string, string][] = [["auto", "Tự cho qua, không cần duyệt"], ["approve", "Xin duyệt"], ["reject", "Từ chối thẳng"]];
const CALCS: [keyof Calc, string][] = [["add", "Cộng"], ["subtract", "Trừ"], ["multiply", "Nhân"]];
const SIGN = { add: "+", subtract: "−", multiply: "×" };
const list = (x?: string | string[]) => (x === undefined ? [] : Array.isArray(x) ? x : [x]);
export const without = <T,>(all: Record<string, T> = {}, key: string): Record<string, T> => { const { [key]: _, ...left } = all; return left; };

export function RuleForm({ slug, draft, known, id, start, onClose }: { slug: string; draft: Draft; known: DesignCatalog; id?: string; start: Rule; onClose: () => void }) {
  const { doc } = draft, { rules = {}, tests = {}, module_instances: modules, org_units: units } = doc;
  const [before] = useState<Rule | null>(id ? rules[id] : null);
  const [r, setR] = useState(start);
  const set = (change: Partial<Rule>) => setR((old) => ({ ...old, ...change }));
  const hard = r.kind === "hard", { inputs, facts, calc, params } = sourcesOf(r, doc, known);
  const names = { ...inputs, ...facts, ...calc };
  const refs = [...refsOf(params, "params"), ...refsOf(facts, "facts"), ...refsOf(inputs, "input")];
  const times = Object.entries(doc.params ?? {}).filter(([, p]) => p.type === "duration").map(([k, p]): [string, string] => [`$params.${k}`, p.label]);
  const types = new Set(Object.values(modules).map((m) => m.type));
  const guards = Object.entries(known.tools).filter(([k, t]) => (t.risk !== "read" && types.has(t.module_type)) || list(r.on_tool).includes(k)).map(([k, t]): [string, string] => [k, t.label]);

  /** Quy tắc chặn chỉ xét được những gì mọi công cụ bị canh đều nhận. */
  function guard(on: string[]) {
    const all = on.flatMap((t) => (known.tools[t] ? [known.tools[t].inputs] : []));
    const input = Object.fromEntries(Object.entries(all[0] ?? {}).filter(([k]) => all.every((x) => k in x)).map(([k, f]): [string, InputField] => [k, r.input?.[k] ?? { type: (TYPES.some(([t]) => t === f.type) ? f.type : "date") as FieldType, ...(f.required ? { required: true } : {}) }]));
    const kinds = new Set(on.map((t) => t.split(".")[0])), at = r.module_instance_ids?.filter((m) => kinds.has(modules[m]?.type));
    set({ on_tool: on.length === 1 ? on[0] : on, input, module_instance_ids: at });
  }
  async function save() {
    if (hard && !list(r.on_tool).length) return "Chọn ít nhất một công cụ để canh";
    if (hard && !Object.keys(r.when ?? {}).length) return "Thêm ít nhất một điều kiện";
    if (r.effect === "require_approval" && !r.levels?.length) return "Thêm ít nhất một cấp duyệt";
    const bare = (r.rows ?? []).findIndex((x, i) => i < r.rows!.length - 1 && !Object.keys(x.when).length);
    if (bare >= 0) return `Dòng ${bare + 1} chưa có điều kiện nào`;
    const lost = (r.rows ?? []).findIndex((x) => x.then.action === "approve" && !x.then.levels?.length);
    if (lost >= 0) return `Dòng ${lost + 1} xin duyệt mà chưa ghi ai duyệt`;
    if (r.replaces && !r.org_unit_ids?.length && !r.module_instance_ids?.length) return "Chọn đơn vị dùng mức riêng này";
    const { source, input, facts: f, calc: c, ...rest } = r;
    const value = filled({ ...rest, name: r.name.trim(), message: r.message?.trim(), source: source?.document.trim() ? filled(source) : undefined }) as Rule;
    const kept = (x: object | undefined, was: object | undefined) => (x && (Object.keys(x).length || was) ? x : undefined);
    const full = filled({ ...value, input: kept(input, before?.input), facts: kept(f, before?.facts), calc: kept(c, before?.calc) } as Rule);
    if (before?.module_instance_ids && !before.module_instance_ids.length && !full.module_instance_ids) full.module_instance_ids = [];
    return draft.save([{ section: "rules", key: id ?? newKey("rule_", r.name, rules), before, value: full }]);
  }
  /** Kịch bản mẫu và mức riêng của chi nhánh không còn nghĩa gì khi quy tắc mất. */
  const gone = id ? [id, ...Object.keys(rules).filter((k) => rules[k].replaces === id)] : [];
  const remove = () => draft.save([
    ...Object.entries(tests).filter(([, t]) => "rule_id" in t && gone.includes(t.rule_id)).map(([key, t]): Edit => ({ section: "tests", key, before: t, value: null })),
    ...gone.map((key): Edit => ({ section: "rules", key, before: rules[key], value: null })),
  ]);
  const flows = id ? Object.values(doc.workflows ?? {}).filter((w) => JSON.stringify(w).includes(`"rule_id":"${id}"`)).map((w) => w.name) : [];

  return (
    <Form title={before ? `Sửa quy tắc ${before.name}` : r.replaces ? "Mức riêng" : hard ? "Quy tắc chặn mới" : "Bảng quyết định mới"} onSave={save} onClose={onClose} onRemove={before ? remove : undefined}
      removeWarning={`Bỏ quy tắc này${gone.length > 1 ? ` và ${gone.length - 1} mức riêng của nó` : ""}, cùng các kịch bản mẫu?${flows.length ? ` Luồng ${flows.join(", ")} đang hỏi nó và sẽ báo lỗi.` : ""}`}>
      <Text label="Tên quy tắc" value={r.name} required maxLength={160} autoFocus onChange={(name) => set({ name })} />
      <div className="two">
        <Text label="Theo văn bản nào" value={r.source?.document ?? ""} maxLength={200} placeholder="Quy chế bán hàng" onChange={(document) => set({ source: { ...r.source, document } })} />
        <Text label="Điều khoản" value={r.source?.clause ?? ""} maxLength={80} onChange={(clause) => set({ source: { ...r.source, document: r.source?.document ?? "", clause } })} />
      </div>
      {hard && <Checks legend="Canh khi có ai bấm hoặc luồng gọi" value={list(r.on_tool)} options={guards} onChange={guard} />}
      {!hard && <Inputs value={r.input ?? {}} known={known} locked={!!r.replaces} onChange={(input) => set({ input })} />}
      <Facts rule={r} draft={draft} known={known} times={times} onChange={(x) => set({ facts: x })} />
      <Calcs rule={r} names={{ inputs, facts, calc, params }} onChange={(x) => set({ calc: x })} />
      {hard ? (
        <>
          <h3>{r.effect === "require_approval" ? "Xin duyệt khi" : "Chặn khi"}</h3>
          <When value={r.when ?? {}} names={names} refs={refs} onChange={(when) => set({ when })} />
          <Pick label="Thì" value={r.effect!} options={[["block", "Chặn, không cho làm"], ["require_approval", "Phải có người duyệt mới làm được"]]}
            onChange={(x) => { const { levels: _, expires_after: __, ...rest } = r; setR(x === "block" ? { ...rest, effect: "block" } : { ...rest, effect: "require_approval", levels: [], expires_after: "2d" }); }} />
          {r.effect === "require_approval" && <><Levels value={r.levels ?? []} doc={doc} onChange={(levels) => set({ levels })} /><Duration label="Chờ duyệt tối đa" value={r.expires_after} refs={times} onChange={(expires_after) => set({ expires_after })} /></>}
          <Text label="Báo cho người đang làm" value={r.message ?? ""} required maxLength={300} onChange={(message) => set({ message })} />
          {(r.effect === "block" || r.waiver) && (
            <>
              <label className="check"><input type="checkbox" checked={!!r.waiver} disabled={!Object.keys(doc.roles).length} onChange={(e) => set({ waiver: e.target.checked ? { approvers: [{ role_id: Object.keys(doc.roles)[0], at: "company" }], uses: 1, expires_after: "2d" } : undefined })} />Có người được cho qua từng hồ sơ, phải ghi lý do</label>
              {r.waiver && <fieldset className="stack tight"><legend>Ai được cho qua</legend><Approvers name="cho qua" value={r.waiver.approvers} doc={doc} onChange={(approvers) => set({ waiver: { ...r.waiver!, approvers } })} /><Duration label="Chờ người cho qua tối đa" value={r.waiver.expires_after} refs={times} onChange={(x) => x && set({ waiver: { ...r.waiver!, expires_after: x } })} /></fieldset>}
            </>
          )}
        </>
      ) : <Rows value={r.rows!} names={names} refs={refs} draft={draft} onChange={(rows) => set({ rows })} />}
      <details open={!!r.replaces}>
        <summary>Áp dụng ở đâu, từ khi nào</summary>
        <div className="stack">
          <Checks legend="Chỉ cho các đơn vị" value={r.org_unit_ids ?? []} options={Object.entries(units).map(([k, u]) => [k, u.name])} hint="Không chọn gì là mọi đơn vị." onChange={(org_unit_ids) => set({ org_unit_ids })} />
          <Checks legend="Chỉ cho phân hệ" value={r.module_instance_ids ?? []} options={Object.entries(modules).filter(([k, m]) => !hard || r.module_instance_ids?.includes(k) || list(r.on_tool).some((t) => t.split(".")[0] === m.type)).map(([k, m]) => [k, m.code])} hint="Không chọn gì là mọi phân hệ." onChange={(module_instance_ids) => set({ module_instance_ids })} />
          <div className="two"><Text label="Có hiệu lực từ" type="date" value={r.effective_from ?? ""} onChange={(effective_from) => set({ effective_from })} /><Text label="Hết hiệu lực sau" type="date" value={r.effective_to ?? ""} onChange={(effective_to) => set({ effective_to })} /></div>
          {!hard && <Pick label="Khi phát hành quy tắc mới" value={r.apply} options={[["on_start", "Hồ sơ đang chạy vẫn theo quy tắc cũ"], ["immediately", "Hồ sơ đang chạy cũng theo quy tắc mới"]]} onChange={(x) => set({ apply: x as Rule["apply"] })} />}
          <Text label="Ghi chú" value={r.description ?? ""} maxLength={2000} onChange={(description) => set({ description })} />
        </div>
      </details>
      <details><summary>Thử với số đang gõ, chưa cần lưu</summary><TryRule slug={slug} draft={draft} known={known} rule={r} /></details>
    </Form>
  );
}

/** Danh sách ô dữ liệu có tên và loại. `optional`: cho chọn ô nào được để trống. */
export function Inputs({ legend = "Luồng đưa vào", value, known, locked, optional, onChange }: { legend?: string; value: Record<string, InputField>; known: DesignCatalog; locked?: boolean; optional?: boolean; onChange: (v: Record<string, InputField>) => void }) {
  const [name, setName] = useState(""), [type, setType] = useState<FieldType>("money");
  const add = () => { onChange({ ...value, [partKey(name, value)]: { type, label: name.trim(), required: true } }); setName(""); };
  return (
    <fieldset className="stack tight">
      <legend>{legend}</legend>
      {Object.entries(value).map(([k, f]) => {
        const label = inputName(k, f, known);
        return (
          <div key={k} className="row condition">
            <input aria-label={`Tên của ${label}`} value={f.label ?? label} required maxLength={80} onChange={(e) => onChange({ ...value, [k]: { ...f, label: e.target.value } })} />
            <select aria-label={`Loại của ${label}`} value={f.type} disabled={locked} onChange={(e) => onChange({ ...value, [k]: { ...f, type: e.target.value as FieldType } })}>{TYPES.map(([t, l]) => <option key={t} value={t}>{l}</option>)}</select>
            {optional && <label className="check"><input type="checkbox" aria-label={`${label} bắt buộc`} checked={!!f.required} onChange={(e) => { const { required: _, ...rest } = f; onChange({ ...value, [k]: e.target.checked ? { ...rest, required: true } : rest }); }} />bắt buộc</label>}
            {!locked && <button type="button" className="link" aria-label={`Bỏ ${label}`} onClick={() => onChange(without(value, k))}>Bỏ</button>}
          </div>
        );
      })}
      {locked ? <p className="muted small">Mức riêng dùng đúng dữ liệu của quy tắc chung.</p> : (
        <div className="row condition">
          <input aria-label="Tên dữ liệu mới" value={name} maxLength={80} placeholder="Ví dụ: Giá trị đơn" onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); if (name.trim()) add(); } }} />
          <select aria-label="Loại dữ liệu mới" value={type} onChange={(e) => setType(e.target.value as FieldType)}>{TYPES.map(([t, l]) => <option key={t} value={t}>{l}</option>)}</select>
          <button type="button" disabled={!name.trim()} onClick={add}>Thêm dữ liệu</button>
        </div>
      )}
    </fieldset>
  );
}

function Facts({ rule, draft, known, times, onChange }: { rule: Rule; draft: Draft; known: DesignCatalog; times: [string, string][]; onChange: (v: Record<string, Fact>) => void }) {
  const { module_instances: modules } = draft.doc, all = rule.facts ?? {}, { inputs, facts, params } = sourcesOf(rule, draft.doc, known);
  const [open, setOpen] = useState<string | null>(null);
  const refs = [...refsOf(inputs, "input"), ...refsOf(params, "params")];
  const offers = Object.entries(modules).flatMap(([mid, m]) => Object.entries(known.tools).filter(([, t]) => t.risk === "read" && t.module_type === m.type)
    .flatMap(([tool, t]) => Object.entries(t.outputs).filter(([, f]) => isNumber(f.type) || f.type === "boolean").map(([field, f]) => ({ key: `${mid}|${tool}|${field}`, mid, tool, field, label: `${m.code}: ${f.label} (${t.label.toLowerCase()})` }))));
  function add(key: string) {
    const x = offers.find((o) => o.key === key);
    if (!x) return;
    const bound = Object.fromEntries(Object.keys(known.tools[x.tool].inputs).filter((k) => k in inputs).map((k) => [k, `$input.${k}`]));
    const at = newKey("", x.field.replace(/_/g, " "), { ...all, ...rule.input, ...rule.calc });
    onChange({ ...all, [at]: { tool: x.tool, module_instance_id: x.mid, ...(Object.keys(bound).length ? { with: bound } : {}), field: x.field, on_missing: "block" } });
    setOpen(at);
  }
  if (rule.kind === "dynamic" && !Object.keys(all).length && rule.replaces) return null;
  return (
    <fieldset className="stack tight">
      <legend>Số liệu tự tra trong phần mềm</legend>
      {Object.entries(all).map(([k, f]) => {
        const put = (change: Partial<Fact>) => onChange({ ...all, [k]: { ...f, ...change } }), tool = known.tools[f.tool], label = facts[k].label;
        return (
          <div key={k} className="stack tight field-row">
            <div className="row"><span className="grow">{label} <span className="muted small">{modules[f.module_instance_id]?.code ?? f.module_instance_id}{f.max_age ? `, cũ tối đa ${f.max_age}` : ""}</span></span>
              <button type="button" className="link" aria-label={`${open === k ? "Thu gọn" : "Sửa"} ${label}`} onClick={() => setOpen(open === k ? null : k)}>{open === k ? "Thu gọn" : "Sửa"}</button>
              <button type="button" className="link" aria-label={`Bỏ ${label}`} onClick={() => onChange(without(all, k))}>Bỏ</button></div>
            {open === k && (
              <>
                {Object.entries(tool?.inputs ?? {}).map(([i, x]) => (i in (f.with ?? {}) || x.required ? (
                  <div key={i} className="row condition"><span>{x.label}</span><Value label={x.label} value={f.with?.[i]} type={x.type} refs={refs} onChange={(v) => put({ with: { ...f.with, [i]: v as Scalar } })} />{!x.required && <button type="button" className="link" aria-label={`Bỏ ${x.label}`} onClick={() => { const left = without(f.with, i); put({ with: Object.keys(left).length ? left : undefined }); }}>Bỏ</button>}</div>
                ) : <div key={i}><button type="button" className="link" onClick={() => put({ with: { ...f.with, [i]: i in inputs ? `$input.${i}` : x.type === "boolean" ? true : "" } })}>Lọc thêm theo {x.label.toLowerCase()}</button></div>))}
                <Pick label="Khi không lấy được số" value={f.on_missing} options={[["block", "Không cho làm"], ["exception", "Đưa hồ sơ vào hàng cần xử lý"]]} onChange={(x) => put({ on_missing: x as Fact["on_missing"] })} />
                <Duration label="Số được cũ tối đa" value={f.max_age} work={false} optional onChange={(max_age) => put({ max_age })} hint="Phải đặt khi số liệu là bản sao lấy theo chu kỳ." refs={times.filter(([t]) => f.max_age === t)} />
              </>
            )}
          </div>
        );
      })}
      <select aria-label="Thêm số liệu cần tra" value="" onChange={(e) => add(e.target.value)}><option value="">{Object.keys(all).length ? "Tra thêm số liệu" : "Chọn số liệu, nếu cần"}</option>{offers.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}</select>
    </fieldset>
  );
}

function Calcs({ rule, names, onChange }: { rule: Rule; names: ReturnType<typeof sourcesOf>; onChange: (v: Record<string, Calc>) => void }) {
  const all = rule.calc ?? {}, [name, setName] = useState("");
  const numeric = (n: { type: string }) => isNumber(n.type);
  const base = [...refsOf(names.inputs, "input", numeric), ...refsOf(names.facts, "facts", numeric), ...refsOf(names.params, "params", numeric)];
  if (!base.length && !Object.keys(all).length) return null;
  return (
    <fieldset className="stack tight">
      <legend>Phép tính</legend>
      {Object.entries(all).map(([k, c], n) => {
        const [op, args] = Object.entries(c)[0] as [keyof Calc, (string | number)[]], label = names.calc[k].label;
        const earlier = Object.keys(all).slice(0, n).map((x): [string, string] => [x, names.calc[x].label]), options = [...base, ...earlier];
        const put = (o: keyof Calc, a: (string | number)[]) => onChange({ ...all, [k]: { [o]: a } });
        return (
          <div key={k} className="row condition field-row">
            <b>{label}</b><span>=</span>
            {args.map((a, i) => (
              <span key={i} className="row condition">
                {i > 0 && <span>{SIGN[op]}</span>}
                <select aria-label={`${label}, số thứ ${i + 1}`} value={typeof a === "number" ? "" : a} onChange={(e) => put(op, args.map((x, m) => (m === i ? e.target.value || 0 : x)))}>
                  <option value="">Số cố định</option>{typeof a === "string" && !options.some(([o]) => o === a) && <option value={a}>{a in names.inputs ? names.inputs[a].label : a in names.facts ? names.facts[a].label : a}</option>}
                  {options.map(([o, l]) => <option key={o} value={o}>{l}</option>)}
                </select>
                {typeof a === "number" && <input className="value" type="number" step="any" required aria-label={`${label}, giá trị ${i + 1}`} value={a} onChange={(e) => put(op, args.map((x, m) => (m === i ? Number(e.target.value) : x)))} />}
              </span>
            ))}
            <select aria-label={`Cách tính ${label}`} value={op} onChange={(e) => put(e.target.value as keyof Calc, args)}>{CALCS.map(([o, l]) => <option key={o} value={o}>{l}</option>)}</select>
            {args.length < 4 && <button type="button" className="link" onClick={() => put(op, [...args, options[0][0]])}>Thêm số</button>}
            {args.length > 2 && <button type="button" className="link" onClick={() => put(op, args.slice(0, -1))}>Bớt số</button>}
            <button type="button" className="link" aria-label={`Bỏ phép tính ${label}`} onClick={() => onChange(without(all, k))}>Bỏ</button>
          </div>
        );
      })}
      <div className="row condition">
        <input aria-label="Tên phép tính mới" value={name} maxLength={30} placeholder="Ví dụ: Tổng nợ" onChange={(e) => setName(e.target.value)} />
        <button type="button" disabled={!name.trim()} onClick={() => { const a = base[0]?.[0] ?? 0; onChange({ ...all, [partKey(name, { ...all, ...rule.input, ...rule.facts })]: { add: [a, base[1]?.[0] ?? a] } }); setName(""); }}>Thêm phép tính</button>
      </div>
    </fieldset>
  );
}

function Rows({ value, names, refs, draft, onChange }: { value: RuleRow[]; names: Parameters<typeof When>[0]["names"]; refs: [string, string][]; draft: Draft; onChange: (v: RuleRow[]) => void }) {
  const last = value.length - 1, put = (i: number, row: RuleRow) => onChange(value.map((x, n) => (n === i ? row : x)));
  return (
    <>
      <h3>Xét từ trên xuống, dừng ở dòng đúng đầu tiên</h3>
      {value.map((row, i) => (
        <fieldset key={i} className="stack tight rule-row">
          <legend>{i === last ? "Còn lại" : `Dòng ${i + 1}`}</legend>
          {i !== last && (
            <>
              <When value={row.when} names={names} refs={refs} onChange={(when) => put(i, { ...row, when })} />
              <div className="row"><Move name={`dòng ${i + 1}`} n={i} of={last} onMove={(by) => onChange(moved(value, i, by))} /><button type="button" className="link" onClick={() => onChange(value.filter((_, n) => n !== i))}>Bỏ dòng {i + 1}</button></div>
            </>
          )}
          <Then row={row} name={i === last ? "dòng còn lại" : `dòng ${i + 1}`} draft={draft} refs={refs} onChange={(then) => put(i, { ...row, then })} />
        </fieldset>
      ))}
      <div><button type="button" onClick={() => onChange([...value.slice(0, last), { when: {}, then: { action: "approve", levels: [] } }, value[last]])}>Thêm dòng</button></div>
    </>
  );
}

function Then({ row, name, draft, refs, onChange }: { row: RuleRow; name: string; draft: Draft; refs: [string, string][]; onChange: (v: RuleRow["then"]) => void }) {
  const { then } = row, own = !ACTIONS.some(([a]) => a === then.action), [figure, setFigure] = useState("");
  function act(action: string) {
    const { levels, ...rest } = then;
    onChange({ ...rest, action, ...(action === "auto" || action === "reject" ? {} : { levels: levels ?? [] }) });
  }
  return (
    <>
      <div className="row condition"><span>thì</span>
        <select aria-label={`Kết quả ${name}`} value={own ? "own" : then.action} onChange={(e) => act(e.target.value === "own" ? "ket_qua_khac" : e.target.value)}>{ACTIONS.map(([a, l]) => <option key={a} value={a}>{l}</option>)}<option value="own">Kết quả riêng để luồng rẽ nhánh</option></select>
        {own && <input aria-label={`Tên kết quả ${name}`} required pattern="[a-z][a-z0-9_]{0,39}" title="Chữ thường không dấu, nối bằng dấu gạch dưới, ví dụ bao_gia_lai" value={then.action} onChange={(e) => onChange({ ...then, action: e.target.value })} />}
      </div>
      {then.levels && <Levels value={then.levels} doc={draft.doc} onChange={(levels) => onChange({ ...then, levels })} />}
      {Object.entries(then.values ?? {}).map(([k, v]) => (
        <div key={k} className="row condition"><span>trả ra {k.replace(/_/g, " ")}</span><Value label={`${k}, ${name}`} value={v} type="number" refs={refs} onChange={(x) => onChange({ ...then, values: { ...then.values, [k]: x } })} />
          <button type="button" className="link" aria-label={`Bỏ ${k}, ${name}`} onClick={() => { const left = without(then.values, k), { values: _, ...rest } = then; onChange(Object.keys(left).length ? { ...rest, values: left } : rest); }}>Bỏ</button></div>
      ))}
      <details><summary>Trả ra thêm con số</summary>
        <div className="row condition"><input aria-label={`Tên con số trả ra, ${name}`} value={figure} maxLength={30} placeholder="Ví dụ: Tỷ lệ hoa hồng" onChange={(e) => setFigure(e.target.value)} /><button type="button" disabled={!figure.trim()} onClick={() => { onChange({ ...then, values: { ...then.values, [partKey(figure, then.values ?? {})]: 0 } }); setFigure(""); }}>Thêm</button></div>
      </details>
    </>
  );
}
