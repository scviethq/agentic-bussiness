import type { ReactNode } from "react";
import type { Row, Show } from "../api";
import { addDays, daysBetween, hour, isoDay, shortDay, show as say, status, today } from "../format";

const WEEKDAYS = ["Chủ nhật", "Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy"];
const weekday = (iso: string) => WEEKDAYS[new Date(`${iso}T00:00:00Z`).getUTCDay()];

/** Việc theo từng ngày. Tới hai tuần thì hiện cả ngày trống, dài hơn thì chỉ hiện ngày có việc. */
export function Calendar({ show, rows, range, actions }: { show: Show; rows: Row[]; range?: [string, string]; actions?: (row: Row) => ReactNode }) {
  const byDay = new Map<string, Row[]>();
  for (const r of rows) {
    const d = isoDay(String(r[show.start!]));
    byDay.set(d, [...(byDay.get(d) ?? []), r]);
  }
  const span = range ? daysBetween(...range) + 1 : 0;
  const days = range && span <= 14 ? Array.from({ length: span }, (_, i) => addDays(range[0], i)) : [...byDay.keys()].sort();
  if (!days.length) return <p className="muted">Không có việc nào.</p>;
  const now = today();
  return (
    <ol className="days">
      {days.map((d) => (
        <li key={d} className={d === now ? "now" : undefined}>
          <h3>{weekday(d)} <span>{shortDay(d)}</span>{d === now && <em>Hôm nay</em>}</h3>
          {(byDay.get(d) ?? []).map((r, i) => {
            const state = show.status ? r[show.status] : null;
            return (
              <div key={i} className={`event ${state ?? ""}`}>
                <time>{hour(String(r[show.start!]))}{show.end && r[show.end] ? `–${hour(String(r[show.end]))}` : ""}</time>
                <span>{say(r[show.title!])}</span>
                {show.person && r[show.person] ? <span className="muted">{say(r[show.person])}</span> : null}
                {state ? <span className="state">{status(String(state))}</span> : null}
                {actions && <div className="acts">{actions(r)}</div>}
              </div>
            );
          })}
          {!byDay.has(d) && <p className="muted small">Trống</p>}
        </li>
      ))}
    </ol>
  );
}
