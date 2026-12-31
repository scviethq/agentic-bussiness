import { useState } from "react";
import type { Bindings, DesignCatalog, Doc, Flow, InputField, Next, Step } from "../../api";
import { Pick, Text } from "./Form";
import { endLabel, fieldsOf, needed, nodeLabel, onLabel, outlets, reach, refsFor, setOutlet, sources, targets, typeLabel, type Source } from "./flow";
import { AT, Duration, Levels, partKey, plainKey, Value, type Named } from "./parts";
import { Inputs, without } from "./RuleForm";

type Props = { flow: Flow; id: string; doc: Doc; known: DesignCatalog; have: Record<string, string[]>; self?: string; onChange: (s: Step) => void };
const list = (all: Record<string, unknown>) => (Object.keys(all).length ? all : undefined);

/** Ô chọn dữ liệu. Dữ liệu đang chọn mà không còn chắc chắn có thì vẫn hiện, kèm lời nhắc. */
const choices = (all: Source[], every: Source[], type: string | undefined, now: unknown): [string, string][] => {
  const ok = refsFor(all, type, now);
  if (typeof now !== "string" || !now.startsWith("$") || ok.some(([r]) => r === now)) return ok;
  return [[now, `${every.find((s) => s.ref === now)?.label ?? now} (có đường không qua bước này)`], ...ok];
};

export function StepForm({ flow, id, doc, known, have, self, onChange }: Props) {
  const s = flow.steps[id], set = (change: Partial<Step>) => onChange(Object.fromEntries(Object.entries({ ...s, ...change }).filter(([, v]) => v !== undefined && v !== "")) as Step);
  const modules = doc.module_instances, ready = have[id] ? have : { [id]: Object.keys(flow.steps).filter((k) => k !== id && reach(flow, k).has(id)) }, all = sources(flow, id, ready, doc, known), every = sources(flow, id, { [id]: Object.keys(flow.steps) }, doc, known);
  const passed = ready[id], times = Object.entries(doc.params ?? {}).filter(([, p]) => p.type === "duration").map(([k, p]): [string, string] => [`$params.${k}`, p.label]);
  const bind = (value: Bindings | undefined, wants: Record<string, Named & { required?: boolean }>, put: (v: Bindings | undefined) => void) => <Bind value={value ?? {}} wants={wants} all={all} every={every} onChange={(v) => put(list(v) as Bindings | undefined)} />;
  const people = (now: string): [string, string][] => {
    const out: [string, string][] = [["requester", "Người bắt đầu luồng"], ["system", "Hệ thống"], ...passed.flatMap((k): [string, string][] => ({ human_task: [[`performer:${k}`, `Người làm “${nodeLabel(flow, k)}”`]], approval: [[`approver:${k}`, `Người duyệt “${nodeLabel(flow, k)}”`]] } as Record<string, [string, string][]>)[flow.steps[k]?.type] ?? [])];
    return out.some(([k]) => k === now) ? out : [[now, `Người ở bước “${nodeLabel(flow, now.split(":")[1] ?? "")}” (có đường không qua bước này)`], ...out];
  };
  const roles = Object.entries(doc.roles).map(([k, r]): [string, string] => [k, r.label]);

  return (
    <div className="stack">
      <Text label="Tên bước" value={s.name ?? ""} maxLength={120} placeholder={typeLabel(s.type)} onChange={(name) => set({ name })} />
      {s.type === "tool" && (() => {
        const tool = known.tools[s.tool!], can = Object.entries(modules).flatMap(([mid, m]) => Object.entries(known.tools).filter(([, t]) => t.module_type === m.type).map(([k, t]): [string, string] => [`${mid}|${k}`, `${m.code}: ${t.label}${t.risk === "read" ? "" : " (ghi)"}`]));
        const lists = choices(all.filter((x) => x.type === "list"), every, "list", s.for_each);
        const undo = !s.undo ? "" : typeof s.undo === "string" ? "tool" : "person";
        const swap = (x: string) => { const [module_instance_id, name] = x.split("|"), to = known.tools[name]; set({ module_instance_id, tool: name, name: s.name === tool?.label ? to.label : s.name, with: list(Object.fromEntries(Object.entries(s.with ?? {}).filter(([k]) => k in to.inputs))) as Bindings | undefined, undo: undefined }); };
        return (
          <>
            <Pick label="Làm gì" value={`${s.module_instance_id}|${s.tool}`} options={can.some(([k]) => k === `${s.module_instance_id}|${s.tool}`) ? can : [[`${s.module_instance_id}|${s.tool}`, `${s.tool} (không còn)`], ...can]} onChange={swap} />
            {(lists.length > 0 || s.for_each) && <Pick label="Làm mấy lần" value={s.for_each ?? ""} options={[["", "Một lần"], ...lists.map(([k, l]): [string, string] => [k, `Từng dòng của ${l}`])]} onChange={(for_each) => set({ for_each })} />}
            {bind(s.with, tool?.inputs ?? {}, (w) => set({ with: w }))}
            <Pick label="Ai đứng tên trong phần mềm" value={s.as!} options={people(s.as!)} onChange={(as) => set({ as })} />
            {tool?.risk !== "read" && (
              <>
                <Pick label="Hồ sơ bị hủy thì lùi bước này thế nào" value={undo} options={[["", "Không lùi"], ...(tool?.undo || undo === "tool" ? [["tool", `Tự lùi: ${known.tools[typeof s.undo === "string" ? s.undo : tool!.undo!]?.label ?? s.undo}`] as [string, string]] : []), ["person", "Giao cho người xử lý"]]}
                  onChange={(x) => set({ undo: !x ? undefined : x === "tool" ? tool!.undo : { role_id: roles[0]?.[0] ?? "", instruction: "" } })} />
                {s.undo && typeof s.undo === "object" && (() => { const u = s.undo; return <><Pick label="Giao cho" value={u.role_id} options={roles} onChange={(role_id) => set({ undo: { ...u, role_id } })} /><Text label="Hướng dẫn cách xử lý" value={u.instruction} required maxLength={500} onChange={(instruction) => set({ undo: { ...u, instruction } })} /></>; })()}
                <Pick label="Khi bị quy tắc chặn" value={s.on_blocked ?? ""} options={[["", "Chờ người xử lý"], ...targets(flow, id).map((k): [string, string] => [k, nodeLabel(flow, k)])]} onChange={(on_blocked) => set({ on_blocked })} />
              </>
            )}
          </>
        );
      })()}
      {s.type === "rule" && (
        <>
          <Pick label="Hỏi bảng nào" value={s.rule_id!} options={Object.entries(doc.rules ?? {}).filter(([k, r]) => (r.kind === "dynamic" && !r.replaces) || k === s.rule_id).map(([k, r]) => [k, r.name])}
            onChange={(rule_id) => { const input = doc.rules![rule_id].input ?? {}; set({ rule_id, with: list(Object.fromEntries(Object.entries(s.with ?? {}).filter(([k]) => k in input))) as Bindings | undefined }); }} />
          {bind(s.with, needs(doc.rules?.[s.rule_id!]?.input, known), (w) => set({ with: w }))}
        </>
      )}
      {s.type === "approval" && (() => {
        const refs = choices(all, every, "levels", s.levels), fixed = typeof s.levels !== "string", tasks = passed.filter((k) => flow.steps[k]?.type === "human_task");
        const back = s.return_to;
        return (
          <>
            {(refs.length > 0 || !fixed) && <Pick label="Ai duyệt" value={fixed ? "" : (s.levels as string)} options={[...refs, ["", "Ghi rõ từng cấp ở đây"]]} onChange={(x) => set({ levels: x || [[{ role_id: roles[0]?.[0] ?? "", at: "company" }]] })} />}
            {fixed && <Levels value={s.levels as Exclude<Step["levels"], string | undefined>} doc={doc} onChange={(levels) => set({ levels })} />}
            <Duration label="Chờ duyệt tối đa" value={s.expires_after} refs={times} onChange={(expires_after) => set({ expires_after: expires_after ?? s.expires_after })} />
            <Duration label="Nhắc lại sau mỗi" value={s.remind_every} optional onChange={(remind_every) => set({ remind_every })} />
            {(tasks.length > 0 || back) && <Pick label="Cho trả lại để sửa" value={back?.step ?? ""} options={[["", "Không, chỉ duyệt hoặc từ chối"], ...[...new Set([...tasks, ...(back ? [back.step] : [])])].map((k): [string, string] => [k, `Trả về bước “${nodeLabel(flow, k)}”`])]} onChange={(step) => set({ return_to: step ? { step, max_rounds: back?.max_rounds ?? 2 } : undefined })} />}
            {back && <Pick label="Trả lại tối đa" value={String(back.max_rounds)} options={["1", "2", "3", "4", "5"].map((n) => [n, `${n} lần`])} onChange={(n) => set({ return_to: { ...back, max_rounds: Number(n) } })} />}
          </>
        );
      })()}
      {s.type === "human_task" && (() => {
        const agents = passed.filter((k) => flow.steps[k]?.type === "agent"), duties = Object.entries(doc.roles[s.role_id!]?.duties ?? {});
        return (
          <>
            <div className="two"><Pick label="Giao cho" value={s.role_id!} options={roles} onChange={(role_id) => set({ role_id, duty_id: undefined })} /><Pick label="Người ở đâu" value={s.at ?? ""} options={[...(s.at ? [] : [["", "Bất kỳ ai giữ vai trò"] as [string, string]]), ...AT]} onChange={(at) => set({ at: at as Step["at"] })} /></div>
            {(agents.length > 0 || s.review_of) && <Pick label="Kiểm lại kết quả của AI" value={s.review_of ?? ""} options={[["", "Không"], ...[...new Set([...agents, ...(s.review_of ? [s.review_of] : [])])].map((k): [string, string] => [k, nodeLabel(flow, k)])]}
              onChange={(review_of) => set({ review_of, ...(review_of && !s.output ? { output: flow.steps[review_of].output } : {}) })} hint="Bước sau chỉ được dùng dữ liệu người đã kiểm, không dùng thẳng kết quả của AI." />}
            <Inputs legend="Người làm nhập hoặc xác nhận" value={s.output ?? {}} known={known} optional onChange={(v) => set({ output: list(v) as Record<string, InputField> | undefined })} />
            <Pick label="Mở màn hình" value={s.view_id ?? ""} options={[["", "Biểu mẫu tự tạo từ các ô trên"], ...Object.entries(doc.views ?? {}).map(([k, v]): [string, string] => [k, v.label])]} onChange={(view_id) => set({ view_id })} />
            {(duties.length > 0 || s.duty_id) && <Pick label="Là việc nào của vai trò" value={s.duty_id ?? ""} options={[["", "Không gắn"], ...duties.map(([k, d]): [string, string] => [k, d.name]), ...(s.duty_id && !duties.some(([k]) => k === s.duty_id) ? [[s.duty_id, "Việc của vai trò khác"] as [string, string]] : [])]} onChange={(duty_id) => set({ duty_id })} />}
            <Duration label="Phải xong trong" value={s.expires_after} refs={times} onChange={(expires_after) => set({ expires_after: expires_after ?? s.expires_after })} />
            <Duration label="Nhắc sau" value={s.remind_after} optional onChange={(remind_after) => set({ remind_after })} />
          </>
        );
      })()}
      {s.type === "wait_event" && (() => {
        const can = Object.entries(modules).flatMap(([mid, m]) => Object.entries(known.events).filter(([, e]) => e.module_type === m.type).map(([k, e]): [string, string] => [`${mid}|${k}`, `${m.code}: ${e.label}`]));
        const e = known.events[s.event!], fields = Object.fromEntries((e?.match ?? []).filter((k) => e.outputs[k]).map((k) => [k, { ...e.outputs[k], required: true }]));
        return (
          <>
            <Pick label="Chờ báo gì" value={`${s.module_instance_id}|${s.event}`} options={can} onChange={(x) => { const [module_instance_id, event] = x.split("|"); set({ module_instance_id, event, match: {} }); }} />
            <Bind value={s.match ?? {}} wants={fields} all={all} every={every} title="Đúng hồ sơ nào" onChange={(match) => onChange({ ...s, match })} />
            <Duration label="Chờ tối đa" value={s.expires_after} refs={times} onChange={(expires_after) => set({ expires_after: expires_after ?? s.expires_after })} />
          </>
        );
      })()}
      {s.type === "timer" && <Duration label="Chờ" value={s.wait} refs={times} onChange={(wait) => set({ wait: wait ?? s.wait })} />}
      {s.type === "agent" && (
        <>
          <Pick label="Agent nào" value={s.agent_id!} options={Object.entries(doc.agents ?? {}).filter(([k, a]) => a.kind === "workflow_step" || k === s.agent_id).map(([k, a]) => [k, a.label])} onChange={(agent_id) => set({ agent_id })} />
          <Loose title="Đưa cho AI" value={s.with ?? {}} all={all} every={every} onChange={(w) => set({ with: list(w) as Bindings | undefined })} />
          <Inputs legend="AI phải trả về" value={s.output ?? {}} known={known} onChange={(output) => { if (Object.keys(output).length) set({ output }); }} />
        </>
      )}
      {s.type === "notify" && (() => {
        const kind = typeof s.to === "string" ? s.to : "role_id" in s.to! ? "role" : "customer", customer = refsFor(all, "string").filter(([r]) => /customer/.test(r));
        const target = s.to;
        return (
          <>
            <Pick label="Gửi cho" value={kind} options={[...people(typeof target === "string" ? target : "requester").filter(([k]) => k !== "system" || target === "system"), ["role", "Mọi người giữ một vai trò"], ...(customer.length || kind === "customer" ? [["customer", "Khách hàng"] as [string, string]] : [])]}
              onChange={(x) => set({ to: x === "role" ? { role_id: roles[0]?.[0] ?? "", at: "unit" } : x === "customer" ? { customer_id: customer[0][0] } : x })} />
            {typeof target === "object" && "role_id" in target && <div className="two"><Pick label="Vai trò" value={target.role_id} options={roles} onChange={(role_id) => set({ to: { ...target, role_id } })} /><Pick label="Người ở đâu" value={target.at} options={AT} onChange={(at) => set({ to: { ...target, at: at as (typeof AT)[number][0] } })} /></div>}
            {typeof target === "object" && "customer_id" in target && <Pick label="Khách nào" value={target.customer_id} options={choices(all.filter((x) => /customer/.test(x.ref)), every, "string", target.customer_id)} onChange={(customer_id) => set({ to: { customer_id } })} />}
            <label className="field"><span>Nội dung</span><textarea rows={3} required maxLength={1000} value={s.text} onChange={(e) => onChange({ ...s, text: e.target.value })} /></label>
            <Loose title="Dữ liệu trong nội dung" value={s.with ?? {}} all={all} every={every} braces onChange={(w, added) => set({ with: list(w) as Bindings | undefined, ...(added ? { text: `${s.text} {${added}}` } : {}) })} />
          </>
        );
      })()}
      {s.type === "subflow" && (
        <>
          <Pick label="Chạy luồng" value={s.workflow_id!} options={Object.entries(doc.workflows ?? {}).filter(([k]) => k !== self).map(([k, w]) => [k, w.name])} onChange={(workflow_id) => set({ workflow_id, with: undefined })} />
          {bind(s.with, needs(doc.workflows?.[s.workflow_id!]?.start.manual?.input, known), (w) => set({ with: w }))}
        </>
      )}
      <Ways flow={flow} id={id} doc={doc} known={known} onChange={onChange} />
      <Text label="Ghi chú" value={s.description ?? ""} maxLength={2000} onChange={(description) => set({ description })} />
    </div>
  );
}

/** Đầu vào do BA khai, có tên để hiện và biết ô nào bắt buộc. */
const needs = (input: Record<string, InputField> | undefined, known: DesignCatalog) => Object.fromEntries(Object.entries(input ?? {}).map(([k, f]) => [k, { label: f.label ?? Object.values(known.tools).find((t) => t.inputs[k])?.inputs[k].label ?? plainKey(k), type: f.type, required: f.required }]));

/** Đưa dữ liệu vào từng ô mà công cụ, quy tắc hay luồng con đòi. */
function Bind({ title = "Đưa vào", value, wants, all, every, onChange }: { title?: string; value: Bindings; wants: Record<string, Named & { required?: boolean }>; all: Source[]; every: Source[]; onChange: (v: Bindings) => void }) {
  const keys = [...new Set([...Object.keys(wants), ...Object.keys(value)])];
  if (!keys.length) return null;
  const guess = (k: string, type?: string) => refsFor(all, type).find(([r]) => r.endsWith(`.${k}`))?.[0] ?? refsFor(all, type)[0]?.[0] ?? (["money", "percent", "number"].includes(type ?? "") ? 0 : type === "boolean" ? true : "");
  return (
    <fieldset className="stack tight">
      <legend>{title}</legend>
      {keys.map((k) => {
        const w = wants[k], label = w?.label ?? k;
        if (!(k in value) && !w?.required) return <div key={k}><button type="button" className="link" onClick={() => onChange({ ...value, [k]: guess(k, w?.type) })}>Thêm {label.toLowerCase()}</button></div>;
        return (
          <div key={k} className="row condition"><span>{label}</span>
            {k in value ? <Value label={label} value={value[k]} type={w?.type} refs={choices(all, every, w?.type, value[k])} onChange={(v) => onChange({ ...value, [k]: v })} />
              : <button type="button" onClick={() => onChange({ ...value, [k]: guess(k, w?.type) })}>Chọn {label.toLowerCase()}</button>}
            {!w && <span className="error small">không còn ô này</span>}
            {!w?.required && <button type="button" className="link" aria-label={`Bỏ ${label}`} onClick={() => onChange(without(value, k))}>Bỏ</button>}
          </div>
        );
      })}
    </fieldset>
  );
}

/** Dữ liệu đưa kèm, BA tự chọn bao nhiêu cũng được. */
function Loose({ title, value, all, every, braces, onChange }: { title: string; value: Bindings; all: Source[]; every: Source[]; braces?: boolean; onChange: (v: Bindings, added?: string) => void }) {
  const add = (ref: string) => { const key = partKey(ref.split(".").pop()!.replace(/_/g, " "), value); onChange({ ...value, [key]: ref }, key); };
  return (
    <fieldset className="stack tight">
      <legend>{title}</legend>
      {Object.entries(value).map(([k, v]) => (
        <div key={k} className="row"><span className="grow">{braces && <><b>{`{${k}}`}</b> là </>}{every.find((s) => s.ref === v)?.label ?? String(v)}{typeof v === "string" && v.startsWith("$") && !all.some((s) => s.ref === v) && <span className="error small"> có đường không qua bước này</span>}</span>
          <button type="button" className="link" aria-label={`Bỏ ${k}`} onClick={() => onChange(without(value, k))}>Bỏ</button></div>
      ))}
      <select aria-label={`Thêm vào ${title.toLowerCase()}`} className="fit" value="" onChange={(e) => add(e.target.value)}><option value="">Chọn dữ liệu</option>{refsFor(all, undefined).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
    </fieldset>
  );
}

/** Sau bước này đi đâu. Kéo dây trên hình cũng sửa đúng chỗ này. */
function Ways({ flow, id, doc, known, onChange }: Pick<Props, "flow" | "id" | "doc" | "known" | "onChange">) {
  const s = flow.steps[id], options = targets(flow, id).map((k): [string, string] => [k, nodeLabel(flow, k)]), [value, setValue] = useState("");
  const to = (k: string): [string, string][] => (options.some(([x]) => x === k) ? options : [[k, nodeLabel(flow, k)], ...options]);
  const split = s.next && typeof s.next === "object" ? s.next : null, fields = Object.entries(fieldsOf(flow, id, doc, known)).filter(([, n]) => !["list", "object", "levels"].includes(n.type));
  const field = split && fieldsOf(flow, id, doc, known)[split.field];
  const branch = (f: string) => {
    const old = split?.default ?? (s.next as string), bool = fieldsOf(flow, id, doc, known)[f]?.type === "boolean";
    const first = bool ? "true" : s.type === "rule" && f === "action" ? "auto" : s.type === "subflow" ? Object.keys(doc.workflows?.[s.workflow_id!]?.ends ?? {})[0] ?? "done" : "";
    onChange({ ...s, next: (!f ? old : { field: f, cases: { [first || "gia_tri"]: old }, default: old }) as Next });
  };
  const offers: [string, string][] = !split ? [] : field?.type === "boolean" ? [["true", "có"], ["false", "không"]] : s.type === "rule" && split.field === "action" ? [["auto", "tự cho qua"], ["approve", "cần duyệt"], ["reject", "từ chối"]]
    : s.type === "subflow" ? Object.keys(doc.workflows?.[s.workflow_id!]?.ends ?? {}).map((k) => [k, endLabel(doc.workflows![s.workflow_id!], k)]) : [];
  const free = offers.filter(([k]) => split && !(k in split.cases));
  const add = (k: string) => { if (split && k) onChange({ ...s, next: { ...split, cases: { ...split.cases, [k]: split.default } } }); setValue(""); };
  return (
    <fieldset className="stack tight">
      <legend>Sau bước này</legend>
      {s.next !== undefined && fields.length > 0 && <Pick label="Rẽ nhánh theo" value={split?.field ?? ""} options={[["", "Không rẽ nhánh"], ...fields.map(([k, n]): [string, string] => [k, n.label])]} onChange={branch} />}
      {outlets(s).filter((o) => o.id !== "blocked").map((o) => (
        <div key={o.id} className="row condition"><span>{o.id === "next" ? "Đi tới" : `${o.label.charAt(0).toUpperCase()}${o.label.slice(1)} thì tới`}</span>
          <select aria-label={o.id === "next" ? "Đi tới" : `${o.label} thì tới`} value={o.to} onChange={(e) => onChange(setOutlet(s, o.id, e.target.value))}>{to(o.to).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          {split && o.id.startsWith("case:") && Object.keys(split.cases).length > 1 && <button type="button" className="link" aria-label={`Bỏ nhánh ${o.label}`} onClick={() => onChange({ ...s, next: { ...split, cases: without(split.cases, o.id.slice(5)) } })}>Bỏ</button>}
          {s.type === "parallel" && s.branches!.length > 2 && <button type="button" className="link" aria-label={`Bỏ ${o.label}`} onClick={() => onChange({ ...s, branches: s.branches!.filter((b) => b !== o.to) })}>Bỏ</button>}
        </div>
      ))}
      {split && free.length > 0 && <select aria-label="Thêm nhánh" className="fit" value="" onChange={(e) => add(e.target.value)}><option value="">Thêm nhánh</option>{free.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}
      {split && !offers.length && <div className="row condition"><input aria-label="Giá trị của nhánh mới" value={value} maxLength={80} placeholder="Khi bằng…" onChange={(e) => setValue(e.target.value)} /><button type="button" disabled={!value.trim()} onClick={() => add(value.trim())}>Thêm nhánh</button></div>}
      {s.type === "parallel" && <div className="row condition"><span>Mọi nhánh xong thì tới</span><select aria-label="Mọi nhánh xong thì tới" value={s.join} onChange={(e) => onChange({ ...s, join: e.target.value })}>{to(s.join!).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>}
      {needed(flow, id).some((k) => s.type === "human_task" && !(k in (s.output ?? {}))) && <p className="error small">Bước sau đang đọc {needed(flow, id).filter((k) => !(k in (s.output ?? {}))).map((k) => plainKey(k)).join(", ")} mà bước này không có ô đó.</p>}
      {s.on && !("returned" in s.on) && s.return_to && <p className="muted small">{onLabel("returned")} thì về bước “{nodeLabel(flow, s.return_to.step)}”.</p>}
    </fieldset>
  );
}
