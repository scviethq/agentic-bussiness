import { useEffect, useRef, useState } from "react";
import { ApiError, api, type Method, type Preview, type Values } from "../api";
import { changed } from "../bell";
import { Facts } from "../pages/parts";
import { Fields, begin, finish, type Typed } from "./Fields";

/** Biểu mẫu gửi đi thì thành một hồ sơ. Gửi xong mở luôn trang của hồ sơ đó. */
export function StartForm({ view, method, given, onCancel }: { view: string; method: Method; given: Values; onCancel?: () => void }) {
  const [typed, setTyped] = useState<Typed>(() => begin(method.fields, given));
  const [unit, setUnit] = useState(method.units[0].id);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sure, setSure] = useState(false);
  const [preview, setPreview] = useState<Preview | null>(null);
  // Cùng một nội dung mà gửi lại, kể cả khi mất mạng giữa chừng, thì vẫn là một hồ sơ. Sửa nội dung rồi gửi thì là lần gửi mới.
  const ticket = useRef({ id: "", what: "" });

  const ready = finish(method.fields, typed);
  const asked = "data" in ready ? JSON.stringify({ org_unit_id: unit, data: ready.data }) : null;
  useEffect(() => {
    setPreview(null);
    if (!asked || method.cannot) return;
    let current = true;
    const t = setTimeout(() => {
      api.preview(view, method.key, JSON.parse(asked)).then((p) => { if (current) setPreview(p); }).catch(() => undefined); // tính trước chỉ để tham khảo
    }, 400);
    return () => { current = false; clearTimeout(t); };
  }, [view, method.key, method.cannot, asked]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if ("problem" in ready) return setError(ready.problem);
    if (method.confirm && !sure) return setSure(true);
    if (ticket.current.what !== asked) ticket.current = { id: newId(), what: asked! };
    setBusy(true);
    try {
      const { run_id } = await api.start(view, method.key, { request_id: ticket.current.id, org_unit_id: unit, data: ready.data });
      changed();
      window.location.hash = `#/ho-so/${run_id}`;
    } catch (x) {
      setError(x instanceof ApiError && x.status === 0 ? `${x.message}. Bấm gửi lại cũng chỉ thành một hồ sơ.` : (x as Error).message);
      setBusy(false);
      setSure(false);
    }
  }
  if (method.cannot) return <div className="stack tight"><p className="note">{method.cannot}</p>{onCancel && <div><button onClick={onCancel}>Đóng</button></div>}</div>;
  return (
    <form className="stack form" onSubmit={submit} aria-label={method.label}>
      <Fields fields={method.fields} typed={typed} onChange={(t) => { setTyped(t); setSure(false); }} />
      {method.units.length > 1 && (
        <label className="field"><span>Đơn vị</span>
          <select value={unit} onChange={(e) => setUnit(e.target.value)}>{method.units.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select>
        </label>
      )}
      {preview && (preview.figures.length > 0 || preview.approval || preview.problem) && (
        <div className="note stack tight" role="status">
          <Facts items={preview.figures} />
          {preview.approval && <p>Đơn này sẽ chờ {preview.approval} duyệt.</p>}
          {preview.problem && <p>{preview.problem}</p>}
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {sure && <p>{method.confirm}</p>}
      <div className="row"><button className="primary" disabled={busy}>{busy ? "Đang gửi…" : sure ? "Đồng ý, gửi" : method.label}</button>
        {onCancel && <button type="button" className="link" onClick={onCancel}>Thôi</button>}</div>
    </form>
  );
}

/** randomUUID chỉ có trên https; máy thử mở bằng http thì tự ghép. */
export function newId(): string {
  if (crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 15) | 64;
  b[8] = (b[8] & 63) | 128;
  return [...b].map((x, i) => ([4, 6, 8, 10].includes(i) ? "-" : "") + x.toString(16).padStart(2, "0")).join("");
}
