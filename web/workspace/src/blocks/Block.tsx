import { useEffect, useState, type ReactNode } from "react";
import { api, type BlockData, type BlockSpec, type Filters, type Row } from "../api";
import { download } from "../sheet";
import { when } from "../format";
import { Calendar } from "./Calendar";
import { Chart } from "./Chart";
import { Metric } from "./Metric";
import { DataTable } from "./DataTable";

type Props = { view: string; spec: BlockSpec; filters: Filters; waiting?: boolean; href?: string;
  actions?: (row: Row) => ReactNode; // nút trên từng dòng
  exportLabel?: string; name?: string }; // nút tải bảng, và tên file

/** Khung của mọi khối: tải số liệu, nói rõ lấy từ đâu, lúc nào, và vì sao không có. */
export function Block({ view, spec, filters, waiting, href, actions, exportLabel, name }: Props) {
  const [data, setData] = useState<BlockData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [round, setRound] = useState(0);
  const asked = JSON.stringify(filters);
  const idle = waiting || !spec.ready;

  useEffect(() => {
    if (idle) return setData(null);
    let current = true;
    setBusy(true);
    setError(null);
    api.block(view, spec.key, JSON.parse(asked) as Filters)
      .then((d) => { if (current) setData(d); })
      .catch((e: Error) => { if (current) { setData(null); setError(e.message); } })
      .finally(() => { if (current) setBusy(false); });
    return () => { current = false; };
  }, [view, spec.key, asked, idle, round]);

  return (
    <section className={`block ${spec.size}`} aria-busy={busy} aria-label={spec.title ?? undefined}>
      {(spec.title || href || exportLabel) && (
        <header>{spec.title && <h2>{spec.title}</h2>}{href && <a className="more" href={href}>Mở</a>}
          {exportLabel && spec.show.columns && <button disabled={!data?.rows.length || busy} onClick={() => download(spec.title ?? name ?? "bang", spec.show.columns!, data!.rows)}>{exportLabel}</button>}</header>
      )}
      {!spec.ready ? <p className="muted">Phần này sẽ có ở bản sau.</p>
        : waiting ? <p className="muted">Gõ vào ô tìm phía trên để xem.</p>
        : error ? <div className="stack tight"><p className="error" role="alert">{error}</p><div><button onClick={() => setRound(round + 1)}>Thử lại</button></div></div>
        : !data ? <p className="muted">Đang tải…</p>
        : data.reason ? <p className="note">{data.reason}</p>
        : <Body spec={spec} data={data} actions={actions} range={Object.values(filters).find(Array.isArray) as [string, string] | undefined} />}
      {data && !data.reason && (
        <footer>
          {data.notes.map((n) => <p key={n} className="note">{n}</p>)}
          {data.more && <p className="note">Còn nhiều dòng hơn, đây là {data.rows.length} dòng đầu. Hãy thu hẹp bộ lọc.</p>}
          <p className="muted small">{data.sample ? "Số mẫu" : data.sources.join(", ")}{data.as_of && ` · lúc ${when(data.as_of)}`}</p>
        </footer>
      )}
    </section>
  );
}

function Body({ spec, data, range, actions }: { spec: BlockSpec; data: BlockData; range?: [string, string]; actions?: (row: Row) => ReactNode }) {
  if (spec.kind === "metric") return <Metric show={spec.show} row={data.rows[0] ?? {}} />;
  if (spec.kind === "calendar") return <Calendar show={spec.show} rows={data.rows} range={range} actions={actions} />;
  if (!data.rows.length) return <p className="muted">Không có dòng nào.</p>;
  return spec.kind === "chart" ? <Chart show={spec.show} rows={data.rows} /> : <DataTable show={spec.show} rows={data.rows} more={data.more} actions={actions} />;
}
