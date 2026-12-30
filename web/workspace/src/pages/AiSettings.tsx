import { useEffect, useState } from "react";
import { api, type AiSetup } from "../api";
import { vn, when } from "../format";

/** Quản trị nhập khóa của nhà cung cấp AI, bật cho số liệu thật, và xem đã tiêu bao nhiêu. */
export function AiSettings() {
  const [now, setNow] = useState<AiSetup | null>(null);
  const [key, setKey] = useState("");
  const [asking, setAsking] = useState<"on" | "remove" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.aiSetup().then(setNow).catch((e: Error) => setError(e.message)); }, []);

  async function act(work: () => Promise<AiSetup>) {
    setBusy(true);
    setError(null);
    try {
      setNow(await work());
      setKey("");
      setAsking(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!now) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Đang tải…</p>;
  const used = now.budget ? now.spent / now.budget : 0;
  return (
    <>
      <header className="page"><h1>AI</h1></header>
      {now.down && <p className="error" role="alert">{now.down}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <section className="panel stack">
        <h2>Khóa của nhà cung cấp AI</h2>
        {now.key ? (
          <>
            <p>Đã có khóa. <span className="muted">Model đang dùng: {[...new Set(Object.values(now.models))].join(", ")}</span></p>
            {asking === "remove" ? <div className="row"><span>Gỡ khóa thì AI ngừng trả lời ngay.</span><button className="primary" disabled={busy} onClick={() => act(api.dropAiKey)}>Gỡ khóa</button><button className="link" onClick={() => setAsking(null)}>Thôi</button></div>
              : <div><button disabled={busy} onClick={() => setAsking("remove")}>Gỡ khóa</button></div>}
          </>
        ) : <p>Chưa có khóa. Tài khoản thử vẫn hỏi được, nhưng do AI giả trả lời.</p>}
        <form className="stack tight form" onSubmit={(e) => { e.preventDefault(); void act(() => api.saveAiKey(key)); }}>
          <label className="field"><span>{now.key ? "Đổi khóa" : "Khóa API của Anthropic"}</span><input type="password" autoComplete="new-password" required maxLength={500} value={key} onChange={(e) => setKey(e.target.value)} /></label>
          <p className="muted small">Khóa được thử rồi mới lưu, và không xem lại được. Tiền dùng AI do nhà cung cấp tính thẳng vào tài khoản của khóa này.</p>
          <div><button disabled={busy || !key.trim()}>{busy ? "Đang thử…" : "Lưu khóa"}</button></div>
        </form>
      </section>
      <section className="panel stack">
        <h2>Dùng AI trên số liệu thật</h2>
        {now.real_on_at ? <div className="row"><span><b>Đang bật</b> <span className="muted">từ {when(now.real_on_at)}</span></span><button disabled={busy} onClick={() => act(() => api.allowAi(false))}>Tắt</button></div>
          : asking === "on" ? (
            <div className="stack tight sample" role="group" aria-label="Xác nhận bật AI">
              <p>Khi bật, câu hỏi của nhân viên và số liệu trả lời sẽ được gửi tới nhà cung cấp AI ở nước ngoài. Các trường BA đã khai trong bản thiết kế được đổi thành mã trước khi gửi. Trường chưa khai thì gửi nguyên. Tên lạ gõ trong câu hỏi có thể không nhận ra được.</p>
              <div className="row"><button className="primary" disabled={busy} onClick={() => act(() => api.allowAi(true))}>Bật AI</button><button className="link" onClick={() => setAsking(null)}>Thôi</button></div>
            </div>
          ) : <div className="row"><span>Đang tắt. Chỉ tài khoản thử hỏi được AI, trên số liệu mẫu.</span><button disabled={busy || !now.key} onClick={() => setAsking("on")}>Bật cho số liệu thật</button></div>}
      </section>
      <section className="panel stack">
        <h2>Tháng này</h2>
        <p><b>{vn(now.spent)} ₫</b>{now.budget !== null && <> trong ngân sách {vn(now.budget)} ₫</>} <span className="muted">{vn(now.calls)} lần gọi. Số tiền là ước lượng, hóa đơn của nhà cung cấp mới là số đúng.</span></p>
        {now.budget !== null && <div className="meter" aria-hidden="true"><i style={{ width: `${Math.min(100, used * 100)}%` }} /></div>}
        {now.near && <p className="late">{used >= 1 ? (now.stops ? "Đã hết ngân sách, AI đang ngừng trả lời tới tháng sau." : "Đã vượt ngân sách. Bản thiết kế cho phép dùng tiếp.") : "Đã dùng quá 80% ngân sách."}</p>}
        {now.budget === null && <p className="muted">Bản thiết kế chưa đặt ngân sách. BA đặt ở Studio.</p>}
        {now.suspect > 0 && <p className="late">{vn(now.suspect)} lần gọi có chỗ trông giống số điện thoại, email hoặc CCCD. Hãy nhờ BA xem lại các trường đã khai.</p>}
      </section>
    </>
  );
}
