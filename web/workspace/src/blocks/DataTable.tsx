import { Fragment, useState, type ReactNode } from "react";
import type { Row, Show } from "../api";
import { isNumber, show as say } from "../format";

export function DataTable({ show, rows, more, actions }: { show: Show; rows: Row[]; more: boolean; actions?: (row: Row) => ReactNode }) {
  const [sort, setSort] = useState<{ key: string; down: boolean } | null>(null);
  const columns = Object.entries(show.columns!).sort((a, b) => a[1].order - b[1].order);
  const compare = (a: unknown, b: unknown) => {
    if (a === b) return 0;
    if (a === null || a === undefined) return 1; // chỗ trống luôn ở cuối
    if (b === null || b === undefined) return -1;
    return (sort!.down ? -1 : 1) * (typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b), "vi"));
  };
  const sorted = sort ? [...rows].sort((a, b) => compare(a[sort.key], b[sort.key])) : rows;
  const groups = show.group_by ? [...new Set(sorted.map((r) => r[show.group_by!]))] : [null];
  const press = (key: string) => setSort((old) => (old?.key !== key ? { key, down: isNumber(show.columns![key].format) } : { key, down: !old.down }));
  const total = (key: string) => rows.reduce((n, r) => n + (typeof r[key] === "number" ? (r[key] as number) : 0), 0);
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>{columns.map(([k, c]) => (
            <th key={k} className={isNumber(c.format) ? "num" : undefined} aria-sort={sort?.key === k ? (sort.down ? "descending" : "ascending") : undefined}>
              <button className="sort" onClick={() => press(k)}>{c.label}<span aria-hidden="true">{sort?.key === k ? (sort.down ? " ↓" : " ↑") : ""}</span></button>
            </th>
          ))}{actions && <th><span className="hidden">Thao tác</span></th>}</tr>
        </thead>
        <tbody>
          {groups.map((g, i) => (
            <Fragment key={i}>
              {show.group_by && <tr className="group-row"><th colSpan={columns.length + (actions ? 1 : 0)}>{say(g, show.columns![show.group_by]?.format)}</th></tr>}
              {sorted.filter((r) => !show.group_by || r[show.group_by] === g).map((r, n) => (
                <tr key={n}>{columns.map(([k, c]) => (
                  <td key={k} className={isNumber(c.format) ? "num" : undefined} data-label={c.label}>
                    {c.format === "status" && r[k] ? <span className={`badge ${String(r[k])}`}>{say(r[k], "status")}</span> : say(r[k], c.format)}
                  </td>
                ))}{actions && <td className="acts">{actions(r)}</td>}</tr>
              ))}
            </Fragment>
          ))}
        </tbody>
        {/* Chưa tải hết dòng thì tổng sẽ sai, nên không hiện. */}
        {!more && columns.some(([, c]) => c.total) && (
          <tfoot><tr>{columns.map(([k, c], i) => <td key={k} className={isNumber(c.format) ? "num" : undefined} data-label={c.total ? `Tổng ${c.label.toLowerCase()}` : undefined}>{c.total ? say(total(k), c.format) : i === 0 ? "Tổng" : ""}</td>)}{actions && <td />}</tr></tfoot>
        )}
      </table>
    </div>
  );
}
