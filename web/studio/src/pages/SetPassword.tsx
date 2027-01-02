import { useState } from "react";
import { api, type SignedIn } from "../api";
import { Art } from "../Art";

/** Chỉ gọi máy chủ khi bấm nút: mở thử đường dẫn để xem trước thì không làm mất nó. */
export function SetPassword({ token, onDone }: { token: string; onDone: (me: SignedIn) => void }) {
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== again) return setError("Hai lần gõ không khớp");
    setBusy(true);
    setError(null);
    try {
      onDone(await api.setPassword(token, password));
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="door">
      <Art scene="du-lieu-ai" />
      <h1>Đặt mật khẩu</h1>
      <form className="stack" onSubmit={submit}>
        <p className="muted">Ít nhất 12 ký tự. Một câu dễ nhớ là tốt nhất.</p>
        <label className="field">
          <span>Mật khẩu mới</span>
          <input type="password" autoComplete="new-password" required autoFocus value={password}
            onChange={(e) => setPassword(e.target.value)} />
        </label>
        <label className="field">
          <span>Gõ lại mật khẩu</span>
          <input type="password" autoComplete="new-password" required value={again}
            onChange={(e) => setAgain(e.target.value)} />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row"><button type="submit" className="primary" disabled={busy}>Lưu và vào Studio</button></div>
      </form>
    </main>
  );
}
