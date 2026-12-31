import { useEffect, useState } from "react";
import { api, type Catalog, type Conditions, type DesignCatalog, type Op, type Rule, type RuleTest, type Scalar } from "../../api";
import { Params, say } from "./Params";
import { approver, shown, sourcesOf, type Names } from "./parts";
import { RuleForm } from "./RuleForm";
import { TryRule } from "./TryRule";
import type { Draft } from "./useDraft";

type Props = { slug: string; draft: Draft; catalog: Catalog; known: DesignCatalog };
const NEW: Record<Rule["kind"], Rule> = {
  dynamic: { name: "", kind: "dynamic", apply: "on_start", input: {}, rows: [{ when: {}, then: { action: "auto" } }] },
  hard: { name: "", kind: "hard", apply: "immediately", on_tool: [], input: {}, when: {}, effect: "block", message: "" },
};
const WORD: Record<Op, string> = { gt: "trên", gte: "từ", lt: "dưới", lte: "đến", eq: "là", ne: "khác", in: "thuộc" };

/** Điều kiện viết thành câu, để đọc lướt mà không phải mở ra. */
export function sentence(when: Conditions, rule: Rule, draft: Draft, known: DesignCatalog): string {
  const { inputs, facts, calc, params } = sourcesOf(rule, draft.doc, known), names: Names = { ...inputs, ...facts, ...calc };
  const value = (x: Scalar, type?: string): string => {
    if (typeof x === "string" && x.startsWith("$")) {
      const [root, key] = x.slice(1).split("."), p = root === "params" ? draft.doc.params?.[key] : undefined;
      return p ? `${p.label.charAt(0).toLowerCase()}${p.label.slice(1)} (${say(p)})` : ({ facts, input: inputs, params } as Record<string, Names>)[root]?.[key]?.label.toLowerCase() ?? x;
    }
    return typeof x === "number" ? `${shown(x)}${type === "percent" ? "%" : type === "money" ? " đồng" : ""}` : typeof x === "boolean" ? (x ? "có" : "không") : `“${x}”`;
  };
  return Object.entries(when).flatMap(([name, c]) => Object.entries(c).map(([op, x]) => {
    const n = names[name], label = n?.label ?? name;
    if (n?.type === "boolean" && op === "eq" && typeof x === "boolean") return x ? label : `không ${label.toLowerCase()}`;
    return `${label} ${WORD[op as Op]} ${Array.isArray(x) ? x.map((y) => value(y, n?.type)).join(", ") : value(x as Scalar, n?.type)}`;
  })).join(" và ");
}

/** "tổng nợ = Số tiền còn nợ + Giá trị đơn" */
function sums(rule: Rule, draft: Draft, known: DesignCatalog): string {
  const { inputs, facts, calc, params } = sourcesOf(rule, draft.doc, known), roots: Record<string, Names> = { input: inputs, facts, params };
  const name = (x: string | number) => {
    if (typeof x === "number") return shown(x);
    const [root, key] = x.slice(1).split(".");
    return (x.startsWith("$") ? roots[root]?.[key] : { ...inputs, ...facts, ...calc }[x])?.label ?? x;
  };
  return Object.entries(rule.calc ?? {}).map(([k, c]) => {
    const [op, all] = Object.entries(c)[0];
    return `${calc[k].label} = ${all.map(name).join({ add: " + ", subtract: " − ", multiply: " × " }[op])}`;
  }).join("; ");
}

export function Rules({ slug, draft, known }: Props) {
  const { rules = {}, org_units: units, workflows = {} } = draft.doc;
  const [open, setOpen] = useState<{ id?: string; start: Rule } | null>(null);
  const [trying, setTrying] = useState<{ rule: string; test?: string } | null>(null);
  const [results, setResults] = useState<Record<string, string[]>>({});
  useEffect(() => {
    let on = true;
    api.tests(slug).then((r) => { if (on) setResults(r.results); }, () => {});
    return () => { on = false; };
  }, [slug, draft.doc]);
  const close = () => setOpen(null);
  const list = (kind: Rule["kind"]) => Object.entries(rules).filter(([, r]) => r.kind === kind);
  const tests = (id: string) => Object.entries(draft.doc.tests ?? {}).filter((t): t is [string, RuleTest] => "rule_id" in t[1] && t[1].rule_id === id);

  const card = ([id, r]: [string, Rule]) => {
    if (open?.id === id) return <RuleForm key={id} slug={slug} draft={draft} known={known} id={id} start={r} onClose={close} />;
    const asks = Object.values(workflows).filter((w) => JSON.stringify(w).includes(`"rule_id":"${id}"`)).map((w) => w.name);
    const who = (l: Rule["levels"]) => (l ?? []).map((x) => x.map((a) => approver(a, draft.doc)).join(" hoặc ")).join(", rồi ");
    const mine = tests(id), base = r.replaces && rules[r.replaces];
    return (
      <article key={id} className="panel stack tight" aria-label={r.name}>
        <div className="row"><h2 className="grow">{r.name}</h2><button className="link" aria-label={`Sửa ${r.name}`} onClick={() => setOpen({ id, start: r })}>Sửa</button></div>
        <span className="muted small wide">{[r.source && `Theo ${r.source.document}${r.source.clause ? `, điều ${r.source.clause}` : ""}`, base && `thay cho “${base.name}”`, r.org_unit_ids && `chỉ ở ${r.org_unit_ids.map((u) => units[u]?.name ?? u).join(", ")}`,
          r.effective_from && `từ ${r.effective_from.split("-").reverse().join("/")}`, r.effective_to && `đến ${r.effective_to.split("-").reverse().join("/")}`, r.kind === "dynamic" && !r.replaces && (asks.length ? `luồng ${asks.join(", ")} hỏi` : "chưa luồng nào hỏi")].filter(Boolean).join("; ")}</span>
        {r.kind === "dynamic" ? (
          <table className="decisions"><tbody>
            {r.rows!.map((row, i) => (
              <tr key={i}><td>{i === r.rows!.length - 1 ? "Còn lại" : sentence(row.when, r, draft, known)}</td>
                <td><b>{{ auto: "Tự cho qua", approve: "Xin duyệt", reject: "Từ chối" }[row.then.action] ?? row.then.action.replace(/_/g, " ")}</b>{row.then.levels?.length ? `: ${who(row.then.levels)}` : ""}
                  {row.then.values && ` ${Object.entries(row.then.values).map(([k, v]) => `${k.replace(/_/g, " ")} ${typeof v === "number" ? shown(v) : String(v)}`).join(", ")}`}</td></tr>
            ))}
          </tbody></table>
        ) : (
          <p>{[r.on_tool ?? []].flat().map((t) => known.tools[t]?.label ?? t).join(", ")}: <b>{r.effect === "block" ? "chặn" : "xin duyệt"}</b> khi {sentence(r.when!, r, draft, known).replace(/^./, (c) => c.toLowerCase())}{r.levels ? `. Người duyệt: ${who(r.levels)}` : ""}{r.waiver ? `. Cho qua từng hồ sơ: ${who([r.waiver.approvers])}` : ""}.</p>
        )}
        {r.calc && <p className="muted small wide">{sums(r, draft, known)}</p>}
        {mine.length > 0 && (
          <ul className="plain tests">
            {mine.map(([key, t]) => {
              const wrong = results[key];
              return (
                <li key={key} className="row"><span className="grow"><span className={wrong?.length ? "bad" : "ok"}>{wrong === undefined ? "Chưa chạy" : wrong.length ? "Sai" : "Đạt"}</span> {t.name}{wrong?.length ? <span className="error small wide"> {wrong.join("; ")}</span> : null}</span>
                  <button className="link" aria-label={`Mở kịch bản ${t.name}`} onClick={() => setTrying({ rule: id, test: key })}>Mở</button>
                  <button className="link" aria-label={`Bỏ kịch bản ${t.name}`} onClick={() => void draft.save([{ section: "tests", key, before: t, value: null }])}>Bỏ</button></li>
              );
            })}
          </ul>
        )}
        {trying?.rule === id ? <><TryRule key={trying.test ?? "new"} slug={slug} draft={draft} known={known} rule={r} id={id} from={trying.test} onSaved={() => setTrying(null)} /><div><button className="link" onClick={() => setTrying(null)}>Đóng phần thử</button></div></> : (
          <div className="row"><button aria-label={`Thử ${r.name}`} onClick={() => setTrying({ rule: id })}>Thử</button>
            {r.kind === "dynamic" && !r.replaces && Object.keys(units).length > 1 && <button className="link" aria-label={`Thêm mức riêng của ${r.name}`} onClick={() => setOpen({ start: { ...r, name: `${r.name}, mức riêng`.slice(0, 160), replaces: id, module_instance_ids: undefined, org_unit_ids: [] } })}>Thêm mức riêng cho chi nhánh</button>}</div>
        )}
      </article>
    );
  };
  const section = (kind: Rule["kind"], title: string, about: string, add: string) => (
    <section className="stack section">
      <h2>{title}</h2>
      <p className="muted">{about}</p>
      {list(kind).map(card)}
      {open && !open.id && open.start.kind === kind ? <RuleForm key="new" slug={slug} draft={draft} known={known} start={open.start} onClose={close} /> : <div><button onClick={() => setOpen({ start: NEW[kind] })}>{add}</button></div>}
    </section>
  );
  return (
    <>
      <Params draft={draft} />
      {section("dynamic", "Bảng quyết định", "Luồng nghiệp vụ hỏi bảng này để biết đi tiếp, xin ai duyệt, hay dừng.", "Thêm bảng quyết định")}
      {section("hard", "Quy tắc chặn", "Luôn được xét trước khi ghi vào phần mềm, dù lệnh đến từ màn hình, luồng hay AI. Doanh nghiệp không tự tắt được.", "Thêm quy tắc chặn")}
    </>
  );
}
