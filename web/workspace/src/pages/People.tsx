import { useCallback, useEffect, useState } from "react";
import { api, type Held, type Me, type Named, type People as Data, type Person, type SourcePerson } from "../api";

const linkFor = (token: string) => `${window.location.origin}/#/dat-mat-khau/${token}`;

/** Quản trị của doanh nghiệp: ai vào được, giữ vai trò nào, mã của họ ở phần mềm nguồn. */
export function People({ me, onChanged }: { me: Me; onChanged: () => void }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null); // mã người đang sửa, "new" là đang thêm
  const [link, setLink] = useState<{ email: string; url: string | null } | null>(null);
  const load = useCallback(() => api.people().then(setData).catch((e: Error) => setError(e.message)), []);
  useEffect(() => { void load(); }, [load]);

  /** Làm một việc rồi cập nhật bảng. Trả false khi máy chủ từ chối. */
  async function act(work: () => Promise<Person[] | void>): Promise<boolean> {
    setError(null);
    try {
      const people = await work();
      if (people) setData((old) => old && { ...old, people });
      onChanged();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    }
  }

  if (!data) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Đang tải…</p>;
  const roleName = (h: Held) => {
    const role = data.roles.find((r) => r.id === h.role_id)?.name, unit = data.org_units.find((u) => u.id === h.org_unit_id)?.name.trim();
    return role && unit ? `${role}, ${unit}` : "Vai trò đã bỏ khỏi bản thiết kế";
  };
  return (
    <>
      <header className="page"><h1>Người dùng</h1><button className="primary" onClick={() => { setOpen("new"); setLink(null); }}>Thêm người</button></header>
      {error && <p className="error" role="alert">{error}</p>}
      {link && <Link {...link} onClose={() => setLink(null)} />}
      {open === "new" && <NewPerson data={data} onCancel={() => setOpen(null)} onAdd={(body) => act(async () => {
        const { token } = await api.addPerson(body);
        setLink({ email: body.email, url: token && linkFor(token) });
        setOpen(null);
        await load();
      })} />}
      <ul className="plain people">
        {data.people.map((p) => (
          <li key={p.id} className={p.active ? "panel" : "panel off"}>
            <div className="person">
              <div>
                <b>{p.name}</b> <span className="muted">{p.email}</span>
                <div className="tags">
                  {!p.active && <span className="badge">Đã khóa</span>}
                  {p.is_admin && <span className="badge">Quản trị</span>}
                  {p.trial && <span className="badge">Tài khoản thử</span>}
                  {p.sso && <span className="badge">Tài khoản công ty</span>}
                  {p.active && !p.has_password && !p.sso && <span className="badge">Chưa đặt mật khẩu</span>}
                </div>
                <p className="muted">{p.roles.length ? p.roles.map(roleName).join(" · ") : "Chưa có vai trò"}</p>
              </div>
              <button aria-expanded={open === p.id} onClick={() => setOpen(open === p.id ? null : p.id)} aria-label={`Sửa ${p.name}`}>{open === p.id ? "Đóng" : "Sửa"}</button>
            </div>
            {open === p.id && <Edit key={JSON.stringify(p)} person={p} data={data} self={p.email === me.email} act={act}
              onLink={() => act(async () => { const { token } = await api.newLink(p.id); setLink({ email: p.email, url: token && linkFor(token) }); window.scrollTo?.(0, 0); })} />}
          </li>
        ))}
      </ul>
    </>
  );
}

function Link({ email, url, onClose }: { email: string; url: string | null; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  if (!url) return (
    <div className="panel stack tight" role="status">
      <p>Đã thêm. Nhắn <b>{email}</b> mở {window.location.origin} và đăng nhập bằng tài khoản công ty.</p>
      <div><button className="link" onClick={onClose}>Đóng</button></div>
    </div>
  );
  return (
    <div className="panel stack tight" role="status">
      <p>Gửi đường dẫn này cho <b>{email}</b> để đặt mật khẩu. Dùng được một lần, trong 3 ngày. Đóng khung này là không xem lại được, nhưng cấp cái mới được.</p>
      <div className="row"><input className="grow mono" readOnly aria-label="Đường dẫn đặt mật khẩu" value={url} onFocus={(e) => e.target.select()} />
        <button onClick={() => navigator.clipboard?.writeText(url).then(() => setCopied(true), () => undefined)}>{copied ? "Đã chép" : "Chép"}</button>
        <button className="link" onClick={onClose}>Đóng</button></div>
    </div>
  );
}

function RolePicker({ data, roles, onChange }: { data: Data; roles: Held[]; onChange: (r: Held[]) => void }) {
  const choose = (list: Named[], value: string, label: string, put: (v: string) => void) => (
    <select aria-label={label} value={value} onChange={(e) => put(e.target.value)}>
      <option value="" disabled>{label}…</option>
      {value && !list.some((x) => x.id === value) && <option value={value}>Đã bỏ khỏi bản thiết kế</option>}
      {list.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
    </select>
  );
  const put = (i: number, change: Partial<Held>) => onChange(roles.map((r, n) => (n === i ? { ...r, ...change } : r)));
  if (!data.roles.length) return <p className="muted">Doanh nghiệp chưa phát hành bản thiết kế nào nên chưa có vai trò để giao.</p>;
  return (
    <fieldset className="roles"><legend>Vai trò</legend>
      {roles.map((r, i) => (
        <div className="row" key={i}>
          {choose(data.roles, r.role_id, "Vai trò", (v) => put(i, { role_id: v }))}
          {choose(data.org_units, r.org_unit_id, "Đơn vị", (v) => put(i, { org_unit_id: v }))}
          <button type="button" className="link" onClick={() => onChange(roles.filter((_, n) => n !== i))}>Bỏ</button>
        </div>
      ))}
      <button type="button" onClick={() => onChange([...roles, { role_id: "", org_unit_id: "" }])}>Thêm vai trò</button>
    </fieldset>
  );
}

const complete = (roles: Held[]) => roles.every((r) => r.role_id && r.org_unit_id);

function NewPerson({ data, onAdd, onCancel }: { data: Data; onAdd: (p: { email: string; name: string; trial: boolean; is_admin: boolean; roles: Held[] }) => Promise<boolean>; onCancel: () => void }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [kind, setKind] = useState("person");
  const [roles, setRoles] = useState<Held[]>([]);
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    if (!(await onAdd({ email, name, trial: kind === "trial", is_admin: kind === "admin", roles }))) setBusy(false);
  }
  return (
    <form className="panel stack" onSubmit={submit} aria-label="Thêm người">
      <label className="field"><span>Tên</span><input required autoFocus maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></label>
      <label className="field"><span>Email</span><input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
      <fieldset><legend>Loại tài khoản</legend>
        {[["person", "Người dùng"], ["admin", "Quản trị (thêm người, giao vai trò; phải cài xác thực hai bước)"], ["trial", "Tài khoản thử (chỉ thấy số liệu mẫu, không đổi lại được)"]].map(([k, label]) => (
          <label key={k} className="check"><input type="radio" name="kind" checked={kind === k} onChange={() => setKind(k)} />{label}</label>
        ))}
      </fieldset>
      <RolePicker data={data} roles={roles} onChange={setRoles} />
      <div className="row"><button className="primary" disabled={busy || !complete(roles)}>Thêm</button><button type="button" className="link" onClick={onCancel}>Thôi</button></div>
    </form>
  );
}

/** Đã nối thì chọn người trong danh sách của phần mềm; chưa nối hoặc không đọc được danh sách thì gõ mã. */
function SourceCode({ system: s, email, value, onChange }: { system: Data["systems"][number]; email: string; value: string; onChange: (v: string) => void }) {
  const [people, setPeople] = useState<SourcePerson[] | null>(null);
  useEffect(() => { if (s.linked) api.sourcePeople(s.id).then(setPeople).catch(() => setPeople(null)); }, [s.id, s.linked]);
  if (!people) return <label className="field"><span>{s.name}</span><input maxLength={200} value={value} onChange={(e) => onChange(e.target.value)} /></label>;
  const match = people.find((x) => x.email.toLowerCase() === email.toLowerCase());
  return (
    <div className="field">
      <label className="field"><span>{s.name}</span>
        <select value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Chưa nối</option>
          {value && !people.some((x) => x.id === value) && <option value={value}>Mã {value} (không còn trong danh sách)</option>}
          {people.map((x) => <option key={x.id} value={x.id}>{x.name} ({x.email})</option>)}
        </select>
      </label>
      {match && match.id !== value && <button type="button" className="link" onClick={() => onChange(match.id)}>Chọn {match.name}, cùng email</button>}
    </div>
  );
}

function Edit({ person: p, data, self, act, onLink }: { person: Person; data: Data; self: boolean; act: (w: () => Promise<Person[]>) => Promise<boolean>; onLink: () => void }) {
  const [roles, setRoles] = useState(p.roles);
  const [codes, setCodes] = useState<Record<string, string>>(p.sources);
  const [sure, setSure] = useState(false);
  const same = JSON.stringify(roles) === JSON.stringify(p.roles);
  const changed = Object.fromEntries(Object.entries(codes).filter(([k, v]) => v.trim() !== (p.sources[k] ?? "")));
  return (
    <div className="stack edit">
      <RolePicker data={data} roles={roles} onChange={setRoles} />
      <div><button className="primary" disabled={same || !complete(roles)} onClick={() => act(() => api.setRoles(p.id, roles))}>Lưu vai trò</button></div>
      {!p.trial && data.systems.length > 0 && (
        <fieldset className="roles"><legend>Mã nhân viên ở từng phần mềm</legend>
          <p className="muted">Để màn hình chỉ hiện đơn, lịch thăm, chỉ tiêu của người này. Chưa điền thì họ chưa thấy số liệu của phần mềm đó.</p>
          {data.systems.map((s) => (
            <SourceCode key={s.id} system={s} email={p.email} value={codes[s.id] ?? ""} onChange={(v) => setCodes({ ...codes, [s.id]: v })} />
          ))}
          <div><button disabled={!Object.keys(changed).length} onClick={() => act(() => api.setSources(p.id, changed))}>Lưu mã</button></div>
        </fieldset>
      )}
      <div className="row">
        {p.active && <button onClick={onLink}>Cấp đường dẫn đặt lại mật khẩu</button>}
        {p.sso && <button onClick={() => act(() => api.unlinkSso(p.id))} title="Lần đăng nhập công ty kế tiếp sẽ khớp lại bằng email">Bỏ nối tài khoản công ty</button>}
        {!p.trial && <button onClick={() => act(() => api.setRights(p.id, { is_admin: !p.is_admin }))}>{p.is_admin ? "Thôi làm quản trị" : "Cho làm quản trị"}</button>}
        {p.active ? (sure ? <><span>Khóa thì người này bị đăng xuất ngay.</span><button className="primary" onClick={() => act(() => api.setRights(p.id, { active: false }))}>Khóa</button><button className="link" onClick={() => setSure(false)}>Thôi</button></>
          : <button disabled={self} title={self ? "Không tự khóa mình được" : undefined} onClick={() => setSure(true)}>Khóa tài khoản</button>)
          : <button onClick={() => act(() => api.setRights(p.id, { active: true }))}>Mở khóa</button>}
      </div>
    </div>
  );
}
