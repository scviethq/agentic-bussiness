import { useEffect, useState } from "react";
import { api, type Setup, type SignedIn } from "../api";
import { Art } from "../Art";

/** Mật khẩu, rồi bước hai nếu Studio bật. `me` có khi mật khẩu đã đúng mà còn thiếu bước hai. */
export function Login({ me = null, expired, onDone, onRestart }: { me?: SignedIn | null; expired: boolean; onDone: (me: SignedIn) => void; onRestart: () => void }) {
  if (me) return <SecondStep key={me.next} me={me} onDone={onDone} onRestart={onRestart} />;
  return <PasswordForm expired={expired} onDone={onDone} />;
}

function useSubmit(work: () => Promise<SignedIn>, onDone: (me: SignedIn) => void) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onDone(await work());
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }
  return { submit, error, busy };
}

function PasswordForm({ expired, onDone }: { expired: boolean; onDone: (me: SignedIn) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { submit, error, busy } = useSubmit(() => api.login(email, password), onDone);

  return (
    <main className="door">
      <Art scene="to-chuc" />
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

function SecondStep({ me, onDone, onRestart }: { me: SignedIn; onDone: (me: SignedIn) => void; onRestart: () => void }) {
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<Setup | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const installing = me.next === "setup";
  useEffect(() => { if (installing) api.startSetup().then(setSetup).catch((e: Error) => setFailed(e.message)); }, [installing]);
  const { submit, error, busy } = useSubmit(() => api.secondStep(code.replace(/\s/g, ""), setup?.held), onDone);
  const wrong = error ?? failed;
  return (
    <main className="door">
      <Art scene="du-lieu-ai" />
      <h1>{installing ? "Cài xác thực hai bước" : "Nhập mã xác thực"}</h1>
      <form className="stack" onSubmit={submit}>
        {installing ? (
          <>
            <p>Tài khoản Studio cần thêm một mã đổi mỗi 30 giây trên điện thoại. Mở ứng dụng xác thực (Google Authenticator, Microsoft Authenticator…) rồi quét mã này.</p>
            {setup && <QrCode rows={setup.qr} />}
            {setup && <details><summary>Không quét được?</summary><p>Gõ khóa này vào ứng dụng: <span className="mono secret">{setup.secret.replace(/(.{4})/g, "$1 ").trim()}</span></p></details>}
          </>
        ) : <p>Mở ứng dụng xác thực trên điện thoại và gõ mã 6 số của Studio.</p>}
        <label className="field"><span>Mã 6 số</span>
          <input className="code" inputMode="numeric" autoComplete="one-time-code" required autoFocus maxLength={7} value={code} onChange={(e) => setCode(e.target.value)} /></label>
        {wrong && <p className="error" role="alert">{wrong}</p>}
        <div className="row">
          <button type="submit" className="primary" disabled={busy || (installing && !setup)}>Tiếp tục</button>
          <button type="button" className="link" onClick={onRestart}>Đăng nhập bằng tài khoản khác</button>
        </div>
        {!installing && <p className="muted">Mất điện thoại? Nhắn quản trị để nhận đường dẫn mới, rồi cài lại.</p>}
      </form>
    </main>
  );
}

/** Mỗi dòng là một chuỗi 0 và 1. Luôn đen trên trắng, kể cả ở nền tối, để máy ảnh đọc được. */
function QrCode({ rows }: { rows: string[] }) {
  const d = rows.flatMap((row, y) => [...row].map((c, x) => (c === "1" ? `M${x + 4} ${y + 4}h1v1h-1z` : ""))).join("");
  const size = rows.length + 8;
  return (
    <svg className="qr" viewBox={`0 0 ${size} ${size}`} role="img" aria-label="Mã QR để cài ứng dụng xác thực" shapeRendering="crispEdges">
      <rect width={size} height={size} fill="#fff" /><path d={d} fill="#000" />
    </svg>
  );
}
