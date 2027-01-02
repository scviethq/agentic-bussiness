import { useEffect, useState, type FormEvent } from "react";
import { api, type Assistant } from "../api";
import { Art } from "../Art";

const HUE: Record<string, string> = { anthropic: "peach", openai: "teal", gemini: "sky" };
const WARN: Record<string, string> = { gemini: " Hãy dùng khóa của tài khoản trả tiền: với khóa miễn phí, Google được dùng nội dung gửi tới để cải tiến sản phẩm của họ." };

/** Bên trả lời cho trợ lý thiết kế, mỗi bên một khóa. Khóa gửi đi rồi thì không xem lại được. */
export function AiKey() {
  const [state, setState] = useState<Assistant | null>(null);
  const [at, setAt] = useState<string | null>(null);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.assistant().then(setState, () => {}); }, []);
  if (!state) return null;
  const run = async (call: () => Promise<Assistant>) => {
    setBusy(true); setError(null);
    try { setState(await call()); setKey(""); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const open = state.providers.find((p) => p.id === (at ?? state.provider)), used = state.providers.find((p) => p.id === state.provider);
  const save = (e: FormEvent) => { e.preventDefault(); void run(() => api.putAiKey(key.trim(), open!.id)); };
  return (
    <section className="section stack sheet" aria-label="Trợ lý thiết kế">
      <header className="row"><Art scene="robot" /><div className="grow"><h2>Trợ lý thiết kế</h2>
        {!state.down && <p className="muted">{state.key ? `${used?.label} đang trả lời.` : "Chưa có khóa AI, nên trợ lý đang trả lời bằng AI giả để tập dùng."} Tháng này đã dùng {state.spent_vnd.toLocaleString("vi-VN")} trong {state.month_vnd.toLocaleString("vi-VN")} đồng.</p>}</div></header>
      {state.down ? <p className="muted">{state.down}</p> : open && <>
        <div className="choices" role="radiogroup" aria-label="Bên trả lời">
          {state.providers.map((p) => (
            <label key={p.id} className={`tile hue-${HUE[p.id] ?? "mint"}`}>
              <span className="row"><input type="radio" name="ai" checked={p === open} onChange={() => { setAt(p.id); setKey(""); setError(null); }} /><b>{p.label}</b></span>
              <span className="muted small">{p.model}</span>
              <span className="small">{!p.key ? "Chưa có khóa" : p === used ? "Đang dùng" : "Đã có khóa"}</span>
            </label>
          ))}
        </div>
        <form className="row end" onSubmit={save}>
          <label className="field grow"><span>Khóa {open.label}</span>
            <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} /></label>
          <button className="primary" disabled={busy || !key.trim()}>{open.key ? "Đổi khóa" : "Lưu khóa"}</button>
          {open.key && open !== used && <button type="button" disabled={busy} onClick={() => run(() => api.chooseAi(open.id))}>Dùng {open.label}</button>}
          {open.key && <button type="button" disabled={busy} onClick={() => run(() => api.dropAiKey(open.id))}>Bỏ khóa</button>}
        </form>
        {error && <p className="error" role="alert">{error}</p>}
        <p className="note">Lưu khóa xong thì câu hỏi của BA và nội dung bản thiết kế được gửi cho {open.label}, ở ngoài Việt Nam. Điện thoại, số căn cước và email được che trước; tên người viết trong lời dặn hay ghi chú thì không che được.{WARN[open.id]}</p></>}
    </section>
  );
}
