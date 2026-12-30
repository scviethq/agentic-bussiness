import type { ReactNode } from "react";
import type { Row, Show } from "../api";
import { addDays, day, daysBetween, isoDay, shortDay, show as say, status, today, when } from "../format";

const at = (iso: string) => Date.parse(iso.length === 10 ? `${iso}T00:00:00+07:00` : iso);
type Bar = { row: Row; from: number; to: number; lane: number; late: boolean; clash: boolean };

/** Xếp các việc của một hàng thành nhiều tầng khi chúng chồng giờ nhau. */
export function lanes(items: { row: Row; from: number; to: number; late: boolean }[]): Bar[] {
  const ends: number[] = [];
  const out = [...items].sort((a, b) => a.from - b.from).map((x) => {
    const free = ends.findIndex((e) => e <= x.from), lane = free < 0 ? ends.length : free;
    ends[lane] = x.to;
    return { ...x, lane, clash: false };
  });
  for (const x of out) x.clash = out.some((y) => y !== x && y.from < x.to && x.from < y.to);
  return out;
}

export function Gantt({ show, rows, range, actions }: { show: Show; rows: Row[]; range?: [string, string]; actions?: (row: Row) => ReactNode }) {
  const known = rows.filter((r) => !Number.isNaN(at(String(r[show.start!] ?? ""))));
  const dates = known.flatMap((r) => [r[show.start!], r[show.end!]]).filter(Boolean).map((v) => isoDay(String(v))).sort();
  const [first, last] = range ?? [dates[0], dates[dates.length - 1]];
  if (!first) return <p className="muted">Không có việc nào có giờ bắt đầu.</p>;
  const days = daysBetween(first, last) + 1, start = at(first), whole = at(addDays(last, 1)) - start;
  const pos = (t: number) => Math.min(Math.max((t - start) / whole, 0), 1) * 100;
  const names = [...new Set(known.map((r) => String(r[show.row!] ?? "")))].sort((a, b) => a.localeCompare(b, "vi"));
  const step = Math.ceil(days / 14), now = today();
  const all = names.map((name) => ({ name, bars: lanes(known.filter((r) => String(r[show.row!] ?? "") === name).map((row) => {
    const from = at(String(row[show.start!])), end = row[show.end!] ? at(String(row[show.end!])) : NaN;
    const due = show.due ? row[show.due] : null;
    return { row, from, to: Number.isNaN(end) || end <= from ? from + 3_600_000 : end, late: !!due && !Number.isNaN(end) && isoDay(String(row[show.end!])) > isoDay(String(due)) };
  })) }));
  const bars = all.flatMap((x) => x.bars), late = bars.filter((b) => b.late), clash = bars.filter((b) => b.clash);
  return (
    <div className="stack tight">
      {late.length + clash.length > 0 && <p className="late">{[late.length && `${late.length} việc xong sau hạn`, clash.length && `${clash.length} việc chồng giờ nhau`].filter(Boolean).join(", ")}</p>}
      <div className="scroll"><div className="gantt" style={{ minWidth: `${8 + Math.min(days, 14) * 5}rem` }}>
        <div className="gantt-row head"><span /><div className="lane-area">{Array.from({ length: days }, (_, i) => addDays(first, i)).map((d, i) => i % step === 0 && <span key={d} className={d === now ? "now" : undefined} style={{ left: `${(i / days) * 100}%` }}>{shortDay(d)}</span>)}</div></div>
        {all.map(({ name, bars: mine }) => (
          <div key={name} className="gantt-row">
            <b>{name || "Chưa ghi"}</b>
            <div className="lane-area" style={{ height: `${Math.max(...mine.map((b) => b.lane + 1), 1) * 2.1}rem`, backgroundSize: `${(step / days) * 100}% 100%` }}>
              {mine.map((b, n) => {
                const r = b.row, state = show.status ? String(r[show.status] ?? "") : "";
                const about = [say(r[show.title!]), `${when(String(r[show.start!]))} đến ${r[show.end!] ? when(String(r[show.end!])) : "chưa rõ"}`, state && status(state), show.due && r[show.due] && `Hạn ${day(String(r[show.due]))}`, b.late && "Xong sau hạn", b.clash && "Chồng giờ với việc khác"].filter(Boolean).join(". ");
                return <div key={n} role="img" tabIndex={0} aria-label={about} title={about} className={`bar-item ${state}${b.late ? " over" : ""}${b.clash ? " clash" : ""}`} style={{ left: `${pos(b.from)}%`, width: `${Math.max(pos(b.to) - pos(b.from), 0.6)}%`, top: `${b.lane * 2.1 + 0.2}rem` }}>{say(r[show.title!])}</div>;
              })}
            </div>
          </div>
        ))}
      </div></div>
      <details><summary>Xem dạng bảng</summary><div className="scroll"><table>
        <thead><tr><th>Việc</th><th>Ở</th><th>Bắt đầu</th><th>Kết thúc</th>{show.due && <th>Hạn</th>}{show.status && <th>Trạng thái</th>}{actions && <th><span className="hidden">Thao tác</span></th>}</tr></thead>
        <tbody>{bars.map((b, n) => <tr key={n}><td>{say(b.row[show.title!])}</td><td>{say(b.row[show.row!])}</td><td>{say(b.row[show.start!], "datetime")}</td><td>{say(b.row[show.end!], "datetime")}</td>
          {show.due && <td className={b.late ? "late" : undefined}>{say(b.row[show.due], "date")}</td>}{show.status && <td>{say(b.row[show.status], "status")}</td>}{actions && <td className="acts">{actions(b.row)}</td>}</tr>)}</tbody>
      </table></div></details>
    </div>
  );
}
