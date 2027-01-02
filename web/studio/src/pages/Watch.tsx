import { useCallback, useEffect, useState } from "react";
import { api, type WatchOut } from "../api";
import { Art } from "../Art";
import { when } from "../format";
import { instanceLabel } from "../status";

const REFRESH_MS = 60_000;

/** Số việc cần xử lý, hiện cạnh mục Vận hành. Hỏi không được thì thôi: trang Vận hành sẽ nói. */
export function useProblemCount(on: boolean): number {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!on) return;
    const load = () => { api.watch().then((rows) => setN(rows.reduce((sum, r) => sum + r.problems.length, 0))).catch(() => undefined); };
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => clearInterval(id);
  }, [on]);
  return n;
}

function state(r: WatchOut): string {
  if (r.status !== "running" || r.operation) return instanceLabel(r);
  if (!r.asked_at) return "Chưa hỏi thăm lần nào";
  if (r.partial) return `Còn chạy. Bản ${r.bundle_version} chưa tự xét mình được, nâng cấp để thấy đủ`;
  return r.problems.length ? `${r.problems.length} việc cần xử lý` : "Ổn";
}

export function Watch() {
  const [rows, setRows] = useState<WatchOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => { api.watch().then((x) => { setRows(x); setError(null); }).catch((e: Error) => setError(e.message)); }, []);
  useEffect(() => {
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => clearInterval(id);
  }, [load]);

  const bad = (rows ?? []).filter((r) => r.problems.length);
  return (
    <main>
      <header><h1>Vận hành</h1><p className="muted">Studio hỏi thăm từng doanh nghiệp năm phút một lần. Bản chạy chỉ gửi về mã vấn đề và con số, không gửi dữ liệu của khách.</p></header>
      {error && <p className="error" role="alert">{error}</p>}
      {rows === null && !error && <p className="muted">Đang tải…</p>}
      {rows?.some((r) => r.late) && <p className="error" role="alert">Studio đã ngừng đi hỏi thăm hơn 15 phút, nên những gì dưới đây có thể đã cũ. Cần người quản server xem dịch vụ studio-worker.</p>}
      {rows && rows.length > 0 && !bad.length && !rows.some((r) => r.late) && <div className="empty"><Art scene="van-hanh" /><h2>Không có việc nào cần xử lý</h2></div>}
      {rows?.length === 0 && <p className="muted">Chưa có doanh nghiệp nào.</p>}
      {bad.map((r) => (
        <section key={r.slug} className="section stack tight" aria-label={r.name}>
          <h2><a href={`#/b/${r.slug}`}>{r.name}</a></h2>
          <ul className="problems">
            {r.problems.map((p) => (
              <li key={p.code}><strong>{p.text}</strong><p>{p.todo}</p>{p.since && <p className="muted small">Từ {when(p.since)}</p>}</li>
            ))}
          </ul>
        </section>
      ))}
      {rows && rows.length > 0 && (
        <section className="section stack">
          <h2>Mọi doanh nghiệp</h2>
          <table>
            <thead><tr><th>Doanh nghiệp</th><th>Tình trạng</th><th>Phiên bản</th><th>Hỏi lần cuối</th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.slug}><td><a href={`#/b/${r.slug}`}>{r.name}</a></td><td>{state(r)}</td><td>{r.bundle_version}</td><td>{r.asked_at ? when(r.asked_at) : "—"}</td></tr>
            ))}</tbody>
          </table>
        </section>
      )}
    </main>
  );
}
