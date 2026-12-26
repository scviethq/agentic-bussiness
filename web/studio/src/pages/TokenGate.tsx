import { useState } from "react";
import { setToken } from "../api";

export function TokenGate({ onDone }: { onDone: () => void }) {
  const [value, setValue] = useState("");
  return (
    <main className="narrow">
      <h1>Studio</h1>
      <p className="muted">Nhập token quản trị để vào. Token chỉ giữ trong tab này.</p>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          if (!value.trim()) return;
          setToken(value.trim());
          onDone();
        }}
      >
        <label className="field">
          <span>Token quản trị</span>
          <input type="password" value={value} onChange={(e) => setValue(e.target.value)} autoFocus />
        </label>
        <button type="submit" className="primary">Vào Studio</button>
      </form>
    </main>
  );
}
