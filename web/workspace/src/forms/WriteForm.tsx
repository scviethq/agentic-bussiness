import { useRef, useState } from "react";
import { ApiError, api, type Method, type Values } from "../api";
import { Fields, begin, finish, type Typed } from "./Fields";
import { newId } from "./StartForm";

/** Ghi thẳng vào phần mềm nguồn. Mở ra là để xem lại, nên chỉ phải bấm một lần nữa. */
export function WriteForm({ view, method, given, known, onDone, onCancel }: { view: string; method: Method; given: Values; known?: Record<string, string[]>; onDone: () => void; onCancel: () => void }) {
  const [typed, setTyped] = useState<Typed>(() => begin(method.fields, given));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Mất mạng rồi bấm lại thì vẫn là một lần ghi. Bị từ chối hay sửa nội dung thì là lần mới.
  const ticket = useRef({ id: "", what: "" });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const ready = finish(method.fields, typed);
    if ("problem" in ready) return setError(ready.problem);
    const asked = new Set(method.fields.map((f) => f.key));
    const data = { ...Object.fromEntries(Object.entries(given).filter(([k]) => !asked.has(k))), ...ready.data }, what = JSON.stringify(data);
    if (ticket.current.what !== what) ticket.current = { id: newId(), what };
    setBusy(true);
    try {
      await api.write(view, method.key, { request_id: ticket.current.id, data });
      onDone();
    } catch (x) {
      const lost = x instanceof ApiError && (x.status === 0 || x.status >= 500);
      if (!lost) ticket.current = { id: "", what: "" };
      setError(lost ? `${(x as Error).message}. Bấm lại cũng chỉ ghi một lần.` : (x as Error).message);
      setBusy(false);
    }
  }
  if (method.cannot) return <div className="stack tight"><p className="note">{method.cannot}</p><div><button onClick={onCancel}>Đóng</button></div></div>;
  return (
    <form className="stack form" onSubmit={submit} aria-label={method.label}>
      <Fields fields={method.fields} typed={typed} onChange={setTyped} known={known} />
      {error && <p className="error" role="alert">{error}</p>}
      {method.confirm && <p>{method.confirm}</p>}
      <div className="row"><button className="primary" disabled={busy}>{busy ? "Đang ghi…" : method.confirm ? "Đồng ý, ghi" : method.label}</button>
        <button type="button" className="link" onClick={onCancel}>Thôi</button></div>
    </form>
  );
}
