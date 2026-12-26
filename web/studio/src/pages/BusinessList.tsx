import { useEffect, useState } from "react";
import { api, type BusinessOut } from "../api";
import { StatusBadge } from "./StatusBadge";

export function BusinessList({ onOpen, onNew }: { onOpen: (slug: string) => void; onNew: () => void }) {
  const [items, setItems] = useState<BusinessOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listBusinesses().then(setItems).catch((e: Error) => setError(e.message));
  }, []);

  return (
    <main>
      <header className="row">
        <h1>Doanh nghiệp</h1>
        <button className="primary" onClick={onNew}>Tạo doanh nghiệp</button>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {items === null && !error && <p className="muted">Đang tải…</p>}
      {items?.length === 0 && <p className="muted">Chưa có doanh nghiệp nào</p>}
      {items && items.length > 0 && (
        <table>
          <thead>
            <tr><th>Tên</th><th>Tên miền con</th><th>Trạng thái</th><th>Địa chỉ</th></tr>
          </thead>
          <tbody>
            {items.map((b) => (
              <tr key={b.slug}>
                <td><a href={`#/b/${b.slug}`} onClick={(e) => { e.preventDefault(); onOpen(b.slug); }}>{b.name}</a></td>
                <td className="mono">{b.slug}</td>
                <td><StatusBadge status={b.instance.status} /></td>
                <td>{b.instance.status === "running" && b.instance.url
                  ? <a href={b.instance.url} target="_blank" rel="noreferrer">{b.instance.url}</a>
                  : <span className="muted">—</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
