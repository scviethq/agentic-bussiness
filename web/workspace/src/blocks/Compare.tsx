import { useState } from "react";
import type { Row, Show } from "../api";
import { isNumber, show as say } from "../format";

type Pair = { left: Row | null; right: Row | null; off: string[]; state: "same" | "differs" | "left_only" | "right_only" };

/** Hai nguồn đặt cạnh nhau. Dòng chưa khớp luôn ở trên. */
export function Compare({ show, rows, more }: { show: Show; rows: Row[]; more: boolean }) {
  const pairs = rows as unknown as Pair[];
  const [all, setAll] = useState(false);
  const values = Object.entries(show.values!), keys = Object.values(show.match!);
  const wrong = pairs.filter((p) => p.state !== "same");
  const said = { same: "Khớp", differs: "Lệch số", left_only: `Thiếu ở ${show.right_label}`, right_only: `Thiếu ở ${show.left_label}` };
  const cell = (row: Row | null, field: string) => (row ? say(row[field], typeof row[field] === "number" ? "money" : "text") : "–");
  const shown = all ? pairs : wrong;
  return (
    <div className="stack tight">
      <div className="row">
        <span className="grow">{wrong.length ? <><b>{wrong.length}</b> dòng cần xem, {pairs.length - wrong.length} dòng đã khớp</> : `Cả ${pairs.length} dòng đều khớp`}{more && " (chưa tính hết)"}</span>
        {pairs.length > wrong.length && <button className="link" onClick={() => setAll(!all)}>{all ? "Chỉ xem dòng cần xem" : "Xem cả dòng đã khớp"}</button>}
      </div>
      {shown.length > 0 && (
        <div className="scroll"><table>
          <thead><tr><th>{show.left_label}</th>{values.map(([k, v]) => <th key={k} className="num">{v.label}</th>)}<th>{show.right_label}</th>{values.map(([k, v]) => <th key={k} className="num">{v.label}</th>)}<th>Kết quả</th></tr></thead>
          <tbody>
            {shown.map((p, n) => (
              <tr key={n}>
                <td data-label={show.left_label}>{keys.map((m) => cell(p.left, m.left)).join(" · ")}</td>
                {values.map(([k, v]) => <td key={k} className="num" data-label={v.label}>{cell(p.left, v.left)}</td>)}
                <td data-label={show.right_label}>{keys.map((m) => cell(p.right, m.right)).join(" · ")}</td>
                {values.map(([k, v]) => <td key={k} className={p.off.includes(k) ? "num late" : "num"} data-label={v.label}>{cell(p.right, v.right)}</td>)}
                <td data-label="Kết quả"><span className={p.state === "same" ? "badge done" : "badge stuck"}>{said[p.state]}</span></td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </div>
  );
}

/** Một hồ sơ: mỗi trường một dòng. */
export function RecordCard({ show, row }: { show: Show; row: Row }) {
  return <dl className="facts">{Object.entries(show.fields!).sort((a, b) => a[1].order - b[1].order).map(([k, c]) => <div key={k}><dt>{c.label}</dt><dd className={isNumber(c.format) ? "mono-num" : undefined}>{say(row[k], c.format)}</dd></div>)}</dl>;
}
