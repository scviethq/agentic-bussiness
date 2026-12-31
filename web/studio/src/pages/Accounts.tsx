import { useCallback, useEffect, useState } from "react";
import { api, type Account, type Me } from "../api";
import { AiKey } from "./AiKey";
import { Panel } from "./Panel";

const state = (u: Account) => (!u.active ? "Đã khóa" : u.has_password ? "Đang dùng" : "Chưa đặt mật khẩu");

function LinkToSend({ name, link }: { name: string; link: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <section className="panel stack">
      <p>Gửi đường dẫn này cho {name}. Dùng một lần, hết hạn sau 72 giờ.</p>
      <div className="row">
        <input className="mono grow" readOnly aria-label="Đường dẫn" value={link} onFocus={(e) => e.target.select()} />
        <button className="primary" onClick={() => navigator.clipboard.writeText(link).then(() => setCopied(true), () => {})}>
          {copied ? "Đã chép" : "Chép"}
        </button>
      </div>
    </section>
  );
}

export function Accounts({ me }: { me: Me }) {
  const [users, setUsers] = useState<Account[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [sent, setSent] = useState<{ id: string; name: string; link: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api.users().then(setUsers), []);
  useEffect(() => { load().catch((e: Error) => setError(e.message)); }, [load]);

  async function run(call: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await call();
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function add(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const body = { name: String(form.get("name")), email: String(form.get("email")), is_admin: form.get("role") === "admin" };
    void run(async () => {
      const { user, link } = await api.addUser(body);
      setAdding(false);
      setSent({ id: user.id, name: user.name || user.email, link });
    });
  }

  const newLink = (u: Account) => run(async () => {
    const { link } = await api.newLink(u.id);
    setSent({ id: u.id, name: u.name || u.email, link });
  });
  const setActive = (u: Account, active: boolean) => run(async () => {
    await api.setActive(u.id, active);
    setSent((s) => (s?.id === u.id ? null : s));
  });

  return (
    <main>
      <header className="row">
        <h1>Tài khoản</h1>
        <button className="primary" onClick={() => setAdding(true)}>Thêm người</button>
      </header>
      {adding && (
        <Panel title="Thêm người" onCancel={() => setAdding(false)}>
          <form className="stack" onSubmit={add}>
            <label className="field"><span>Tên</span><input name="name" required maxLength={120} autoFocus autoComplete="off" /></label>
            <label className="field"><span>Email</span><input name="email" type="email" required autoComplete="off" /></label>
            <label className="field">
              <span>Vai trò</span>
              <select name="role" defaultValue="ba"><option value="ba">BA</option><option value="admin">Quản trị</option></select>
            </label>
            <div className="row">
              <button type="button" onClick={() => setAdding(false)}>Thôi</button>
              <button type="submit" className="primary" disabled={busy}>Thêm</button>
            </div>
          </form>
        </Panel>
      )}
      {sent && <LinkToSend key={sent.link} name={sent.name} link={sent.link} />}
      {error && <p className="error" role="alert">{error}</p>}
      {users === null && !error && <p className="muted">Đang tải…</p>}
      {users && (
        <table>
          <thead><tr><th>Tên</th><th>Email</th><th>Vai trò</th><th>Trạng thái</th><th aria-label="Thao tác" /></tr></thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.name || <span className="muted">—</span>}</td>
                <td>{u.email}</td>
                <td>{u.is_admin ? "Quản trị" : "BA"}</td>
                <td>{state(u)}</td>
                <td>
                  <div className="row">
                    {u.active && <button disabled={busy} onClick={() => newLink(u)}>Đường dẫn mới</button>}
                    {u.active && u.email !== me.email && <button disabled={busy} onClick={() => setActive(u, false)}>Khóa</button>}
                    {!u.active && <button disabled={busy} onClick={() => setActive(u, true)}>Mở khóa</button>}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <AiKey />
    </main>
  );
}
