import { useEffect, useState } from "react";
import { api, type Me, type Setup, type SsoKind, type SsoOffer } from "../api";

/** Mật khẩu, rồi bước hai nếu tài khoản cần. `me` có khi mật khẩu đã đúng mà còn thiếu bước hai. */
export function Login({ me, expired, said, onDone, onRestart }: { me: Me | null; expired: boolean; said: string | null; onDone: (me: Me) => void; onRestart: () => void }) {
  if (me) return <SecondStep key={me.next} me={me} onDone={onDone} onRestart={onRestart} />;
  return <Entrance expired={expired} said={said} onDone={onDone} />;
}

const WITH: Record<SsoKind, string> = { google: "Đăng nhập bằng Google", microsoft: "Đăng nhập bằng Microsoft", other: "Đăng nhập bằng tài khoản công ty" };

/** Mã do máy chủ gắn vào địa chỉ. Mã lạ thì không hiện gì: chữ trên trang không bao giờ lấy từ địa chỉ. */
const SAID: Record<string, string> = {
  "chua-them": "Tài khoản công ty này chưa được thêm vào đây. Nhắn quản trị của doanh nghiệp, hoặc chọn tài khoản khác.",
  "bi-khoa": "Tài khoản của bạn ở đây đang bị khóa. Hãy nhắn quản trị của doanh nghiệp.",
  "nguoi-khac": "Email này trước đây thuộc về một người khác. Nhắn quản trị mở trang Người dùng và bấm Bỏ nối.",
  "het-han": "Lần đăng nhập vừa rồi đã hết hạn. Hãy bấm lại.",
  "thoi": "Bạn đã dừng ở trang đăng nhập của công ty.",
  "khong-goi-duoc": "Chưa gọi được trang đăng nhập của công ty. Hãy thử lại sau ít phút.",
  "khong-nhan": "Không nhận được tài khoản này. Hãy dùng tài khoản công ty. Nếu vẫn hỏng, nhắn quản trị xem trang Đăng nhập công ty.",
  "khai-sai": "Quản trị cần xem lại phần khai ở trang Đăng nhập công ty.",
  "tat": "Doanh nghiệp này không dùng đăng nhập bằng tài khoản công ty.",
};

function Entrance({ expired, said, onDone }: { expired: boolean; said: string | null; onDone: (me: Me) => void }) {
  const [offer, setOffer] = useState<SsoOffer | null>(null);
  useEffect(() => { api.sso().then(setOffer).catch(() => setOffer({ on: false, kind: null, required: false })); }, []);
  const why = (said && SAID[said]) || null;
  if (!offer) return <main className="narrow"><h1>{document.title || "Đăng nhập"}</h1></main>;
  const remember = () => { if (/^#\/(?!dang-nhap\/|dat-mat-khau\/)/.test(window.location.hash)) sessionStorage.setItem("ve-lai", window.location.hash); };
  return (
    <main className="narrow">
      <h1>{document.title || "Đăng nhập"}</h1>
      <div className="stack">
        {expired && !why && <p className="muted">Phiên đã hết, hãy đăng nhập lại.</p>}
        {why && <p className="error" role="alert">{why}</p>}
        {offer.on && offer.kind && <a className="button primary" href={`/api/sso/start${why ? "?choose=true" : ""}`} onClick={remember}>{WITH[offer.kind]}</a>}
        {offer.on && offer.required ? <details><summary>Quản trị hoặc tài khoản thử</summary><PasswordForm onDone={onDone} /></details>
          : <>{offer.on && <p className="or"><span>hoặc</span></p>}<PasswordForm onDone={onDone} first={!offer.on} /></>}
      </div>
    </main>
  );
}

function useSubmit(work: () => Promise<Me>, onDone: (me: Me) => void) {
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

function PasswordForm({ onDone, first = false }: { onDone: (me: Me) => void; first?: boolean }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { submit, error, busy } = useSubmit(() => api.login(email, password), onDone);
  return (
      <form className="stack" onSubmit={submit}>
        <label className="field"><span>Email</span>
          <input type="email" autoComplete="username" required autoFocus={first} value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label className="field"><span>Mật khẩu</span>
          <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <div><button type="submit" className={first ? "primary" : undefined} disabled={busy}>Đăng nhập</button></div>
        <p className="muted">Quên mật khẩu? Nhắn quản trị của doanh nghiệp để nhận đường dẫn mới.</p>
      </form>
  );
}

function SecondStep({ me, onDone, onRestart }: { me: Me; onDone: (me: Me) => void; onRestart: () => void }) {
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<Setup | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const installing = me.next === "setup";
  useEffect(() => { if (installing) api.startSetup().then(setSetup).catch((e: Error) => setFailed(e.message)); }, [installing]);
  const { submit, error, busy } = useSubmit(() => api.secondStep(code.replace(/\s/g, ""), setup?.held), onDone);
  const wrong = error ?? failed;
  return (
    <main className="narrow">
      <h1>{installing ? "Cài xác thực hai bước" : "Nhập mã xác thực"}</h1>
      <form className="stack" onSubmit={submit}>
        {installing ? (
          <>
            <p>Tài khoản quản trị cần thêm một mã đổi mỗi 30 giây trên điện thoại. Mở ứng dụng xác thực (Google Authenticator, Microsoft Authenticator…) rồi quét mã này.</p>
            {setup && <QrCode rows={setup.qr} />}
            {setup && <details><summary>Không quét được?</summary><p>Gõ khóa này vào ứng dụng: <span className="mono secret">{setup.secret.replace(/(.{4})/g, "$1 ").trim()}</span></p></details>}
          </>
        ) : <p>Mở ứng dụng xác thực trên điện thoại và gõ mã 6 số của {me.business}.</p>}
        <label className="field"><span>Mã 6 số</span>
          <input className="code" inputMode="numeric" autoComplete="one-time-code" required autoFocus maxLength={7} value={code} onChange={(e) => setCode(e.target.value)} /></label>
        {wrong && <p className="error" role="alert">{wrong}</p>}
        <div className="row">
          <button type="submit" className="primary" disabled={busy || (installing && !setup)}>Tiếp tục</button>
          <button type="button" className="link" onClick={onRestart}>Đăng nhập bằng tài khoản khác</button>
        </div>
        {!installing && <p className="muted">Mất điện thoại? Nhờ một quản trị khác, hoặc đội triển khai, cấp đường dẫn đặt lại mật khẩu.</p>}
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
