import { useEffect, useState, type FormEvent } from "react";
import { api, type Assistant } from "../api";

/** Khóa AI của trợ lý thiết kế. Gửi đi rồi thì không xem lại được. */
export function AiKey() {
  const [state, setState] = useState<Assistant | null>(null);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.assistant().then(setState, () => {}); }, []);
  if (!state) return null;
  const run = async (call: () => Promise<Assistant>) => {
    setBusy(true); setError(null);
    try { setState(await call()); setKey(""); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const save = (e: FormEvent) => { e.preventDefault(); void run(() => api.putAiKey(key.trim())); };
  return (
    <section className="section stack" aria-label="Trợ lý thiết kế">
      <h2>Trợ lý thiết kế</h2>
      {state.down ? <p className="muted">{state.down}</p> : <>
        <p>{state.key ? "Đang dùng AI thật." : "Chưa có khóa AI, nên trợ lý đang trả lời bằng AI giả để tập dùng."} Tháng này đã dùng {state.spent_vnd.toLocaleString("vi-VN")} trong {state.month_vnd.toLocaleString("vi-VN")} đồng.</p>
        <p className="muted">Có khóa thì câu hỏi của BA và nội dung bản thiết kế được gửi cho Anthropic, ở ngoài Việt Nam. Điện thoại, số căn cước và email được che trước; tên người viết trong lời dặn hay ghi chú thì không che được.</p>
        <form className="row" onSubmit={save}>
          <input className="grow" type="password" autoComplete="off" aria-label="Khóa AI" value={key} onChange={(e) => setKey(e.target.value)} />
          <button className="primary" disabled={busy || !key.trim()}>{state.key ? "Đổi khóa" : "Lưu khóa"}</button>
          {state.key && <button type="button" disabled={busy} onClick={() => run(api.dropAiKey)}>Bỏ khóa</button>}
        </form></>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}
