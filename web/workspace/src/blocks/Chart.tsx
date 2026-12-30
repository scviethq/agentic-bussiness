import type { Row, Show } from "../api";
import { compact, month, shortDay, show as say } from "../format";

const ISO = /^\d{4}-\d{2}-\d{2}/;

/** Mốc trục tròn số, khoảng bốn vạch. */
export function ticks(low: number, high: number): number[] {
  const span = high - low || 1;
  const rough = span / 4, power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= rough)!;
  const out = [];
  for (let i = Math.floor(low / step); i <= Math.ceil(high / step); i++) out.push(i * step);
  return out.length > 1 ? out : [0, step];
}

export function Chart({ show, rows }: { show: Show; rows: Row[] }) {
  const series = Object.entries(show.series!).sort((a, b) => a[1].order - b[1].order);
  const num = (r: Row, k: string) => (typeof r[k] === "number" ? (r[k] as number) : null);
  const name = (r: Row) => {
    const x = r[show.x!];
    return typeof x === "string" && ISO.test(x) ? (show.x === "month" ? month(x) : shortDay(x)) : say(x);
  };
  const stacked = show.shape === "stacked_column";
  const tops = rows.map((r) => (stacked ? series.reduce((n, [k]) => n + Math.max(num(r, k) ?? 0, 0), 0) : Math.max(...series.map(([k]) => num(r, k) ?? 0))));
  const lows = rows.map((r) => (stacked ? 0 : Math.min(...series.map(([k]) => num(r, k) ?? 0))));
  const limits = show.limit_line ? rows.map((r) => num(r, show.limit_line!)) : [];
  const marks = ticks(Math.min(0, ...lows), Math.max(0, ...tops, ...limits.map((v) => v ?? 0)));
  const low = marks[0], high = marks[marks.length - 1];
  const at = (v: number) => ((v - low) / (high - low)) * 100;
  const hasLimit = limits.some((v) => v !== null);
  const flat = show.shape === "bar", line = show.shape === "line";
  const side = flat ? "left" : "bottom", length = flat ? "width" : "height";

  const lines = line && series.map(([k], i) => {
    const pen: string[] = [];
    let up = true; // đứt nét ở chỗ không có số
    rows.forEach((r, n) => {
      const v = num(r, k);
      if (v === null) { up = true; return; }
      pen.push(`${up ? "M" : "L"}${((n + 0.5) / rows.length) * 100} ${100 - at(v)}`);
      up = false;
    });
    return <path key={k} className={`s${i + 1}`} d={pen.join("")} vectorEffect="non-scaling-stroke" />;
  });

  return (
    <figure className="chart">
      {(series.length > 1 || hasLimit) && (
        <figcaption className="legend">
          {series.map(([k, s], i) => <span key={k}><i className={`key s${i + 1}`} />{s.label}</span>)}
          {hasLimit && <span><i className="key limit" />Mức chỉ tiêu</span>}
        </figcaption>
      )}
      <div className={flat ? "plot flat" : "plot"}>
        <div className="axis" aria-hidden="true">{marks.map((m) => <span key={m} style={{ [side]: `${at(m)}%` }}>{show.format === "money" ? compact(m) : say(m, show.format)}</span>)}</div>
        <div className="area">
          {marks.map((m) => <i key={m} className={m === 0 ? "rule zero" : "rule"} style={{ [side]: `${at(m)}%` }} />)}
          {line && <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">{lines}</svg>}
          {rows.map((r, n) => {
            let base = 0;
            const said = series.map(([k, s]) => `${s.label}: ${say(r[k], show.format)}`);
            if (hasLimit) said.push(`Chỉ tiêu: ${say(limits[n], show.format)}`);
            return (
              <div key={n} className="slot" tabIndex={0} role="img" aria-label={`${name(r)}. ${said.join(". ")}`}>
                <div className={stacked ? "marks stacked" : "marks"}>
                  {series.map(([k], i) => {
                    const v = num(r, k);
                    if (v === null) return null;
                    if (line) return <i key={k} className={`dot s${i + 1}`} style={{ bottom: `${at(v)}%` }} />;
                    const from = stacked ? base : Math.min(v, 0), size = stacked ? Math.max(v, 0) : Math.abs(v);
                    if (stacked) base += size;
                    return <span key={k} className="lane"><i className={`mark s${i + 1}${v < 0 ? " under" : ""}`} style={{ [side]: `${at(from)}%`, [length]: `${at(from + size) - at(from)}%` }} /></span>;
                  })}
                  {hasLimit && limits[n] !== null && <i className="limit" style={{ [side]: `${at(limits[n]!)}%` }} />}
                </div>
                <span className="x">{name(r)}</span>
                <span className="tip" aria-hidden="true"><b>{name(r)}</b>{said.map((t) => <span key={t}>{t}</span>)}</span>
              </div>
            );
          })}
        </div>
      </div>
      <details><summary>Xem dạng bảng</summary>
        <div className="scroll"><table>
          <thead><tr><th>{show.x === "week" ? "Tuần từ" : show.x === "month" ? "Tháng" : show.x === "day" ? "Ngày" : ""}</th>{series.map(([k, s]) => <th key={k} className="num">{s.label}</th>)}{hasLimit && <th className="num">Chỉ tiêu</th>}</tr></thead>
          <tbody>{rows.map((r, n) => <tr key={n}><td>{name(r)}</td>{series.map(([k]) => <td key={k} className="num">{say(r[k], show.format)}</td>)}{hasLimit && <td className="num">{say(limits[n], show.format)}</td>}</tr>)}</tbody>
        </table></div>
      </details>
    </figure>
  );
}
