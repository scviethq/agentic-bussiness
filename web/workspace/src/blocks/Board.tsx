import type { ReactNode } from "react";
import type { Row, Show } from "../api";
import { show as say, status } from "../format";

/** Cột dọc theo trạng thái. Trạng thái bản thiết kế không nhắc tới vẫn hiện, ở các cột cuối. */
export function Board({ show, rows, actions }: { show: Show; rows: Row[]; actions?: (row: Row) => ReactNode }) {
  const of = (r: Row) => String(r[show.column!] ?? "");
  const columns = [...new Set([...(show.column_order ?? []), ...rows.map(of)])];
  const fields = Object.entries(show.fields ?? {}).sort((a, b) => (a[1].order ?? 0) - (b[1].order ?? 0));
  return (
    <div className="scroll"><div className="board" style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(12rem, 1fr))` }}>
      {columns.map((c) => {
        const mine = rows.filter((r) => of(r) === c), name = c ? status(c) : "Chưa ghi";
        return (
          <section key={c} aria-label={name}>
            <h3>{name} <span>{mine.length}</span></h3>
            {mine.map((r, n) => (
              <article key={n}>
                <b>{say(r[show.title!])}</b>
                {fields.map(([k, f]) => <span key={k} className="small"><span className="muted">{f.label}:</span> {say(r[k], f.format)}</span>)}
                {actions && <div className="acts">{actions(r)}</div>}
              </article>
            ))}
          </section>
        );
      })}
    </div></div>
  );
}
