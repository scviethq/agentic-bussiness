import { useCallback, useEffect, useState } from "react";
import { api, type Connection } from "../api";
import { when } from "../format";

/** Quản trị khai địa chỉ và khóa của từng phần mềm. Khóa đã lưu thì không xem lại được. */
export function Connections() {
  const [rows, setRows] = useState<Connection[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => { api.connections().then(setRows).catch((e: Error) => setError(e.message)); }, []);
  useEffect(load, [load]);
  if (!rows) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Đang tải…</p>;
  return (
    <>
      <header className="page"><h1>Kết nối</h1></header>
      <p className="muted">Màn hình lấy số liệu từ các phần mềm này. Nền tảng chỉ ghi vào phần mềm nào bạn đã bật cho ghi.</p>
      <ul className="plain people">
        {rows.map((c) => (
          <li key={c.system_id} className="panel stack">
            <div>
              <h2>{c.name}</h2>
              <p className="muted">{c.platform}{c.holds.length > 0 && ` · ${c.holds.join(", ")}`}</p>
            </div>
            {c.way === "odoo" ? <Odoo key={`${c.url} ${c.database} ${c.login} ${c.key_set_at}`} connection={c} onChange={setRows} />
              : <p>{c.way === "file" ? "Lấy từ file Excel. BA nạp file ở trang của doanh nghiệp trên Studio." : "Bản này chưa nối được phần mềm này."}</p>}
          </li>
        ))}
      </ul>
    </>
  );
}

function Odoo({ connection: c, onChange }: { connection: Connection; onChange: (rows: Connection[]) => void }) {
  const [url, setUrl] = useState(c.url ?? "");
  const [database, setDatabase] = useState(c.database ?? "");
  const [login, setLogin] = useState(c.login ?? "");
  const [key, setKey] = useState("");
  const [open, setOpen] = useState(!c.url || c.key_lost);
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const same = c.url === url && c.database === database && c.login === login && !c.key_lost;

  async function act(work: () => Promise<Connection[]>) {
    setBusy(true);
    setError(null);
    try {
      const rows = await work();
      setKey("");
      setSure(false);
      onChange(rows);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {c.key_lost && <p className="error" role="alert">Khóa đã lưu không đọc được nữa, thường là do vừa khôi phục sang server khác. Hãy nhập lại khóa API.</p>}
      {c.check && !c.key_lost && <Result check={c.check} />}
      {error && <p className="error" role="alert">{error}</p>}
      {open ? (
        <form className="stack" aria-label={`Nối ${c.name}`} onSubmit={(e) => { e.preventDefault(); void act(() => api.saveConnection(c.system_id, { url, database, login, key: key || null })); }}>
          <label className="field"><span>Địa chỉ Odoo</span><input required maxLength={300} placeholder="https://cong-ty.odoo.com" value={url} onChange={(e) => setUrl(e.target.value)} /></label>
          <label className="field"><span>Tên database</span><input required maxLength={200} value={database} onChange={(e) => setDatabase(e.target.value)} /></label>
          <label className="field"><span>Tên đăng nhập</span><input required maxLength={300} autoComplete="off" value={login} onChange={(e) => setLogin(e.target.value)} /></label>
          <label className="field"><span>Khóa API</span><input type="password" autoComplete="new-password" maxLength={500} required={!same} value={key} onChange={(e) => setKey(e.target.value)} placeholder={same ? "Để trống là giữ khóa đang dùng" : ""} /></label>
          <p className="muted">Tạo khóa trong Odoo: ảnh đại diện → Hồ sơ của tôi → Bảo mật tài khoản → Khóa API mới. Nên dùng một tài khoản riêng: chỉ cần quyền xem nếu chỉ lấy số liệu, thêm quyền bán hàng nếu muốn tạo đơn từ đây.</p>
          <div className="row"><button className="primary" disabled={busy}>{busy ? "Đang thử…" : "Lưu và kiểm tra"}</button>
            {c.url && !c.key_lost && <button type="button" className="link" onClick={() => setOpen(false)}>Thôi</button>}</div>
        </form>
      ) : (
        <>
          <p>{c.url} · {c.database} · {c.login}<br /><span className="muted">Khóa nhập {when(c.key_set_at!)}. Khóa Odoo thường chỉ sống 90 ngày, hết hạn thì tạo khóa mới rồi nhập lại.</span></p>
          {c.can_hold_orders && !c.key_lost && <Writing connection={c} busy={busy} onSet={(on) => act(() => api.allowWriting(c.system_id, on))} />}
          <div className="row">
            <button disabled={busy} onClick={() => act(() => api.checkConnection(c.system_id))}>{busy ? "Đang thử…" : "Kiểm tra lại"}</button>
            <button disabled={busy} onClick={() => setOpen(true)}>Sửa</button>
            {sure ? <><span>Ngắt thì các màn hình lấy từ đây sẽ trống.</span><button className="primary" disabled={busy} onClick={() => act(() => api.removeConnection(c.system_id))}>Ngắt</button><button className="link" onClick={() => setSure(false)}>Thôi</button></>
              : <button disabled={busy} onClick={() => setSure(true)}>Ngắt kết nối</button>}
          </div>
        </>
      )}
    </>
  );
}

function Writing({ connection: c, busy, onSet }: { connection: Connection; busy: boolean; onSet: (on: boolean) => void }) {
  const [sure, setSure] = useState(false);
  if (c.write_on)
    return (
      <div className="row">
        <span><b>Đang cho tạo đơn trong Odoo.</b> <span className="muted">Đổi khóa hoặc địa chỉ thì phải bật lại.</span></span>
        <button disabled={busy} onClick={() => onSet(false)}>Tắt ghi</button>
      </div>
    );
  return sure ? (
    <div className="stack tight sample" role="group" aria-label="Xác nhận cho ghi">
      <p>Khi bật, đơn mà nhân viên gửi và đã duyệt xong sẽ được tạo và xác nhận thật trong Odoo. Hồ sơ của tài khoản thử vẫn dùng số liệu mẫu.</p>
      <div className="row"><button className="primary" disabled={busy} onClick={() => onSet(true)}>Bật ghi</button><button className="link" onClick={() => setSure(false)}>Thôi</button></div>
    </div>
  ) : (
    <div className="row">
      <span>Chỉ đọc, chưa tạo đơn trong Odoo.{c.check && !c.check.reason && !c.check.can_write && <span className="muted"> Tài khoản này chỉ có quyền xem.</span>}</span>
      <button disabled={busy} onClick={() => setSure(true)}>Cho tạo đơn</button>
    </div>
  );
}

function Result({ check }: { check: NonNullable<Connection["check"]> }) {
  if (check.reason) return <p className="error" role="alert">{check.reason} (thử {when(check.at)})</p>;
  return (
    <div className="stack tight" role="status">
      <p><b>Đã nối Odoo {check.version}</b> <span className="muted">thử {when(check.at)}</span></p>
      <ul>
        {check.items.map((i) => (
          <li key={i.label}><b>{i.label}</b>: {i.reason ?? "đọc được"}{i.missing.length > 0 && <span className="muted">, không có: {i.missing.join(", ")}</span>}</li>
        ))}
      </ul>
    </div>
  );
}
