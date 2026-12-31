import { useState } from "react";
import { api, type DesignCatalog, type Rule, type RuleTest, type RuleTrial } from "../../api";
import { Text } from "./Form";
import { isNumber, shown, sourcesOf } from "./parts";
import { say } from "./Params";
import { filled, newKey, type Draft } from "./useDraft";

type Values = Record<string, unknown>;
const ACTION: Record<string, string> = { auto: "Tự cho qua", reject: "Từ chối" };

/** Câu trả lời của quy tắc, viết cho người đọc. */
export function answer(t: RuleTrial, rule: Rule, doc: Draft["doc"]): string {
  if (rule.kind === "hard") return !t.triggered ? "Cho làm" : rule.effect === "require_approval" ? "Phải xin duyệt" : "Chặn";
  const who = t.levels.map((l) => l.map((r) => doc.roles[r]?.label ?? r).join(" hoặc ")).join(", rồi ");
  const said = ACTION[t.action!] ?? (t.action === "approve" ? "" : t.action!.replace(/_/g, " "));
  const figures = Object.entries(t.values).map(([k, v]) => `${k.replace(/_/g, " ")} ${typeof v === "number" ? shown(v) : String(v)}`);
  return [[said, who && `${who} duyệt`].filter(Boolean).join(", "), ...figures].join("; ");
}

/** Các con số cần nhập để hỏi thử quy tắc: chỉ những số quy tắc thật sự xét. */
function asked(rule: Rule, doc: Draft["doc"], known: DesignCatalog) {
  const { inputs, facts } = sourcesOf(rule, doc, known), text = JSON.stringify([rule.rows, rule.when, rule.calc]);
  const seen = (k: string, root: string) => text.includes(`"${k}"`) || text.includes(`"$${root}.${k}"`);
  return { inputs: Object.entries(inputs).filter(([k]) => seen(k, "input")), facts: Object.entries(facts).filter(([k]) => seen(k, "facts")), params: Object.entries(doc.params ?? {}).filter(([k]) => text.includes(`"$params.${k}"`)) };
}

export function TryRule({ slug, draft, known, rule, id, from, onSaved }: { slug: string; draft: Draft; known: DesignCatalog; rule: Rule; id?: string; from?: string; onSaved?: () => void }) {
  const { doc } = draft, tests = doc.tests ?? {}, was = from ? (tests[from] as RuleTest) : null;
  const need = asked(rule, doc, known);
  const [input, setInput] = useState<Values>(was?.input ?? {});
  const [facts, setFacts] = useState<Values>(was?.facts ?? {});
  const [params, setParams] = useState<Values>(was?.params ?? {});
  const [got, setGot] = useState<RuleTrial | null>(null);
  const [name, setName] = useState(was?.name ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [full, setFull] = useState<{ input: Values; facts: Values } | null>(null);
  const flags = (all: [string, { type: string }][], v: Values): Values => ({ ...Object.fromEntries(all.filter(([, n]) => n.type === "boolean").map(([k]) => [k, false])), ...v });

  async function ask() {
    setBusy(true);
    setError(null);
    const body = { input: flags(need.inputs, input), facts: flags(need.facts, facts) };
    try { setGot(await api.tryRule(slug, { rule, ...body, params })); setFull(body); } catch (e) { setGot(null); setError((e as Error).message); }
    setBusy(false);
  }
  const labels = Object.fromEntries([...need.inputs, ...need.facts].map(([k, n]) => [k, n.label]));
  const said = got && !got.missing && !got.error ? answer(got, rule, doc) : null;
  const auto = said ? `${[...need.inputs, ...need.facts].flatMap(([k, n]) => { const v = { ...full?.input, ...full?.facts }[k]; return typeof v === "number" ? [`${n.label.toLowerCase()} ${shown(v)}${n.type === "percent" ? "%" : ""}`] : v === true ? [n.label.toLowerCase()] : []; }).join(", ")}: ${said}` : "";
  const title = (auto.charAt(0).toUpperCase() + auto.slice(1)).slice(0, 160);
  async function keep() {
    if (!got || !full || !id) return;
    const expect: RuleTest["expect"] = rule.kind === "hard" ? { triggered: got.triggered! } : filled({ action: got.action!, levels: got.levels, values: Object.keys(got.values).length ? got.values : undefined });
    const value: RuleTest = { ...(was?.description ? { description: was.description } : {}), name: name.trim() || title, rule_id: id, input: full.input, ...(Object.keys(full.facts).length ? { facts: full.facts } : {}), ...(Object.keys(params).length ? { params } : {}), expect };
    const wrong = await draft.save([{ section: "tests", key: from ?? newKey("test_", value.name, tests), before: was, value }]);
    if (wrong) setError(wrong); else onSaved?.();
  }
  const box = (k: string, label: string, type: string, all: Values, put: (v: Values) => void, hint?: string) => (
    type === "boolean" ? <label key={k} className="check"><input type="checkbox" checked={!!all[k]} onChange={(e) => { put({ ...all, [k]: e.target.checked }); setGot(null); }} />{label}</label>
      : <Text key={k} label={label} type={isNumber(type) ? "number" : type === "date" ? "date" : "text"} step="any" value={String(all[k] ?? "")} placeholder={hint}
        hint={typeof all[k] === "number" && (all[k] as number) >= 10_000 ? shown(all[k] as number) : undefined}
        onChange={(x) => { const { [k]: _, ...left } = all; put(x === "" ? left : { ...all, [k]: isNumber(type) ? Number(x) : x }); setGot(null); }} />
  );
  return (
    <div className="stack try" role="group" aria-label="Thử quy tắc" onKeyDown={(e) => { if (e.key === "Enter" && (e.target as HTMLElement).tagName === "INPUT") { e.preventDefault(); void ask(); } }}>
      <div className="two">
        {need.inputs.map(([k, n]) => box(k, n.label, n.type, input, setInput))}
        {need.facts.map(([k, n]) => box(k, n.label, n.type, facts, setFacts))}
      </div>
      {need.params.length > 0 && <details><summary>Thử với con số khác của doanh nghiệp</summary><div className="two">{need.params.map(([k, p]) => box(k, p.label, p.type, params, setParams, say(p)))}</div></details>}
      <div className="row">
        <button type="button" disabled={busy} onClick={() => void ask()}>{busy ? "Đang tính…" : "Thử"}</button>
        {said && <b role="status">{said}</b>}
        {got?.missing && <span className="error" role="alert">Còn thiếu {labels[got.missing]?.toLowerCase() ?? got.missing}</span>}
        {(got?.error ?? error) && <span className="error" role="alert">{got?.error ?? error}</span>}
      </div>
      {said && id && (
        <>
          <Text label="Tên kịch bản" value={name} maxLength={160} placeholder={title} onChange={setName} hint="Mỗi lần sửa, Studio tự chạy lại kịch bản này và báo nếu kết quả khác đi." />
          <div><button type="button" onClick={() => void keep()}>{from ? "Lưu lại kịch bản với kết quả này" : "Lưu thành kịch bản mẫu"}</button></div>
        </>
      )}
    </div>
  );
}
