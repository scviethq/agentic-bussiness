import { useEffect, useId, useState } from "react";
import { api, type BusinessOut, type FileFeed } from "../api";
import { sayWait, vn, when } from "../format";
import { useAsked } from "./useAsked";

type Link = { feed: FileFeed; url: string; expires_at: string };
const lastLoad = (f?: FileFeed) => f?.loads.find((x) => x.current)?.loaded_at;

export function Files({ business: b }: { business: BusinessOut }) {
  const title = useId();
  const { got, error, setError, reload } = useAsked(b, api.files);
  const [link, setLink] = useState<Link | null>(null);
  const [busy, setBusy] = useState(false);

  // Trang nạp file mở ở thẻ khác. Quay lại đây thì xem đã có lần nạp mới chưa.
  useEffect(() => {
    if (!link) return;
    const look = () => void reload();
    window.addEventListener("focus", look);
    return () => window.removeEventListener("focus", look);
  }, [link, reload]);

  // Đã có lần nạp mới thì đường dẫn đó đã dùng rồi, cất nút đi.
  useEffect(() => {
    if (!link) return;
    const now = got?.files.find((f) => f.system_id === link.feed.system_id && f.entity === link.feed.entity);
    if (now && lastLoad(now) !== lastLoad(link.feed)) setLink(null);
  }, [got, link]);

  async function open(feed: FileFeed) {
    setBusy(true);
    setError(null);
    setLink(null);
    try {
      setLink({ feed, ...await api.fileLink(b.slug, feed.system_id, feed.entity) });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!error && !got?.files.length) return null;
  return (
    <section className="stack section" aria-labelledby={title}>
      <h2 id={title}>Dữ liệu lấy từ file</h2>
      {got?.files.map((f) => {
        const [now] = f.loads.filter((x) => x.current);
        const mine = link?.feed.system_id === f.system_id && link.feed.entity === f.entity ? link : null;
        return (
          <div key={f.system_id + f.entity} className="stack tight">
            <h3>{f.label}</h3>
            <p className="muted">Từ {f.system}{f.every ? `, nạp mỗi ${sayWait(f.every)}` : ""}</p>
            {now ? (
              <p>
                Đang dùng file nạp lúc {when(now.loaded_at)}, {vn(now.rows)} dòng
                {now.totals.map((t) => `, tổng ${t.label.toLowerCase()} ${vn(t.value)}`).join("")}.
                <br /><span className="muted small">{now.loaded_by}</span>
              </p>
            ) : <p className="bad">Chưa nạp lần nào. Quy tắc cần số này sẽ chặn cho tới khi có file.</p>}
            {mine ? (
              <p>
                <a className="button primary" href={mine.url} target="_blank" rel="noopener noreferrer">Mở trang nạp file</a>{" "}
                <span className="muted">Dùng một lần, tới {when(mine.expires_at).split(" ")[0]}</span>
              </p>
            ) : <div><button disabled={busy} onClick={() => open(f)}>Nạp file mới</button></div>}
          </div>
        );
      })}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}
