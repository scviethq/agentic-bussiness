import { useEffect, useState } from "react";
import { api, type SsoKind, type SsoSetup } from "../api";
import { vn, when } from "../format";

const KINDS: Record<SsoKind, { name: string; place: string; example: string; id: string; secret: string; steps: (back: React.ReactNode) => React.ReactNode[] }> = {
  google: {
    name: "Google Workspace", place: "Tên miền công ty", example: "cong-ty.vn", id: "Client ID", secret: "Client secret",
    steps: (back) => [
      <>Mở <b>console.cloud.google.com</b>, chọn hoặc tạo một dự án của công ty.</>,
      <>Ở <b>Google Auth Platform</b>, phần <b>Audience</b>, chọn <b>Internal</b>.</>,
      <>Ở <b>Clients</b>, tạo một client loại <b>Web application</b>. Ô <b>Authorized redirect URIs</b> điền {back}</>,
      <>Chép <b>Client ID</b> và <b>Client secret</b> vào đây.</>,
    ],
  },
  microsoft: {
    name: "Microsoft 365 (Entra)", place: "Directory (tenant) ID", example: "00000000-0000-0000-0000-000000000000", id: "Application (client) ID", secret: "Client secret (ô Value)",
    steps: (back) => [
      <>Mở <b>entra.microsoft.com</b>, vào <b>Entra ID</b> → <b>App registrations</b>, bấm <b>New registration</b>.</>,
      <>Ở <b>Supported account types</b>, chọn <b>Single tenant only</b>. Ô <b>Redirect URI</b> chọn <b>Web</b> rồi điền {back}</>,
      <>Ở trang <b>Overview</b>, chép <b>Directory (tenant) ID</b> và <b>Application (client) ID</b> vào đây.</>,
      <>Ở <b>Certificates & secrets</b>, tạo một <b>client secret</b> và chép ô <b>Value</b>, không phải ô Secret ID. Ghi lại ngày hết hạn: hết hạn thì phải thay.</>,
    ],
  },
  other: {
    name: "Bên khác (OpenID Connect)", place: "Địa chỉ bên phát (issuer)", example: "https://dang-nhap.cong-ty.vn", id: "Client ID", secret: "Client secret",
    steps: (back) => [
      <>Trên hệ thống đăng nhập của công ty, tạo một ứng dụng web dùng <b>OpenID Connect</b>, luồng <b>Authorization Code</b>.</>,
      <>Địa chỉ quay lại điền {back}</>,
      <>Giấy tờ phải có <b>email</b> của người dùng, và email do công ty cấp, người dùng không tự sửa được.</>,
      <>Chép địa chỉ bên phát, Client ID và Client secret vào đây.</>,
    ],
  },
};

/** Quản trị khai nơi giữ tài khoản công ty, và có bắt buộc mọi người dùng nó hay không. */
export function SsoSettings() {
  const [now, setNow] = useState<SsoSetup | null>(null);
  const [draft, setDraft] = useState<{ kind: SsoKind; place: string; client_id: string; secret: string } | null>(null);
  const [asking, setAsking] = useState<"require" | "remove" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.ssoSetup().then(setNow).catch((e: Error) => setError(e.message)); }, []);

  async function act(work: () => Promise<SsoSetup>) {
    setBusy(true);
    setError(null);
    try {
      setNow(await work());
      setDraft(null);
      setAsking(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const title = <header className="page"><h1>Đăng nhập công ty</h1></header>;
  if (!now) return <>{title}{error ? <p className="error" role="alert">{error}</p> : <p className="muted">Đang tải…</p>}</>;
  const kind = draft && KINDS[draft.kind];
  const same = draft !== null && draft.kind === now.kind && draft.place.trim() === now.place && draft.client_id.trim() === now.client_id && !now.secret_lost;
  const edit = (kind: SsoKind) => setDraft(kind === now.kind ? { kind, place: now.place, client_id: now.client_id, secret: "" } : { kind, place: "", client_id: "", secret: "" });
  return (
    <>
      {title}
      {error && <p className="error" role="alert">{error}</p>}
      {!now.kind && !draft && <p>Cho nhân viên vào bằng tài khoản Google, Microsoft hoặc hệ thống đăng nhập của công ty, khỏi nhớ thêm một mật khẩu. Bạn vẫn phải thêm từng người ở trang <a href="#/nguoi-dung">Người dùng</a>.</p>}
      {now.kind && !draft && (
        <section className="panel stack">
          <h2>{KINDS[now.kind].name}</h2>
          <p>{now.linked ? <><b>{vn(now.linked)} người</b> đã vào bằng cách này.</> : <>Chưa ai vào bằng cách này. Mở một cửa sổ ẩn danh, vào trang này và bấm đăng nhập để thử.</>}</p>
          <p className="muted mono">{now.place}</p>
          {now.secret_lost && <p className="error" role="alert">Khóa ứng dụng không mở được nữa, thường là sau khi chuyển server. Hãy nhập lại khóa.</p>}
          {now.moved && <p className="late">Trang nay ở địa chỉ khác với lúc khai. Thêm địa chỉ quay lại mới ở {KINDS[now.kind].name} rồi bấm Sửa và lưu lại.</p>}
          {now.problem && <p className="late">Lần đăng nhập hỏng gần nhất, {when(now.problem_at!)}: {now.problem}.</p>}
          {asking === "remove" ? <div className="row"><span>Gỡ thì mọi người quay lại dùng mật khẩu. Ai chưa có mật khẩu thì cần đường dẫn mới.</span><button className="primary" disabled={busy} onClick={() => act(api.dropSso)}>Gỡ</button><button className="link" onClick={() => setAsking(null)}>Thôi</button></div>
            : <div className="row"><button onClick={() => edit(now.kind!)}>Sửa</button><button onClick={() => setAsking("remove")}>Gỡ</button></div>}
        </section>
      )}
      {now.kind && !draft && (
        <section className="panel stack">
          <h2>Bắt buộc dùng tài khoản công ty</h2>
          {now.required ? <div className="row"><span><b>Đang bắt buộc.</b> Mật khẩu chỉ còn dùng cho quản trị và tài khoản thử.</span><button disabled={busy} onClick={() => act(() => api.requireSso(false))}>Thôi bắt buộc</button></div>
            : asking === "require" ? <div className="row"><span>Nhân viên đang vào bằng mật khẩu sẽ bị đăng xuất ngay.</span><button className="primary" disabled={busy} onClick={() => act(() => api.requireSso(true))}>Bắt buộc</button><button className="link" onClick={() => setAsking(null)}>Thôi</button></div>
              : <div className="row"><span>Đang cho dùng cả mật khẩu lẫn tài khoản công ty.</span><button disabled={busy || !now.linked} onClick={() => setAsking("require")}>Bắt buộc mọi người</button></div>}
          {!now.required && !now.linked && <p className="muted">Cần ít nhất một người vào thử được đã.</p>}
        </section>
      )}
      {(draft || !now.kind) && (
        <section className="panel stack">
          <fieldset><legend>Công ty dùng tài khoản của</legend>
            {(Object.keys(KINDS) as SsoKind[]).map((k) => <label key={k} className="check"><input type="radio" name="kind" checked={draft?.kind === k} onChange={() => edit(k)} />{KINDS[k].name}</label>)}
          </fieldset>
          {draft && kind && (
            <form className="stack" onSubmit={(e) => { e.preventDefault(); void act(() => api.saveSso({ kind: draft.kind, place: draft.place, client_id: draft.client_id, secret: draft.secret || null })); }}>
              <ol className="steps">{kind.steps(<Copied text={now.back} />).map((s, i) => <li key={i}>{s}</li>)}</ol>
              <label className="field"><span>{kind.place}</span><input required maxLength={300} placeholder={kind.example} value={draft.place} onChange={(e) => setDraft({ ...draft, place: e.target.value })} /></label>
              <label className="field"><span>{kind.id}</span><input required maxLength={300} autoComplete="off" value={draft.client_id} onChange={(e) => setDraft({ ...draft, client_id: e.target.value })} /></label>
              <label className="field"><span>{kind.secret}</span><input type="password" autoComplete="new-password" required={!same} maxLength={1000} placeholder={same ? "Để trống là giữ khóa cũ" : undefined} value={draft.secret} onChange={(e) => setDraft({ ...draft, secret: e.target.value })} /></label>
              {now.kind && !same && <p className="late">Đổi bên đăng nhập, địa chỉ hay mã ứng dụng thì mọi người được nối lại từ đầu, và không còn bắt buộc cho tới khi bạn bật lại.</p>}
              <div className="row"><button className="primary" disabled={busy}>{busy ? "Đang kiểm…" : "Lưu"}</button><button type="button" className="link" onClick={() => setDraft(null)}>Thôi</button></div>
            </form>
          )}
        </section>
      )}
    </>
  );
}

function Copied({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return <span className="row"><code className="mono secret">{text}</code><button type="button" onClick={() => navigator.clipboard?.writeText(text).then(() => setDone(true), () => undefined)}>{done ? "Đã chép" : "Chép"}</button></span>;
}
