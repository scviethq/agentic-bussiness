import { useCallback, useEffect, useState } from "react";
import { api, type Delegations } from "../api";
import { changed } from "../bell";
import { day, today, when } from "../format";
import { Facts } from "./parts";
import { Due, useInbox } from "./Work";

/** Những gì đang chờ mình duyệt, và nhờ người khác duyệt thay khi vắng. */
export function Approvals() {
  const { data, error, load } = useInbox();
  return (
    <>
      <header className="page"><h1>Hộp duyệt</h1><button className="link" onClick={load}>Tải lại</button></header>
      {error && <p className="error" role="alert">{error}</p>}
      {!data ? !error && <p className="muted">Đang tải…</p> : !data.approvals.length ? <p className="muted">Không có gì đang chờ bạn duyệt.</p> : (
        <ul className="plain cards">{data.approvals.map((a) => (
          <li key={a.id} className="panel stack tight">
            <div className="row"><b className="grow">{a.title}</b><Due at={a.due_at} /></div>
            <p className="muted">{a.requester} gửi lúc {when(a.created_at)}</p>
            <Facts items={a.input} />
            <div><a className="button primary" href={`#/ho-so/${a.run_id}`}>Xem và duyệt</a></div>
          </li>
        ))}</ul>
      )}
      <Lending onChanged={load} />
    </>
  );
}

function Lending({ onChanged }: { onChanged: () => void }) {
  const [data, setData] = useState<Delegations | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [to, setTo] = useState("");
  const [role, setRole] = useState("0");
  const [first, setFirst] = useState(today());
  const [last, setLast] = useState(today());
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.delegations().then(setData).catch((e: Error) => setError(e.message)), []);
  useEffect(() => { void load(); }, [load]);

  async function act(work: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await work();
      await load();
      setOpen(false);
      changed();
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }
  if (!data) return error ? <p className="error" role="alert">{error}</p> : null;
  if (!data.roles.length && !data.current.length) return null;
  return (
    <section className="stack tight" aria-label="Nhờ duyệt thay">
      <h2>Nhờ duyệt thay</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {!data.current.length && <p className="muted">Khi đi vắng, bạn có thể nhờ người khác duyệt thay trong vài ngày. Bạn vẫn duyệt được như thường.</p>}
      <ul className="plain rows">{data.current.map((d) => (
        <li key={d.id} className="row">
          <span className="grow">{d.mine ? <>Bạn nhờ <b>{d.to_name}</b> duyệt thay</> : <><b>{d.from_name}</b> nhờ bạn duyệt thay</>}<br />
            <span className="muted">{d.role}, từ {day(d.first_day)} đến hết {day(d.last_day)}</span></span>
          {d.mine && <button disabled={busy} onClick={() => act(() => api.endDelegation(d.id))} aria-label={`Thôi nhờ ${d.to_name}`}>Thôi nhờ</button>}
        </li>
      ))}</ul>
      {data.roles.length > 0 && !open && <div><button onClick={() => setOpen(true)}>Nhờ người duyệt thay</button></div>}
      {open && (data.people.length === 0 ? <p className="note">Chưa có người dùng nào khác để nhờ.</p> : (
        <form className="panel stack form" aria-label="Nhờ người duyệt thay" onSubmit={(e) => {
          e.preventDefault();
          const r = data.roles[Number(role)];
          void act(() => api.delegate({ to_user: to, role_id: r.role_id, org_unit_id: r.org_unit_id, first_day: first, last_day: last }));
        }}>
          <label className="field"><span>Người duyệt thay</span>
            <select required value={to} onChange={(e) => setTo(e.target.value)}><option value="" disabled>Chọn người…</option>{data.people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
          {data.roles.length > 1 && <label className="field"><span>Vai trò</span><select value={role} onChange={(e) => setRole(e.target.value)}>{data.roles.map((r, i) => <option key={i} value={i}>{r.name}</option>)}</select></label>}
          <div className="row">
            <label className="field"><span>Từ ngày</span><input type="date" required min={today()} value={first} onChange={(e) => { setFirst(e.target.value); if (e.target.value > last) setLast(e.target.value); }} /></label>
            <label className="field"><span>Đến hết ngày</span><input type="date" required min={first} value={last} onChange={(e) => setLast(e.target.value)} /></label>
          </div>
          <div className="row"><button className="primary" disabled={busy}>Nhờ duyệt thay</button><button type="button" className="link" onClick={() => setOpen(false)}>Thôi</button></div>
        </form>
      ))}
    </section>
  );
}
