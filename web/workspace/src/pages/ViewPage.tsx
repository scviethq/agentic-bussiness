import { useEffect, useState } from "react";
import type { Filters, FilterSpec, FilterValue, View } from "../api";
import { Block } from "../blocks/Block";
import { shift } from "../format";

export function ViewPage({ id, view, units }: { id: string; view: View; units: Record<string, string> }) {
  const [typed, setTyped] = useState<Filters>(() => Object.fromEntries(view.filters.map((f) => [f.key, f.value])));
  const [asked, setAsked] = useState(typed);
  // Gõ xong mới hỏi máy chủ.
  useEffect(() => {
    if (typed === asked) return;
    const t = setTimeout(() => setAsked(typed), 350);
    return () => clearTimeout(t);
  }, [typed, asked]);
  const put = (key: string, value: FilterValue) => setTyped((old) => ({ ...old, [key]: value }));
  return (
    <>
      <header className="page"><h1>{view.label}</h1></header>
      {view.filters.length > 0 && (
        <div className="filters">{view.filters.map((f) => <Filter key={f.key} spec={f} value={typed[f.key]} units={units} onChange={(v) => put(f.key, v)} />)}</div>
      )}
      <div className="blocks">
        {view.blocks.map((b) => (
          <Block key={b.key} view={id} spec={b} filters={asked} waiting={b.show.search_first && !Object.values(asked).some((v) => typeof v === "string" && v.trim())} />
        ))}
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
