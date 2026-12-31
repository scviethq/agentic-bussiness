import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { api, type DesignCatalog, type Edit, type Flow, type FlowCheck, type FlowTest, type FlowTrial, type Start, type StepType } from "../../api";
import { Checks, Pick, Text } from "./Form";
import { endLabel, inOrder, insert, laneOf, nodeLabel, outlets, removeStep, setOutlet, STEP_TYPES, typeLabel, type Spot } from "./flow";
import { partKey, refsOf, When } from "./parts";
import { ScheduleFields } from "./Roles";
import { Inputs, without } from "./RuleForm";
import { StepForm } from "./StepForm";
import { readable } from "./steps";
import { TryFlow } from "./TryFlow";
import { newKey, type Draft } from "./useDraft";

const Canvas = lazy(() => import("./Canvas"));
const RESULTS: [string, string][] = [["success", "Hoàn tất"], ["stopped", "Dừng"], ["exception", "Chờ người xử lý"]];

export function FlowEditor({ slug, draft, known, id, start, test, onClose }: { slug: string; draft: Draft; known: DesignCatalog; id?: string; start: Flow; test?: string; onClose: () => void }) {
  const { doc } = draft, flows = doc.workflows ?? {}, tests = doc.tests ?? {}, layout = doc.layout ?? {};
  const [before] = useState<Flow | null>(id ? flows[id] : null);
  const [flow, setFlow] = useState(start);
  const [spots, setSpots] = useState<Record<string, Spot>>(() => Object.fromEntries(Object.entries(layout).filter(([k]) => id && k.startsWith(`${id}.`)).map(([k, p]) => [k.slice(id!.length + 1), p])));
  const [selected, setSelected] = useState<string | null>(null);
  const [trying, setTrying] = useState(!!test);
  const [trial, setTrial] = useState<FlowTrial | null>(null);
  const [check, setCheck] = useState<FlowCheck>({ have: {}, findings: [] });
  const [error, setError] = useState<string | null>(null);
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const self = id ?? "wf_moi", step = selected && flow.steps[selected] ? selected : null, end = selected && flow.ends[selected] ? selected : null;

  // Máy chủ xét sơ đồ đang sửa: chỗ nào hỏng, tới bước nào thì có dữ liệu gì.
  useEffect(() => {
    let on = true;
    const t = setTimeout(() => api.checkFlow(slug, { workflow_id: self, workflow: flow }).then((c) => { if (on) { setCheck(c); setError(null); } }, (e: Error) => { if (on) setError(e.message); }), 250);
    return () => { on = false; clearTimeout(t); };
  }, [slug, self, flow]);
  const shown = useMemo(() => ({ ...doc, workflows: { ...doc.workflows, [self]: flow } }), [doc, self, flow]);
  const wrong = useMemo(() => new Set(check.findings.flatMap((f) => { const m = f.message.match(new RegExp(`^${self}\\.([a-z0-9_]+)`)) ?? f.message.match(/\bbước ([a-z][a-z0-9_]*)/); return m ? [m[1]] : []; })), [check, self]);
  const change = (next: Flow) => { setFlow(next); setTrial(null); setTrying(false); };

  function add(after: string | null, outlet: string, type: StepType) {
    const got = insert(flow, after, outlet, type, { doc, known }, self);
    if (typeof got === "string") { setError(got); return; }
    change(got.flow);
    // Chỗ người dùng đã xếp tay thì đẩy bước mới vào ngay bên dưới, còn lại để máy tự xếp.
    if (after && spots[after]) setSpots({ ...spots, [got.key]: { x: spots[after].x + 40, y: spots[after].y + 110 } });
    setSelected(got.key);
  }
  async function save() {
    const name = flow.name.trim();
    if (!name) { setError("Đặt tên cho luồng"); return; }
    setBusy(true);
    const key = id ?? newKey("wf_", name, flows), nodes = { ...flow.steps, ...flow.ends }, edits: Edit[] = [{ section: "workflows", key, before, value: { ...flow, name } }];
    for (const [k, p] of Object.entries(spots)) if (k in flow.steps && JSON.stringify(layout[`${key}.${k}`]) !== JSON.stringify(p)) edits.push({ section: "layout", key: `${key}.${k}`, before: layout[`${key}.${k}`] ?? null, value: p });
    for (const k of Object.keys(layout)) if (id && k.startsWith(`${id}.`) && !(k.slice(id.length + 1) in flow.steps)) edits.push({ section: "layout", key: k, before: layout[k], value: null });
    // Kịch bản mẫu không giữ câu trả lời của bước đã bỏ.
    for (const [k, t] of Object.entries(tests)) {
      if (!("workflow_id" in t) || t.workflow_id !== id) continue;
      const lost = [...Object.keys(t.answers), ...(t.expect.visits ?? []), ...(t.expect.skips ?? [])].some((x) => !(x in nodes));
      const kept = (all?: string[]) => all?.filter((x) => x in nodes);
      if (lost) edits.push({ section: "tests", key: k, before: t, value: { ...t, answers: Object.fromEntries(Object.entries(t.answers).filter(([x]) => x in nodes)), expect: { ...t.expect, ...(t.expect.visits ? { visits: kept(t.expect.visits) } : {}), ...(t.expect.skips ? { skips: kept(t.expect.skips) } : {}) } } });
    }
    const bad = await draft.save(edits);
    setBusy(false);
    if (bad) setError(bad); else onClose();
  }
  const users = [...Object.values(doc.roles).flatMap((r) => Object.values(r.duties ?? {})).filter((d) => d.workflow_id === id).map((d) => `việc “${d.name}”`), ...Object.entries(flows).filter(([k, w]) => k !== id && Object.values(w.steps).some((s) => s.workflow_id === id)).map(([, w]) => `luồng “${w.name}”`), ...Object.values(doc.views ?? {}).filter((v) => Object.values(v.methods ?? {}).some((m) => m.run.workflow_id === id)).map((v) => `màn hình “${v.label}”`)];
  async function remove() {
    const bad = await draft.save([
      ...Object.entries(tests).filter(([, t]) => "workflow_id" in t && t.workflow_id === id).map(([key, t]): Edit => ({ section: "tests", key, before: t, value: null })),
      ...Object.keys(layout).filter((k) => k === id || k.startsWith(`${id}.`)).map((key): Edit => ({ section: "layout", key, before: layout[key], value: null })),
      { section: "workflows", key: id!, before, value: null }]);
    if (bad) setError(bad); else onClose();
  }
  const asker = (k: string) => { const s = flow.steps[k], m = s.module_instance_id && doc.module_instances[s.module_instance_id]; return [typeLabel(s.type), m ? `${m.code}, ${doc.systems[laneOf(s, doc)]?.name ?? ""}` : s.role_id ? doc.roles[s.role_id]?.label : ""].filter(Boolean).join(": "); };

  return (
    <form className="stack editor" aria-label={before ? `Sửa luồng ${before.name}` : "Luồng mới"} onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <div className="row"><h2 className="grow">{flow.name || "Luồng mới"}</h2>
        <button type="button" onClick={() => { setTrying(!trying); setTrial(null); }}>{trying ? "Đóng chạy thử" : "Chạy thử"}</button>
        <button className="primary" disabled={busy}>{busy ? "Đang lưu…" : "Lưu"}</button><button type="button" onClick={onClose}>Thôi</button></div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="editor-body">
        <Suspense fallback={<p className="muted">Đang vẽ…</p>}>
          <Canvas flow={flow} doc={doc} spots={spots} selected={selected} wrong={wrong} path={trial?.path ?? null} asks={trial?.asks ?? null} onSelect={setSelected} onMove={(k, p) => { if (k in flow.steps) setSpots({ ...spots, [k]: p }); }}
            onConnect={(from, outlet, to) => change({ ...flow, steps: { ...flow.steps, [from]: setOutlet(flow.steps[from], outlet, to) } })} />
        </Suspense>
        <div className="stack side">
          {trying ? <TryFlow key={test ?? "new"} slug={slug} draft={draft} known={known} flow={flow} id={before && JSON.stringify(before) === JSON.stringify(flow) ? id : undefined} from={test} onPath={setTrial} onSaved={() => { setTrying(false); setTrial(null); }} />
            : step ? (
              <section className="panel stack" aria-label={`Bước ${nodeLabel(flow, step)}`}>
                <div className="row"><h3 className="grow">{typeLabel(flow.steps[step].type)}</h3><button type="button" className="link" onClick={() => setSelected(null)}>Về cả luồng</button></div>
                <StepForm key={step} flow={flow} id={step} doc={doc} known={known} have={check.have} self={self} onChange={(s) => change({ ...flow, steps: { ...flow.steps, [step]: s } })} />
                <Adder flow={flow} after={step} onAdd={add} />
                {Object.keys(flow.steps).length > 1 && <div><button type="button" className="link" onClick={() => { change(removeStep(flow, step)); setSpots(without(spots, step)); setSelected(null); }}>Bỏ bước này</button></div>}
              </section>
            ) : end ? (
              <section className="panel stack" aria-label={`Kết thúc ${nodeLabel(flow, end)}`}>
                <div className="row"><h3 className="grow">Điểm kết thúc</h3><button type="button" className="link" onClick={() => setSelected(null)}>Về cả luồng</button></div>
                {(() => {
                  const e = flow.ends[end], put = (x: Partial<typeof e>) => change({ ...flow, ends: { ...flow.ends, [end]: Object.fromEntries(Object.entries({ ...e, ...x }).filter(([, v]) => v !== undefined && v !== "")) as typeof e } });
                  const used = Object.values(flow.steps).some((s) => s.join === end || outlets(s).some((o) => o.to === end));
                  return <>
                    <Pick label="Hồ sơ" value={e.result} options={RESULTS} onChange={(result) => put({ result: result as typeof e.result, ...(result === "exception" ? { undo: undefined } : {}) })} hint={e.result === "exception" ? "Hồ sơ dừng lại đó cho tới khi có người xem, chọn thử lại, bỏ qua hoặc hủy." : undefined} />
                    <Text label="Lời báo" value={e.message ?? ""} maxLength={300} onChange={(message) => put({ message })} />
                    {e.result !== "exception" && <label className="check"><input type="checkbox" checked={!!e.undo} onChange={(x) => put({ undo: x.target.checked || undefined })} />Lùi lại những gì luồng đã ghi vào phần mềm</label>}
                    {!used && Object.keys(flow.ends).length > 1 && <div><button type="button" className="link" onClick={() => { change({ ...flow, ends: without(flow.ends, end) }); setSelected(null); }}>Bỏ điểm này</button></div>}
                  </>;
                })()}
              </section>
            ) : (
              <section className="panel stack" aria-label="Cả luồng">
                <Text label="Tên luồng" value={flow.name} required maxLength={160} onChange={(name) => change({ ...flow, name })} />
                <Begin flow={flow} draft={draft} known={known} was={before?.start} onChange={change} />
                <Checks legend="Ai hủy được hồ sơ đang chạy" value={flow.cancel_by ?? []} options={[["requester", "Người bắt đầu luồng"], ...inOrder(flow).filter((k) => ["human_task", "approval"].includes(flow.steps[k].type)).map((k): [string, string] => [`${flow.steps[k].type === "approval" ? "approver" : "performer"}:${k}`, `Người ở bước “${nodeLabel(flow, k)}”`])]} hint="Chủ doanh nghiệp luôn hủy được."
                  onChange={(cancel_by) => { const { cancel_by: _, ...rest } = flow; change(cancel_by.length ? { ...rest, cancel_by } : rest); }} />
                <div className="stack tight"><h3>Các bước</h3>
                  <ol className="step-list">{inOrder(flow).map((k) => <li key={k}><button type="button" className="link" onClick={() => setSelected(k)}>{nodeLabel(flow, k)}</button> <span className="muted small wide">{asker(k)}</span>{wrong.has(k) && <span className="bad small"> cần sửa</span>}</li>)}</ol>
                  <Adder flow={flow} after={null} onAdd={add} />
                </div>
                <div className="stack tight"><h3>Các điểm kết thúc</h3>
                  <ul className="plain">{Object.keys(flow.ends).map((k) => <li key={k}><button type="button" className="link" onClick={() => setSelected(k)}>{endLabel(flow, k)}</button></li>)}</ul>
                  <div><button type="button" onClick={() => { const key = partKey("ket thuc", { ...flow.ends, ...flow.steps }); change({ ...flow, ends: { ...flow.ends, [key]: { result: "stopped" } } }); setSelected(key); }}>Thêm điểm kết thúc</button></div>
                </div>
                <Text label="Ghi chú" value={flow.description ?? ""} maxLength={2000} onChange={(x) => { const { description: _, ...rest } = flow; change(x ? { ...rest, description: x } : rest); }} />
                {before && (sure ? <div className="row"><span className="grow">Bỏ luồng này cùng các kịch bản mẫu?{users.length > 0 && ` Đang được dùng ở ${users.join(", ")}, những chỗ đó sẽ báo lỗi.`}</span><button type="button" onClick={() => setSure(false)}>Thôi</button><button type="button" className="primary" onClick={() => void remove()}>Bỏ hẳn</button></div>
                  : <div><button type="button" className="link" onClick={() => setSure(true)}>Bỏ luồng</button></div>)}
              </section>
            )}
          {check.findings.length > 0 && <details className="note" open><summary>{check.findings.length} chỗ phải sửa trong luồng này</summary><ul className="bullets">{check.findings.map((f, i) => <li key={i} title={f.code}>{readable(f.message, shown)}</li>)}</ul></details>}
        </div>
      </div>
    </form>
  );
}

/** Thêm một bước vào một đường ra. */
function Adder({ flow, after, onAdd }: { flow: Flow; after: string | null; onAdd: (after: string | null, outlet: string, type: StepType) => void }) {
  const s = after ? flow.steps[after] : null;
  const ways: [string, string][] = !s ? [["", `Đầu luồng, trước “${nodeLabel(flow, flow.first)}”`]] : [...outlets(s).map((o): [string, string] => [o.id, o.label ? `Khi ${o.label}, trước “${nodeLabel(flow, o.to)}”` : `Trước “${nodeLabel(flow, o.to)}”`]), ...(s.join ? [["join", `Sau khi mọi nhánh xong, trước “${nodeLabel(flow, s.join)}”`] as [string, string]] : [])];
  const [way, setWay] = useState(ways[0]?.[0] ?? ""), at = ways.some(([k]) => k === way) ? way : ways[0]?.[0] ?? "";
  return (
    <fieldset className="stack tight"><legend>{after ? "Thêm bước ở phía sau" : "Thêm bước"}</legend>
      {ways.length > 1 && <select aria-label="Chèn vào đâu" value={at} onChange={(e) => setWay(e.target.value)}>{ways.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}
      {ways.length === 1 && <span className="muted small wide">{ways[0][1]}</span>}
      <select aria-label="Loại bước mới" className="fit" value="" onChange={(e) => onAdd(after, at, e.target.value as StepType)}><option value="">Chọn loại bước</option>{STEP_TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
    </fieldset>
  );
}

/** Luồng bắt đầu thế nào. Đổi qua đổi lại thì cách khai cũ còn nguyên. */
function Begin({ flow, draft, known, was, onChange }: { flow: Flow; draft: Draft; known: DesignCatalog; was?: Start; onChange: (f: Flow) => void }) {
  const { module_instances: modules, params = {} } = draft.doc, { start } = flow, kind = Object.keys(start)[0], put = (s: Start) => onChange({ ...flow, start: s });
  const offers = Object.entries(modules).flatMap(([mid, m]) => Object.entries(known.events).filter(([, e]) => e.module_type === m.type).map(([k, e]): [string, string] => [`${mid}|${k}`, `${m.code}: ${e.label}`]));
  const event = (x: string) => { const [module_instance_id, name] = x.split("|"); return { event: { name, module_instance_id } }; };
  const pick = (k: string) => put(was && k in was ? was : k === "schedule" ? { schedule: { time: "08:00" } } : k === "event" ? event(offers[0][0]) : { [k]: {} });
  return (
    <>
      <Pick label="Bắt đầu khi" value={kind} options={[["manual", "Có người bấm"], ["assigned", "Được giao"], ["schedule", "Tới giờ theo lịch"], ...(offers.length || kind === "event" ? [["event", "Phần mềm báo có thay đổi"] as [string, string]] : [])]} onChange={pick} />
      {start.manual && <Inputs legend="Người bấm phải nhập" value={start.manual.input ?? {}} known={known} optional onChange={(input) => put({ manual: Object.keys(input).length || start.manual?.input ? { input } : {} })} />}
      {start.schedule && <ScheduleFields value={start.schedule} onChange={(schedule) => put({ schedule })} />}
      {start.event && (() => {
        const e = start.event, names = known.events[e.name]?.outputs ?? {}, refs = refsOf(Object.fromEntries(Object.entries(params).map(([k, p]) => [k, { label: p.label, type: p.type }])), "params");
        return <><Pick label="Báo gì" value={`${e.module_instance_id}|${e.name}`} options={offers} onChange={(x) => put(event(x))} />
          <fieldset className="stack tight"><legend>Chỉ bắt đầu khi</legend><When value={e.when ?? {}} names={names} refs={refs} onChange={(when) => { const { when: _, ...rest } = e; put({ event: Object.keys(when).length ? { ...rest, when } : rest }); }} /></fieldset></>;
      })()}
    </>
  );
}

export const flowTests = (all: Draft["doc"]["tests"], id: string) => Object.entries(all ?? {}).filter((t): t is [string, FlowTest] => "workflow_id" in t[1] && t[1].workflow_id === id);
