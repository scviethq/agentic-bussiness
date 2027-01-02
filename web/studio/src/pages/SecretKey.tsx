import { useId, useState } from "react";
import { api, type BusinessOut } from "../api";

/** Đổi khóa mã hóa của bản chạy: khóa API của phần mềm nguồn, khóa đăng nhập công ty, từ điển dữ liệu cá nhân. */
export function SecretKey({ business: b }: { business: BusinessOut }) {
  const title = useId();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function rotate() {
    setBusy(true);
    setError(null);
    try {
      setDone((await api.rotateKey(b.slug)).resealed);
      setAsking(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack section" aria-labelledby={title}>
      <h2 id={title}>Khóa mã hóa</h2>
      <p className="muted">Khóa API, khóa đăng nhập công ty và dữ liệu cá nhân của doanh nghiệp này được mã hóa bằng một khóa riêng, nằm ngoài cơ sở dữ liệu. Nên đổi khi một người từng vào được server nghỉ việc, hoặc khi nghi khóa bị lộ.</p>
      {asking ? (
        <div className="note stack tight">
          <p>Bản chạy tạo khóa mới rồi mã hóa lại mọi thứ. Không ai phải nhập lại khóa hay đăng nhập lại, hệ thống không dừng. Bản sao lưu cũ vẫn khôi phục được.</p>
          <div className="row"><button onClick={() => setAsking(false)} disabled={busy}>Thôi</button><button className="primary" onClick={rotate} disabled={busy}>{busy ? "Đang đổi…" : "Đổi khóa ngay"}</button></div>
        </div>
      ) : <div><button onClick={() => { setDone(null); setAsking(true); }}>Đổi khóa</button></div>}
      {done !== null && <p role="status">Đã đổi khóa và mã hóa lại {done} mục.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}
