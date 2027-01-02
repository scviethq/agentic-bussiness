import { useEffect, useState } from "react";
import type { Filters, FilterSpec, FilterValue, Method, Row, Values, View } from "../api";
import { Block } from "../blocks/Block";
import type { Drop } from "../blocks/Gantt";
import { StartForm } from "../forms/StartForm";
import { WriteForm } from "../forms/WriteForm";
import { day, shift } from "../format";

/** Giá trị nút mang theo: `$row.x` là cột của dòng vừa bấm, `$filters.x` là bộ lọc đang chọn, `$event.x` là nơi vừa thả. */
function carried(m: Method, filters: Filters, row: Row = {}, to?: Drop): Values {
  const all: Record<string, Record<string, unknown>> = { row, filters, event: to ?? {} };
  return Object.fromEntries(Object.entries(m.with).flatMap(([k, v]) => {
    const [, from, name] = typeof v === "string" ? v.match(/^\$(row|filters|event)\.(\w+)$/) ?? [] : [];
    const got = from ? all[from][name] : v;
    return got === undefined || got === null ? [] : [[k, got]];
  }));
}

const openView = (m: Method, values: Values) => {
  const plain = Object.entries(values).filter(([, v]) => typeof v !== "object").map(([k, v]) => [k, String(v)]);
  window.location.hash = `#/v/${m.target}${plain.length ? `?${new URLSearchParams(plain)}` : ""}`;
};

/** Câu BA soạn sẵn kèm bộ lọc đang chọn. Chỉ điền vào ô hỏi, người dùng xem lại rồi tự gửi. */
const askAi = (m: Method, view: View, values: Values) => {
  const said = (v: unknown) => (Array.isArray(v) ? v.map((x) => day(String(x))).join(" đến ") : String(v));
  const more = Object.entries(values).map(([k, v]) => {
    const name = String(m.with[k]).match(/^\$filters\.(\w+)$/)?.[1];
    return `${name ? `${view.filters.find((f) => f.key === name)?.label ?? name}: ` : ""}${said(v)}`;
  });
  window.location.hash = `#/ai?${new URLSearchParams({ hoi: `${m.target}${more.length ? ` (${more.join("; ")})` : ""}` })}`;
};

export function ViewPage({ id, view, units, given }: { id: string; view: View; units: Record<string, string>; given: Record<string, string> }) {
  const [typed, setTyped] = useState<Filters>(() => Object.fromEntries(view.filters.map((f) => [f.key, given[f.key] ?? f.value])));
  const [done, setDone] = useState<{ label: string; times: number }>({ label: "", times: 0 }); // việc vừa ghi xong, và số lần đã ghi
  const [asking, setAsking] = useState<{ method: Method; given: Values; about?: string; known?: Record<string, string[]> } | null>(null); // biểu mẫu mở bằng nút
  const [asked, setAsked] = useState(typed);
  // Gõ xong mới hỏi máy chủ.
  useEffect(() => {
    if (typed === asked) return;
    const t = setTimeout(() => setAsked(typed), 350);
    return () => clearTimeout(t);
  }, [typed, asked]);
  const put = (key: string, value: FilterValue) => setTyped((old) => ({ ...old, [key]: value }));
  const press = (m: Method, row?: Row, to?: Drop) => {
    const values = carried(m, typed, row, to);
    if (m.kind === "open") return openView(m, values);
    if (m.kind === "ask") return askAi(m, view, values);
    const title = view.blocks.find((b) => b.key === m.block)?.show.title; // đang làm với dòng nào
    const machines = Object.entries(m.with).filter(([, v]) => v === "$event.row").map(([k]) => [k, to?.rows ?? []]);
    setDone((d) => ({ ...d, label: "" }));
    setAsking({ method: m, given: values, about: row && title ? String(row[title] ?? "") : undefined, known: Object.fromEntries(machines) });
    window.scrollTo?.(0, 0);
  };
  const button = (m: Method, row?: Row) => <button key={m.key} onClick={() => press(m, row)}>{m.label}</button>;
  const toolbar = view.methods.filter((m) => m.event === "toolbar" && m.kind !== "export");
  return (
    <>
      <header className="page"><h1>{view.label}</h1>{toolbar.length > 0 && <div className="row">{toolbar.map((m) => button(m))}</div>}</header>
      {asking && <div className="panel stack"><h2>{asking.method.label}{asking.about && ` ${asking.about}`}</h2>
        {asking.method.kind === "write"
          ? <WriteForm key={JSON.stringify([asking.method.key, asking.given])} view={id} method={asking.method} given={asking.given} known={asking.known} onCancel={() => setAsking(null)}
            onDone={() => { setDone({ label: `${asking.method.label}${asking.about ? ` ${asking.about}` : ""}: đã ghi xong.`, times: done.times + 1 }); setAsking(null); }} />
          : <StartForm key={JSON.stringify([asking.method.key, asking.given])} view={id} method={asking.method} given={asking.given} onCancel={() => setAsking(null)} />}</div>}
      {done.label && <p className="note" role="status">{done.label}</p>}
      {view.filters.length > 0 && (
        <div className="filters">{view.filters.map((f) => <Filter key={f.key} spec={f} value={typed[f.key]} units={units} onChange={(v) => put(f.key, v)} />)}</div>
      )}
      <div className="blocks">
        {view.blocks.map((b) => {
          const submit = b.kind === "form" ? view.methods.find((m) => m.key === b.show.submit) : undefined;
          if (submit) return <section key={b.key} className={`block ${b.size}`} aria-label={b.title ?? submit.label}>{b.title && <header><h2>{b.title}</h2></header>}<StartForm view={id} method={submit} given={given} /></section>;
          const rowed = view.methods.filter((m) => m.block === b.key && m.event === "row");
          const move = view.methods.find((m) => m.block === b.key && m.event === "drag");
          const out = view.methods.find((m) => m.kind === "export" && m.target === b.key);
          return <Block key={b.key} view={id} spec={b} filters={asked} waiting={b.show.search_first && !Object.values(asked).some((v) => typeof v === "string" && v.trim())}
            actions={rowed.length ? (row) => rowed.map((m) => button(m, row)) : undefined} exportLabel={out?.label} name={view.label} fresh={done.times}
            drag={move && { label: move.label, onDrop: (row, to) => press(move, row, to) }} />;
        })}
      </div>
    </>
  );
}

function Filter({ spec, value, units, onChange }: { spec: FilterSpec; value: FilterValue; units: Record<string, string>; onChange: (v: FilterValue) => void }) {
  if (spec.type === "date_range" && Array.isArray(value)) {
    const [a, b] = value;
    return (
      <fieldset className="range">
        <legend>{spec.label}</legend>
        <button type="button" aria-label="Kỳ trước" onClick={() => onChange(shift(value, -1))}>‹</button>
        <input type="date" aria-label="Từ ngày" value={a} max={b} onChange={(e) => e.target.value && onChange([e.target.value, e.target.value > b ? e.target.value : b])} />
        <span aria-hidden="true">–</span>
        <input type="date" aria-label="Đến ngày" value={b} min={a} onChange={(e) => e.target.value && onChange([e.target.value < a ? e.target.value : a, e.target.value])} />
        <button type="button" aria-label="Kỳ sau" onClick={() => onChange(shift(value, 1))}>›</button>
      </fieldset>
    );
  }
  const text = typeof value === "string" ? value : "";
  const options = spec.type === "org_unit" ? Object.entries(units) : spec.type === "choice" ? (spec.options ?? []).map((o) => [o, o]) : null;
  return (
    <label className="field">
      <span>{spec.label}</span>
      {options ? (
        <select value={text} onChange={(e) => onChange(e.target.value || null)}>
          <option value="">Tất cả</option>
          {options.map(([k, name]) => <option key={k} value={k}>{name}</option>)}
        </select>
      ) : <input type={spec.type === "date" || spec.type === "month" ? "date" : "search"} maxLength={200} value={text} onChange={(e) => onChange(e.target.value || null)} />}
    </label>
  );
}
