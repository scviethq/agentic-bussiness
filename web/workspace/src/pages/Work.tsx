import { useCallback, useEffect, useState } from "react";
import { api, type Inbox } from "../api";
import { changed } from "../bell";
import { when } from "../format";
import { Status, brief } from "./parts";

export function useInbox() {
  const [data, setData] = useState<Inbox | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => { setError(null); api.work().then(setData).catch((e: Error) => setError(e.message)); }, []);
  useEffect(load, [load]);
  return { data, error, load };
}

export const late = (due: string | null) => due !== null && Date.parse(due) < Date.now();
export const Due = ({ at }: { at: string | null }) => (at ? <span className={late(at) ? "late" : "muted"}>{late(at) ? "Đã quá hạn " : "Hạn "}{when(at)}</span> : null);

/** Việc được giao, tin báo, và các hồ sơ mình đã gửi. */
export function Work() {
  const { data, error, load } = useInbox();
  const [failed, setFailed] = useState<string | null>(null);
  if (!data) return error ? <div className="stack tight"><p className="error" role="alert">{error}</p><div><button onClick={load}>Thử lại</button></div></div> : <p className="muted">Đang tải…</p>;
  const unread = data.notices.some((n) => !n.read_at);
  const readAll = () => api.readNotices().then(() => { changed(); load(); }).catch((e: Error) => setFailed(e.message));
  return (
    <>
      <header className="page"><h1>Việc của tôi</h1><button className="link" onClick={load}>Tải lại</button></header>
      {(error || failed) && <p className="error" role="alert">{error ?? failed}</p>}
      <section className="stack tight" aria-label="Cần làm">
        <h2>Cần làm</h2>
        {!data.tasks.length && <p className="muted">Không có việc nào đang chờ bạn.</p>}
        <ul className="plain cards">{data.tasks.map((t) => (
          <li key={t.id}><a className="panel" href={`#/ho-so/${t.run_id}`}>
            <span className="row"><b className="grow">{t.step}</b>{t.kind === "stuck" && <span className="badge stuck">Bị kẹt</span>}</span>
            <span className="muted">{t.title}, {t.requester} lập</span>
            {t.input.length > 0 && <span className="muted">{brief(t.input)}</span>}
            {t.note && <span>{t.note}</span>}
            <Due at={t.due_at} />
          </a></li>
        ))}</ul>
      </section>
      {data.notices.length > 0 && (
        <section className="stack tight" aria-label="Tin báo">
          <div className="row"><h2 className="grow">Tin báo</h2>{unread && <button className="link" onClick={readAll}>Đánh dấu đã đọc hết</button>}</div>
          <ul className="plain rows">{data.notices.map((n) => (
            <li key={n.id}><a href={`#/ho-so/${n.run_id}`} className={n.read_at ? undefined : "unread"}><span className="grow">{!n.read_at && <span className="hidden">Chưa đọc: </span>}{n.text}</span><time className="muted small">{when(n.created_at)}</time></a></li>
          ))}</ul>
        </section>
      )}
      <section className="stack tight" aria-label="Hồ sơ tôi đã gửi">
        <h2>Hồ sơ tôi đã gửi</h2>
        {!data.mine.length && <p className="muted">Bạn chưa gửi hồ sơ nào.</p>}
        <ul className="plain rows">{data.mine.map((r) => (
          <li key={r.id}><a href={`#/ho-so/${r.id}`}>
            <span className="grow"><b>{r.title}</b><br /><span className="muted">{brief(r.input)}</span>{r.waiting && <><br />{r.waiting}</>}</span>
            <span className="side-note"><Status of={r.status} /><time className="muted small">{when(r.started_at)}</time></span>
          </a></li>
        ))}</ul>
      </section>
    </>
  );
}
