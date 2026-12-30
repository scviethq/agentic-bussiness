import { useEffect, useState } from "react";
import type { Filters, FilterSpec, FilterValue, Method, Row, Values, View } from "../api";
import { Block } from "../blocks/Block";
import { StartForm } from "../forms/StartForm";
import { shift } from "../format";

/** Giá trị nút mang theo: `$row.x` là cột của dòng vừa bấm, `$filters.x` là bộ lọc đang chọn. */
function carried(m: Method, filters: Filters, row: Row = {}): Values {
  return Object.fromEntries(Object.entries(m.with).flatMap(([k, v]) => {
    const [, from, name] = typeof v === "string" ? v.match(/^\$(row|filters)\.(\w+)$/) ?? [] : [];
    const got = from ? (from === "row" ? row : filters)[name] : v;
    return got === undefined || got === null ? [] : [[k, got]];
  }));
}

const openView = (m: Method, values: Values) => {
  const plain = Object.entries(values).filter(([, v]) => typeof v !== "object").map(([k, v]) => [k, String(v)]);
  window.location.hash = `#/v/${m.target}${plain.length ? `?${new URLSearchParams(plain)}` : ""}`;
};

export function ViewPage({ id, view, units, given }: { id: string; view: View; units: Record<string, string>; given: Record<string, string> }) {
  const [typed, setTyped] = useState<Filters>(() => Object.fromEntries(view.filters.map((f) => [f.key, given[f.key] ?? f.value])));
  const [asking, setAsking] = useState<{ method: Method; given: Values } | null>(null); // biểu mẫu mở bằng nút
  const [asked, setAsked] = useState(typed);
  // Gõ xong mới hỏi máy chủ.
  useEffect(() => {
    if (typed === asked) return;
    const t = setTimeout(() => setAsked(typed), 350);
    return () => clearTimeout(t);
  }, [typed, asked]);
  const put = (key: string, value: FilterValue) => setTyped((old) => ({ ...old, [key]: value }));
  const press = (m: Method, row?: Row) => {
    const values = carried(m, typed, row);
    if (m.kind === "open") return openView(m, values);
    setAsking({ method: m, given: values });
    window.scrollTo?.(0, 0);
  };
  const button = (m: Method, row?: Row) => <button key={m.key} onClick={() => press(m, row)}>{m.label}</button>;
  const toolbar = view.methods.filter((m) => m.event === "toolbar" && m.kind !== "export");
  return (
    <>
      <header className="page"><h1>{view.label}</h1>{toolbar.length > 0 && <div className="row">{toolbar.map((m) => button(m))}</div>}</header>
      {asking && <div className="panel stack"><h2>{asking.method.label}</h2><StartForm key={JSON.stringify([asking.method.key, asking.given])} view={id} method={asking.method} given={asking.given} onCancel={() => setAsking(null)} /></div>}
      {view.filters.length > 0 && (
        <div className="filters">{view.filters.map((f) => <Filter key={f.key} spec={f} value={typed[f.key]} units={units} onChange={(v) => put(f.key, v)} />)}</div>
      )}
      <div className="blocks">
        {view.blocks.map((b) => {
          const submit = b.kind === "form" ? view.methods.find((m) => m.key === b.show.submit) : undefined;
          if (submit) return <section key={b.key} className={`block ${b.size}`} aria-label={b.title ?? submit.label}>{b.title && <header><h2>{b.title}</h2></header>}<StartForm view={id} method={submit} given={given} /></section>;
          const rowed = view.methods.filter((m) => m.block === b.key && m.event === "row");
          const out = view.methods.find((m) => m.kind === "export" && m.target === b.key);
          return <Block key={b.key} view={id} spec={b} filters={asked} waiting={b.show.search_first && !Object.values(asked).some((v) => typeof v === "string" && v.trim())}
            actions={rowed.length ? (row) => rowed.map((m) => button(m, row)) : undefined} exportLabel={out?.label} name={view.label} />;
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
