import { useState } from "react";
import type { Agent, DesignCatalog } from "../../api";
import { Checks, Form, Pick, Text } from "./Form";
import { filled, newKey, type Draft } from "./useDraft";

const KIND: [string, string][] = [["workflow_step", "Trong một bước của luồng"], ["background", "Chạy nền theo việc của vai trò"]];
const SIZE: [string, string][] = [["", "Bình thường"], ["fast", "Nhanh, rẻ"], ["strong", "Kỹ, đắt hơn"]];
const NEW: Agent = { label: "", kind: "workflow_step", instructions: "", tools: [], module_instance_ids: [], limits: { max_steps: 10 } };

/** Mỗi agent làm một việc, chỉ được đọc, và có trần số lần gọi, trần tiền. */
export function Agents({ draft, known }: { draft: Draft; known: DesignCatalog }) {
  const all = draft.doc.agents ?? {}, [open, setOpen] = useState<string | null>(null);
  return (
    <section className="stack section">
      <h2>Agent</h2>
      <p className="muted">AI chỉ được đọc bằng những công cụ chọn ở đây. Việc ghi luôn do người hoặc luồng làm.</p>
      {Object.entries(all).map(([k, a]) => (open === k ? <AgentForm key={k} draft={draft} known={known} id={k} onClose={() => setOpen(null)} /> : (
        <div key={k} className="row unit"><span className="grow">{a.label} <span className="muted small">{KIND.find(([x]) => x === a.kind)![1].toLowerCase()}</span></span><button className="link" aria-label={`Sửa agent ${a.label}`} onClick={() => setOpen(k)}>Sửa</button></div>
      )))}
      {open === "new" ? <AgentForm draft={draft} known={known} onClose={() => setOpen(null)} /> : <div><button onClick={() => setOpen("new")}>Thêm agent</button></div>}
    </section>
  );
}

function AgentForm({ draft, known, id, onClose }: { draft: Draft; known: DesignCatalog; id?: string; onClose: () => void }) {
  const { module_instances: modules, workflows = {}, roles } = draft.doc, all = draft.doc.agents ?? {}, [before] = useState<Agent | null>(id ? all[id] : null);
  const [a, setA] = useState<Agent>(before ?? NEW), set = (x: Partial<Agent>) => setA({ ...a, ...x });
  const types = new Set(a.module_instance_ids.map((m) => modules[m]?.type)), tools = Object.entries(known.tools).filter(([k, t]) => (t.risk === "read" && types.has(t.module_type)) || a.tools.includes(k)).map(([k, t]): [string, string] => [k, t.label]);
  const used = id ? [...Object.values(workflows).filter((w) => Object.values(w.steps).some((s) => s.agent_id === id)).map((w) => `luồng “${w.name}”`), ...Object.values(roles).flatMap((r) => Object.values(r.duties ?? {})).filter((d) => d.agent_id === id).map((d) => `việc “${d.name}”`)] : [];
  async function save() {
    if (!a.module_instance_ids.length) return "Chọn ít nhất một phân hệ";
    if (!a.tools.length) return "Chọn ít nhất một công cụ đọc";
    return draft.save([{ section: "agents", key: id ?? newKey("agent_", a.label, all), before, value: filled({ ...a, label: a.label.trim(), limits: filled(a.limits) }) }]);
  }
  return (
    <Form title={before ? `Sửa agent ${before.label}` : "Agent mới"} onSave={save} onClose={onClose} onRemove={before ? () => draft.save([{ section: "agents", key: id, before, value: null }]) : undefined} removeWarning={`Bỏ agent này?${used.length ? ` Đang được dùng ở ${used.join(", ")}, những chỗ đó sẽ báo lỗi.` : ""}`}>
      <Text label="Tên" value={a.label} required maxLength={80} autoFocus onChange={(label) => set({ label })} />
      <Pick label="Chạy ở đâu" value={a.kind} options={KIND} onChange={(kind) => set({ kind: kind as Agent["kind"] })} />
      <label className="field"><span>Hướng dẫn cho AI</span><textarea rows={5} required maxLength={4000} value={a.instructions} onChange={(e) => set({ instructions: e.target.value })} /></label>
      <Checks legend="Đọc ở phân hệ" value={a.module_instance_ids} options={Object.entries(modules).map(([k, m]) => [k, m.code])} onChange={(module_instance_ids) => { const left = new Set(module_instance_ids.map((m) => modules[m]?.type)); set({ module_instance_ids, tools: a.tools.filter((t) => left.has(known.tools[t]?.module_type)) }); }} />
      {tools.length > 0 && <Checks legend="Được đọc gì" value={a.tools} options={tools} onChange={(x) => set({ tools: x })} />}
      <div className="two">
        <Text label="Gọi tối đa mấy lần" type="number" min={1} max={50} required value={String(a.limits.max_steps || "")} onChange={(x) => set({ limits: { ...a.limits, max_steps: Number(x) } })} />
        <Text label="Tốn tối đa mỗi lần chạy, đồng" type="number" min={0} value={String(a.limits.max_cost_vnd ?? "")} onChange={(x) => set({ limits: { ...a.limits, max_cost_vnd: x === "" ? undefined : Number(x) } })} />
      </div>
      <Pick label="Cỡ model" value={a.model_profile === "default" ? "" : a.model_profile ?? ""} options={SIZE} onChange={(x) => set({ model_profile: (x || (before?.model_profile === "default" ? "default" : undefined)) as Agent["model_profile"] })} />
    </Form>
  );
}
