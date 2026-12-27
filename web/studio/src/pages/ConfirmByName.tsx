import { useState } from "react";
import { sameName } from "../format";
import { Panel } from "./Panel";

type Props = {
  name: string;
  action: string;
  warning: string;
  busy: boolean;
  onConfirm: (typed: string) => void;
  onCancel: () => void;
};

/** Việc khó lấy lại: phải gõ đúng tên doanh nghiệp mới làm được. */
export function ConfirmByName({ name, action, warning, busy, onConfirm, onCancel }: Props) {
  const [typed, setTyped] = useState("");
  const ok = sameName(typed, name);
  return (
    <Panel title={`${action} ${name}?`} onCancel={onCancel}>
      <p>{warning}</p>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); if (ok && !busy) onConfirm(typed); }}>
        <label className="field">
          <span>Gõ lại tên “{name}” để xác nhận</span>
          <input autoFocus autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} />
        </label>
        <div className="row">
          <button type="button" onClick={onCancel}>Thôi</button>
          <button type="submit" className="primary" disabled={!ok || busy}>{action}</button>
        </div>
      </form>
    </Panel>
  );
}
