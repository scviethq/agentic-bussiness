import { useCallback, useEffect, useState } from "react";
import { api, type BusinessOut, type Me } from "../api";
import { Art, Building, hueOf } from "../Art";
import { Panel } from "./Panel";
import { StatusBadge } from "./StatusBadge";

const REFRESH_MS = 5000;

type Props = { me: Me; onOpen: (slug: string) => void; onNew: () => void };

export function BusinessList({ me, onOpen, onNew }: Props) {
  const [items, setItems] = useState<BusinessOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [asking, setAsking] = useState(false);

  const load = useCallback(() => {
    api.listBusinesses().then((x) => { setItems(x); setError(null); }).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => clearInterval(id);
  }, [load]);

  // Cùng thứ tự với máy chủ: bản đầu tiên là bản thử trước.
  const ready = (items ?? []).filter(({ instance: i }) =>
    i.status === "running" && !i.operation && i.upgrade_available);

  async function upgradeAll() {
    setAsking(false);
    try {
      await api.upgradeAll();
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <main>
      <header className="row">
        <h1>Doanh nghiệp</h1>
        <div className="row">
          {me.is_admin && ready.length > 0 && <button onClick={() => setAsking(true)}>Nâng cấp tất cả</button>}
          <button className="primary" onClick={onNew}>Tạo doanh nghiệp</button>
        </div>
      </header>
      {asking && ready.length > 0 && (
        <Panel title="Nâng cấp tất cả?" onCancel={() => setAsking(false)}>
          <p>Nâng {ready.length} bản chạy lên {ready[0].instance.latest_version}, lần lượt từng bản.
            Mỗi bản gián đoạn ít phút và được sao lưu trước.</p>
          <p>Thử trước với {ready[0].name}. Bản nào không nâng được thì tự lùi về bản cũ, và các bản sau nó giữ nguyên.</p>
          <div className="row">
            <button onClick={() => setAsking(false)}>Thôi</button>
            <button className="primary" onClick={upgradeAll}>Nâng cấp {ready.length} bản</button>
          </div>
        </Panel>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {items === null && !error && <p className="muted">Đang tải…</p>}
      {items?.length === 0 && (
        <div className="empty"><Art scene="to-chuc" /><h2>Chưa có doanh nghiệp nào</h2><p className="muted">Tạo một doanh nghiệp rồi khai tổ chức, vai trò và luồng việc của họ.</p></div>
      )}
      {items && items.length > 0 && (
        <ul className="blocks">
          {items.map((b) => (
            <li key={b.slug} className={`tile hue-${hueOf(b.slug)}`}>
              <Building hue={hueOf(b.slug)} />
              <h2><a href={`#/b/${b.slug}`} onClick={(e) => { e.preventDefault(); onOpen(b.slug); }}>{b.name}</a></h2>
              {b.instance.status === "running" && b.instance.url
                ? <a className="outside" href={b.instance.url} target="_blank" rel="noreferrer">{b.instance.url.replace(/^https?:\/\//, "")}</a>
                : <span className="muted">{b.slug}</span>}
              {b.instance.status_reason && <p className="small">{b.instance.status_reason}</p>}
              <div className="row foot"><StatusBadge instance={b.instance} /><span className="muted small">bản {b.instance.bundle_version}</span></div>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
