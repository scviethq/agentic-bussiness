import { useId, useState } from "react";
import { api, type BusinessOut } from "../api";

/** Người đầu tiên vào Workspace của doanh nghiệp. Họ tự thêm những người còn lại ở đó. */
export function InviteAdmin({ business: b }: { business: BusinessOut }) {
  const title = useId();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [made, setMade] = useState<{ email: string; link: string; hours: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setMade(null);
    try {
      setMade({ email, ...await api.inviteAdmin(b.slug, email, name) });
      setEmail("");
      setName("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack section" aria-labelledby={title}>
      <h2 id={title}>Quản trị của doanh nghiệp</h2>
      <p className="muted">
        Người này đăng nhập ở {b.instance.url ? <a href={b.instance.url} target="_blank" rel="noopener noreferrer">trang của doanh nghiệp</a> : "trang của doanh nghiệp"} rồi
        tự thêm nhân viên và giao vai trò. Mất mật khẩu hay mất điện thoại thì mời lại bằng đúng email cũ.
      </p>
      <form className="row" onSubmit={submit}>
        <input className="grow" aria-label="Tên quản trị" placeholder="Tên" required maxLength={120} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
        <input className="grow" type="email" aria-label="Email quản trị" placeholder="Email" required autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} />
        <button type="submit" disabled={busy}>Mời quản trị</button>
      </form>
      {made && (
        <div className="stack tight" role="status">
          <p>Gửi đường dẫn này cho {made.email}. Dùng một lần, trong {made.hours} giờ:</p>
          <input className="mono" readOnly aria-label="Đường dẫn mời" value={made.link} onFocus={(e) => e.target.select()} />
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}
