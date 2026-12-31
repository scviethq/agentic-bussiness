import { useEffect, useRef, useState } from "react";
import { api, type DesignCatalog, type Flow, type FlowTest, type FlowTrial, type InputField } from "../../api";
import { Text } from "./Form";
import { fieldsOf, GOOD, endLabel, inOrder, needed, nodeLabel, onLabel, startFields } from "./flow";
import { isNumber, plainKey, shown, sourcesOf, type Names } from "./parts";
import { filled, newKey, type Draft } from "./useDraft";

type Values = Record<string, unknown>;
type Answers = FlowTest["answers"];
type State = { input: Values; answers: Answers; facts: Record<string, Values>; params: Values };

/** Tên các ô mà luồng đọc ở từng dòng của một danh sách, để dựng dòng mẫu. */
function lineFields(flow: Flow, ref: string): string[] {
  const text = Object.values(flow.steps).filter((s) => s.for_each === ref).map((s) => JSON.stringify(s)).join();
  return [...new Set([...text.matchAll(/\$item\.([A-Za-z0-9_]+)/g)].map((m) => m[1]))];
}
const sample = (type: string, fields: string[] = []): unknown => (isNumber(type) ? 0 : type === "boolean" ? true : type === "date" ? "2027-01-04" : type === "list" ? [Object.fromEntries((fields.length ? fields : ["ma"]).map((k) => [k, `${k}-1`]))] : type === "object" ? {} : "MAU-01");
const story = (v: unknown, type?: string) => (Array.isArray(v) ? `${v.length} dòng` : typeof v === "number" ? `${shown(v)}${type === "percent" ? "%" : ""}` : typeof v === "boolean" ? (v ? "có" : "không") : v === null || v === undefined ? "trống" : typeof v === "object" ? "đã có" : String(v));

function Fields({ names, value, lines, onChange }: { names: [string, { label: string; type: string }][]; value: Values; lines: (k: string) => string[]; onChange: (v: Values) => void }) {
  return (
    <div className="two">
      {names.map(([k, n]) => {
        const v = value[k], put = (x: unknown) => onChange({ ...value, [k]: x });
        if (n.type === "boolean") return <label key={k} className="check"><input type="checkbox" checked={!!v} onChange={(e) => put(e.target.checked)} />{n.label}</label>;
        if (n.type === "object") return null;
        if (n.type === "list") return <Text key={k} label={`${n.label}, mấy dòng`} type="number" min={0} max={200} value={String(Array.isArray(v) ? v.length : 0)}
          onChange={(x) => { const now = Array.isArray(v) ? v : [], count = Math.min(200, Math.max(0, Number(x) || 0)); put(Array.from({ length: count }, (_, i) => now[i] ?? Object.fromEntries(lines(k).map((f) => [f, `${f}-${i + 1}`])))); }} />;
        return <Text key={k} label={n.label} type={isNumber(n.type) ? "number" : n.type === "date" ? "date" : "text"} step="any" value={String(v ?? "")} hint={typeof v === "number" && v >= 10_000 ? shown(v) : undefined} onChange={(x) => put(isNumber(n.type) && x !== "" ? Number(x) : x)} />;
      })}
    </div>
  );
}

/** Đi thử một tình huống: tới bước nào cần câu trả lời thì hỏi bước đó. */
export function TryFlow({ slug, draft, known, flow, id, from, onPath, onSaved }: { slug: string; draft: Draft; known: DesignCatalog; flow: Flow; id?: string; from?: string; onPath: (t: FlowTrial | null) => void; onSaved: () => void }) {
  const { doc } = draft, tests = doc.tests ?? {}, was = from ? (tests[from] as FlowTest) : null;
  const start = Object.entries(startFields(flow, known)), required = (k: string) => !!(flow.start.manual?.input?.[k] as InputField | undefined)?.required;
  const blank = (names: [string, { type: string }][], root: string): Values => Object.fromEntries(names.map(([k, n]) => [k, sample(n.type, lineFields(flow, `$${root}.${k}`))]));
  const [state, setState] = useState<State>(() => (was ? { input: was.input, answers: was.answers, facts: (was.facts ?? {}) as State["facts"], params: was.params ?? {} } : { input: blank(start.filter(([k]) => !flow.start.manual || required(k)), "start"), answers: {}, facts: {}, params: {} }));
  const [got, setGot] = useState<FlowTrial | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState(was?.name ?? "");
  const [draftAnswer, setDraftAnswer] = useState<Values>({});
  const turn = useRef(0);

  async function run(next: State) {
    const mine = ++turn.current;
    setState(next);
    setError(null);
    try {
      const t = await api.tryFlow(slug, { workflow: flow, ...next });
      if (mine !== turn.current) return;
      setGot(t);
      onPath(t);
      if (t.asks) setDraftAnswer(blank(asked(t.asks), t.asks));
    } catch (e) { if (mine === turn.current) { setGot(null); onPath(null); setError((e as Error).message); } }
  }
  useEffect(() => { if (was) void run(state); return () => { turn.current++; onPath(null); }; }, []); // eslint-disable-line

  const rule = (k: string) => doc.rules?.[flow.steps[k]?.rule_id ?? ""];
  /** Những con số phải nhập cho bước đang hỏi: chỉ những gì phần sau thật sự dùng. */
  function asked(k: string): [string, { label: string; type: string }][] {
    const s = flow.steps[k];
    if (s.type === "rule") return Object.entries(rule(k) ? sourcesOf(rule(k)!, doc, known).facts : {});
    const all: Names = fieldsOf(flow, k, doc, known);
    if (s.type === "human_task" || s.type === "agent") return Object.entries(all);
    return needed(flow, k).filter((f) => all[f]).map((f) => [f, all[f]]);
  }
  const say = (k: string, outcome: string) => {
    const good = !GOOD[flow.steps[k].type] || outcome === GOOD[flow.steps[k].type], data = Object.keys(draftAnswer).length && good && flow.steps[k].type !== "approval" ? { data: draftAnswer } : {};
    const plain = outcome === "ok" ? {} : { outcome };
    void run(flow.steps[k].type === "rule" ? { ...state, facts: { ...state.facts, [flow.steps[k].rule_id!]: draftAnswer } } : { ...state, answers: { ...state.answers, [k]: Object.keys({ ...plain, ...data }).length ? { ...plain, ...data } : { outcome: "ok" } } });
  };
  const change = (k: string) => {
    if (flow.steps[k].type === "rule") { const { [flow.steps[k].rule_id!]: _, ...facts } = state.facts; void run({ ...state, facts }); return; }
    const { [k]: _, ...answers } = state.answers;
    void run({ ...state, answers });
  };
  const ways = (k: string): string[] => {
    const s = flow.steps[k];
    if (s.type === "tool") return ["ok", "blocked"];
    if (s.type === "subflow" || s.type === "agent" || s.type === "rule") return ["ok"];
    return [...Object.keys(s.on ?? {}), ...(s.return_to ? ["returned"] : [])];
  };
  function told(k: string, data: Values): string {
    const s = flow.steps[k], names = fieldsOf(flow, k, doc, known);
    if (s.type === "rule") { const levels = (data.levels as { role_id: string }[][] | undefined) ?? []; return `${{ auto: "tự cho qua", approve: "cần duyệt", reject: "từ chối" }[String(data.action)] ?? plainKey(String(data.action))}${levels.length ? `: ${levels.map((l) => l.map((a) => doc.roles[a.role_id]?.label ?? a.role_id).join(" hoặc ")).join(", rồi ")}` : ""}`; }
    const outcome = state.answers[k]?.outcome;
    const shownData = s.type === "approval" ? [] : Object.entries(data).filter(([f]) => names[f]).map(([f, v]) => `${names[f].label.toLowerCase()} ${story(v, names[f].type)}`);
    return [outcome && onLabel(outcome), ...shownData].filter(Boolean).join(", ");
  }
  const over = got && !got.asks && !got.error && !!got.end, last = got?.path.at(-1);
  const visited = new Set(got?.path.map((p) => p.step)), auto = over ? `${flow.name}: ${got.path.filter((p) => ["human_task", "approval", "wait_event"].includes(flow.steps[p.step]?.type)).map((p) => `${nodeLabel(flow, p.step).toLowerCase()} ${onLabel(state.answers[p.step]?.outcome ?? "ok")}`).join(", ") || "chạy thẳng"}, ${endLabel(flow, got.end!).toLowerCase()}`.slice(0, 160) : "";
  async function keep() {
    if (!got?.end || !id) return;
    const real = inOrder(flow), kinds = ["approval", "human_task"], rules = new Set([...visited].map((k) => flow.steps[k]?.rule_id));
    const facts = Object.fromEntries(Object.entries(state.facts).filter(([r]) => rules.has(r)));
    const expect: FlowTest["expect"] = was && was.expect.end === got.end ? was.expect : filled({ end: got.end, visits: real.filter((k) => visited.has(k) && kinds.includes(flow.steps[k].type)), skips: real.filter((k) => !visited.has(k) && flow.steps[k].type === "approval") });
    const value: FlowTest = { ...(was?.description ? { description: was.description } : {}), name: name.trim() || auto, workflow_id: id, input: state.input, answers: Object.fromEntries(Object.entries(state.answers).filter(([k]) => visited.has(k))),
      ...(Object.keys(facts).length ? { facts } : {}), ...(Object.keys(state.params).length ? { params: state.params } : {}), expect };
    const wrong = await draft.save([{ section: "tests", key: from ?? newKey("test_", value.name, tests), before: was, value }]);
    if (wrong) setError(wrong); else onSaved();
  }

  return (
    <div className="stack try" role="group" aria-label="Chạy thử tình huống" onKeyDown={(e) => { if (e.key === "Enter" && (e.target as HTMLElement).tagName === "INPUT") e.preventDefault(); }}>
      <h3>{was ? was.name : "Chạy thử một tình huống"}</h3>
      <p className="muted small wide">Chỉ là diễn tập bằng số bạn nhập. Không đọc, không ghi vào phần mềm nào.</p>
      {start.length > 0 && <Fields names={start} value={state.input} lines={(k) => lineFields(flow, `$start.${k}`)} onChange={(input) => { setState({ ...state, input: Object.fromEntries(Object.entries(input).filter(([, v]) => v !== "")) }); setGot(null); onPath(null); }} />}
      {!got && <div><button type="button" onClick={() => void run(state)}>Chạy thử</button></div>}
      {got && (
        <ol className="story-steps">
          {got.path.map((p, i) => (
            <li key={i}><b>{nodeLabel(flow, p.step)}</b>{told(p.step, p.data) && `: ${told(p.step, p.data)}`}
              {(p.step in state.answers || (rule(p.step) && flow.steps[p.step].rule_id! in state.facts)) && <> <button type="button" className="link" aria-label={`Đổi câu trả lời ở ${nodeLabel(flow, p.step)}`} onClick={() => change(p.step)}>Đổi</button></>}</li>
          ))}
          {got.asks && (() => {
            const k = got.asks, s = flow.steps[k], names = asked(k);
            return (
              <li className="stack tight"><span><b>{nodeLabel(flow, k)}</b>: {s.type === "rule" ? "số liệu tra được là bao nhiêu?" : s.type === "approval" ? "người duyệt quyết thế nào?" : s.type === "human_task" ? "người làm nhập gì?" : "kết quả ra sao?"}</span>
                {s.type === "subflow" ? <div className="row">{Object.keys(doc.workflows?.[s.workflow_id!]?.ends ?? {}).map((e) => <button type="button" key={e} onClick={() => void run({ ...state, answers: { ...state.answers, [k]: { data: { end: e } } } })}>{endLabel(doc.workflows![s.workflow_id!], e)}</button>)}</div> : (
                  <>
                    {s.type !== "approval" && names.length > 0 && <Fields names={names} value={draftAnswer} lines={(f) => lineFields(flow, `$${k}.${f}`)} onChange={setDraftAnswer} />}
                    <div className="row">{ways(k).map((w) => <button type="button" key={w} onClick={() => say(k, w)}>{w === "ok" ? "Đi tiếp" : `${onLabel(w).charAt(0).toUpperCase()}${onLabel(w).slice(1)}`}</button>)}</div>
                  </>
                )}
              </li>
            );
          })()}
        </ol>
      )}
      {over && <p role="status"><b>{endLabel(flow, got.end!)}</b>{got.reason && `: ${got.reason}`}</p>}
      {got && !got.asks && !got.end && <p className="error" role="alert">{got.error ?? `Dừng giữa chừng${last ? ` sau bước “${nodeLabel(flow, last.step)}”` : ""}${got.reason ? `: ${got.reason}` : ""}`}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {got && <div><button type="button" className="link" onClick={() => void run({ ...state, answers: {}, facts: {} })}>Chạy lại từ đầu</button></div>}
      {over && id && (
        <>
          <Text label="Tên kịch bản" value={name} maxLength={160} placeholder={auto} onChange={setName} hint="Mỗi lần sửa, Studio tự chạy lại kịch bản này và báo nếu đi đường khác." />
          <div><button type="button" onClick={() => void keep()}>{from ? "Lưu lại kịch bản với kết quả này" : "Lưu thành kịch bản mẫu"}</button></div>
        </>
      )}
      {over && !id && <p className="muted small">Lưu luồng rồi thì lưu được tình huống này thành kịch bản mẫu.</p>}
    </div>
  );
}
