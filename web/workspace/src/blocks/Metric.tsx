import type { Row, Show } from "../api";
import { show as say, vn } from "../format";

export function Metric({ show, row }: { show: Show; row: Row }) {
  const value = row[show.value!], target = show.target ? row[show.target] : undefined, before = show.compare_to ? row[show.compare_to] : undefined;
  const share = typeof value === "number" && typeof target === "number" && target > 0 ? value / target : null;
  return (
    <div className="metric">
      <strong>{say(value, show.format)}</strong>
      {share !== null && (
        <>
          <div className="meter" role="img" aria-label={`Đạt ${vn(Math.round(share * 100))}% chỉ tiêu`}><i style={{ width: `${Math.min(share, 1) * 100}%` }} /></div>
          <span className="muted">Đạt {vn(Math.round(share * 100))}% của {say(target, show.format)}</span>
        </>
      )}
      {show.target && share === null && <span className="muted">Chưa có chỉ tiêu</span>}
      {typeof value === "number" && typeof before === "number" && (
        <span className="muted">{value === before ? "Bằng kỳ trước" : `${value > before ? "Tăng" : "Giảm"} ${say(Math.abs(value - before), show.format)} so với kỳ trước`}</span>
      )}
    </div>
  );
}
