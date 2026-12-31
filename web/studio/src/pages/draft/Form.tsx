import { useEffect, useRef, useState, type ReactNode } from "react";

/** Khung sửa một phần tử: lưu hỏng thì giữ nguyên những gì đã gõ. */
export function Form({ title, onSave, onClose, onRemove, removeWarning, children }: {
  title: string;
  onSave: () => Promise<string | null>;
  onClose: () => void;
  onRemove?: () => Promise<string | null>;
  removeWarning?: string;
  children: ReactNode;
}) {
  const [busy, setBusy] = useState(false);
  const [sure, setSure] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const here = useRef(true);
  useEffect(() => { here.current = true; return () => { here.current = false; }; }, []);
  async function run(work: () => Promise<string | null>) {
    setBusy(true);
    setError(null);
    const wrong = await work();
    if (!here.current) { // đã mở mục khác trong lúc lưu: đừng đóng khung của mục đó, mà lưu hỏng thì vẫn phải nói
      if (wrong) window.alert(`Chưa lưu được “${title}”. ${wrong}`);
      return;
    }
    setBusy(false);
    if (wrong) setError(wrong); else onClose();
  }
  return (
    <form className="panel stack" aria-label={title} onSubmit={(e) => { e.preventDefault(); void run(onSave); }}>
      <h2>{title}</h2>
      {children}
      {error && <p className="error" role="alert">{error}</p>}
      {sure && onRemove ? (
        <div className="row">
          <span className="grow">{removeWarning ?? "Bỏ khỏi bản nháp?"}</span>
          <button type="button" onClick={() => setSure(false)}>Thôi</button>
          <button type="button" className="primary" disabled={busy} onClick={() => void run(onRemove)}>Bỏ hẳn</button>
        </div>
      ) : (
        <div className="row">
          <button className="primary" disabled={busy}>{busy ? "Đang lưu…" : "Lưu"}</button>
          <button type="button" onClick={onClose}>Thôi</button>
          {onRemove && <><span className="grow" /><button type="button" className="link" onClick={() => setSure(true)}>Bỏ</button></>}
        </div>
      )}
    </form>
  );
}

export function Text({ label, value, onChange, hint, ...rest }: { label: string; value: string; onChange: (v: string) => void; hint?: string } & Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "onChange">) {
  return <label className="field"><span>{label}</span><input value={value} onChange={(e) => onChange(e.target.value)} {...rest} />{hint && <span className="muted small">{hint}</span>}</label>;
}

export function Pick({ label, value, onChange, options, hint }: { label: string; value: string; onChange: (v: string) => void; options: [string, string][]; hint?: string }) {
  return (
    <label className="field"><span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>{options.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      {hint && <span className="muted small">{hint}</span>}
    </label>
  );
}

export function Checks({ legend, value, onChange, options, hint }: { legend: string; value: string[]; onChange: (v: string[]) => void; options: [string, string][]; hint?: string }) {
  return (
    <fieldset>
      <legend>{legend}</legend>
      {options.map(([k, l]) => (
        <label key={k} className="check"><input type="checkbox" checked={value.includes(k)} onChange={() => onChange(value.includes(k) ? value.filter((x) => x !== k) : [...value, k])} />{l}</label>
      ))}
      {hint && <p className="muted small">{hint}</p>}
    </fieldset>
  );
}
