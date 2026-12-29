import { useState } from "react";
import { api, type Me } from "../api";

export function Login({ expired, onDone }: { expired: boolean; onDone: (me: Me) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onDone(await api.login(email, password));
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="narrow">
      <h1>Studio</h1>
      <form className="stack" onSubmit={submit}>
        {expired && !error && <p className="muted">Phiên đã hết, hãy đăng nhập lại.</p>}
        <label className="field">
          <span>Email</span>
          <input type="email" autoComplete="username" required autoFocus value={email}
            onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">
          <span>Mật khẩu</span>
          <input type="password" autoComplete="current-password" required value={password}
            onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row"><button type="submit" className="primary" disabled={busy}>Đăng nhập</button></div>
        <p className="muted">Quên mật khẩu? Nhắn quản trị để nhận đường dẫn mới.</p>
      </form>
    </main>
  );
}
