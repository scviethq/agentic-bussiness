import { useCallback, useEffect, useState } from "react";
import { api, type BusinessOut } from "../api";
import { StatusBadge } from "./StatusBadge";

const POLL_MS = 2000;

export function BusinessDetail({ slug, onBack }: { slug: string; onBack?: () => void }) {
  const [b, setB] = useState<BusinessOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.getBusiness(slug).then((x) => { setB(x); setError(null); }).catch((e: Error) => setError(e.message));
  }, [slug]);

  useEffect(load, [load]);

  const status = b?.instance.status;
  useEffect(() => {
    if (status !== "provisioning") return;
    const id = setInterval(load, POLL_MS);
    return () => clearInterval(id);
  }, [status, load]);

  async function act(fn: (slug: string) => Promise<BusinessOut>) {
    setBusy(true);
    setError(null);
    try {
      setB(await fn(slug));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="narrow">
      {onBack && <button className="link" onClick={onBack}>← Danh sách</button>}
      {!b && !error && <p className="muted">Đang tải…</p>}
      {b && (
        <>
          <h1>{b.name}</h1>
          <dl className="facts">
            <dt>Tên miền con</dt><dd className="mono">{b.slug}</dd>
            <dt>Trạng thái</dt><dd><StatusBadge status={b.instance.status} /></dd>
            <dt>Bản phát hành</dt><dd>{b.release_version || "chưa có"}</dd>
          </dl>
          {b.instance.status === "error" && b.instance.status_reason && (
            <pre className="reason">{b.instance.status_reason}</pre>
          )}
          {b.instance.status === "provisioning" && <p className="muted">Đang dựng bản chạy, trang tự cập nhật.</p>}
          <div className="row">
            {b.instance.status === "draft" && (
              <button className="primary" disabled={busy} onClick={() => act(api.publish)}>Phát hành</button>
            )}
            {b.instance.status === "error" && (
              <button className="primary" disabled={busy} onClick={() => act(api.retry)}>Thử lại</button>
            )}
            {b.instance.status === "running" && b.instance.url && (
              <a className="button primary" href={b.instance.url} target="_blank" rel="noreferrer">Mở bản chạy</a>
            )}
          </div>
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}
