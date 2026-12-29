import { useEffect, useState } from "react";
import { api, type Me, type Member } from "../api";
import { Panel } from "./Panel";

type Props = { slug: string; me: Me; /** Vừa tự rời khỏi, không còn xem được doanh nghiệp này. */ onLeft: () => void };

export function Members({ slug, me, onLeft }: Props) {
  const [members, setMembers] = useState<Member[] | null>(null);
  const [email, setEmail] = useState("");
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { api.members(slug).then(setMembers).catch((e: Error) => setError(e.message)); }, [slug]);

  async function save(emails: string[]): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      setMembers(await api.setMembers(slug, emails));
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  const emails = (members ?? []).map((m) => m.email);
  const without = (gone: string) => emails.filter((x) => x !== gone);

  return (
    <section className="stack section">
      <h2>Người tham gia</h2>
      {members && (
        <ul className="plain">
          {members.map((m) => (
            <li key={m.email} className="row">
              <span className="grow">{m.name ? `${m.name} (${m.email})` : m.email}</span>
              <button disabled={busy || members.length === 1}
                onClick={() => (m.email === me.email && !me.is_admin ? setLeaving(true) : save(without(m.email)))}>Bỏ</button>
            </li>
          ))}
        </ul>
      )}
      {leaving && (
        <Panel title="Rời khỏi doanh nghiệp này?" onCancel={() => setLeaving(false)}>
          <p>Bạn sẽ không còn thấy nó nữa. Muốn vào lại phải nhờ người khác thêm.</p>
          <div className="row">
            <button onClick={() => setLeaving(false)}>Thôi</button>
            <button className="primary" disabled={busy}
              onClick={async () => { setLeaving(false); if (await save(without(me.email))) onLeft(); }}>Rời khỏi</button>
          </div>
        </Panel>
      )}
      {members && (
        <form className="row" onSubmit={async (e) => { e.preventDefault(); if (await save([...emails, email])) setEmail(""); }}>
          <input className="grow" type="email" aria-label="Email" placeholder="Email người cần thêm" required autoComplete="off"
            value={email} onChange={(e) => setEmail(e.target.value)} />
          <button type="submit" disabled={busy}>Thêm</button>
        </form>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}
