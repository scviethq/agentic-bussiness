import { useEffect, useId, useState } from "react";
import { api, type Choice } from "../api";

type Props = { kind: string; label: string; value: string; required?: boolean; hideLabel?: boolean; onChange: (id: string) => void };

/** Ô chọn khách, chọn hàng: gõ vài chữ rồi bấm vào dòng cần chọn. */
export function Pick({ kind, label, value, required, hideLabel, onChange }: Props) {
  const id = useId();
  const [text, setText] = useState("");
  const [found, setFound] = useState<Choice[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(0);
  const [name, setName] = useState<{ id: string; name: string } | null>(null);

  // Có sẵn mã (mở từ màn hình khác) thì đi hỏi tên. Không thấy mã đó thì bỏ chọn, đừng gửi một mã lạ.
  useEffect(() => {
    if (!value || name?.id === value) return;
    let current = true;
    api.pick(kind, value).then((all) => {
      if (!current) return;
      const hit = all.find((x) => x.id === value);
      if (hit) setName(hit); else onChange("");
    }).catch((e: Error) => { if (current) setError(e.message); });
    return () => { current = false; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, value, name]);

  useEffect(() => {
    if (!open) return;
    let current = true;
    const t = setTimeout(() => {
      api.pick(kind, text).then((all) => { if (current) { setFound(all); setAt(0); setError(null); } })
        .catch((e: Error) => { if (current) { setFound([]); setError(e.message); } });
    }, text ? 250 : 0);
    return () => { current = false; clearTimeout(t); };
  }, [kind, text, open]);

  const choose = (c: Choice) => { setName(c); onChange(c.id); setOpen(false); setText(""); };
  const shown = open ? text : value ? (name?.id === value ? name.name : value) : "";
  function key(e: React.KeyboardEvent) {
    if (e.key === "Escape") return setOpen(false);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) return setOpen(true);
      return setAt((i) => Math.max(0, Math.min((found?.length ?? 1) - 1, i + (e.key === "ArrowDown" ? 1 : -1))));
    }
    if (e.key === "Enter" && open) {
      e.preventDefault(); // Enter ở đây là chọn dòng, không phải gửi cả biểu mẫu
      if (found?.[at]) choose(found[at]);
    }
  }
  return (
    <div className="field pick">
      <label htmlFor={id} className={hideLabel ? "hidden" : undefined}>{label}</label>
      <input id={id} role="combobox" aria-expanded={open} aria-controls={`${id}-list`} aria-autocomplete="list" aria-activedescendant={open && found?.[at] ? `${id}-${at}` : undefined}
        autoComplete="off" maxLength={100} placeholder="Gõ để tìm" required={required && !value} value={shown}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)} onKeyDown={key} onChange={(e) => { setText(e.target.value); setOpen(true); }} />
      {open && (
        <ul id={`${id}-list`} role="listbox" aria-label={label}>
          {found === null ? <li className="muted">Đang tìm…</li> : error ? <li className="muted">{error}</li> : !found.length ? <li className="muted">Không tìm thấy</li>
            : found.map((c, i) => (
              // mousedown chạy trước blur, nên bấm vào dòng không bị mất
              <li key={c.id} id={`${id}-${i}`} role="option" aria-selected={i === at} onMouseDown={(e) => { e.preventDefault(); choose(c); }}>
                <span>{c.name}</span><span className="muted small">{c.hint}</span>
              </li>
            ))}
        </ul>
      )}
      {!open && error && <p className="error">{error}</p>}
    </div>
  );
}
