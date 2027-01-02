import { useEffect, useState } from "react";
import { api, type Catalog, type Server, type Template } from "../api";
import { slugify } from "../slugify";

function toggle(list: string[], key: string): string[] {
  return list.includes(key) ? list.filter((k) => k !== key) : [...list, key];
}

export function CreateBusiness({ onCreated, onCancel }: { onCreated: (slug: string) => void; onCancel?: () => void }) {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const [email, setEmail] = useState("");
  const [types, setTypes] = useState<string[]>([]);
  const [modules, setModules] = useState<string[]>([]);
  const [servers, setServers] = useState<Server[]>([]);
  const [server, setServer] = useState("");
  const [onSite, setOnSite] = useState(false);
  const [address, setAddress] = useState("");
  const [inVietnam, setInVietnam] = useState(false);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [template, setTemplate] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.catalog().then(setCatalog).catch((e: Error) => setError(e.message));
    api.templates().then(setTemplates).catch(() => {}); // không có mẫu thì vẫn tự khai được
    // Không đọc được thì thôi: máy chủ tự dùng server mặc định.
    api.servers().then((all) => {
      setServers(all);
      setServer(all.find((s) => s.is_default)?.key ?? "");
    }).catch(() => {});
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const created = await api.createBusiness({
        name,
        slug,
        ...(email.trim() ? { admin_email: email.trim() } : {}),
        ...(template ? { template } : { business_types: types, modules }),
        ...(onSite ? { site: { address: address.trim(), in_vietnam: inVietnam } } : servers.length > 1 && server ? { server } : {}),
      });
      onCreated(created.slug);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const picked = templates.find((t) => t.key === template);
  return (
    <main className="narrow">
      <h1>Tạo doanh nghiệp</h1>
      <form className="stack sheet" onSubmit={submit}>
        <label className="field">
          <span>Tên doanh nghiệp</span>
          <input
            value={name}
            maxLength={120}
            required
            onChange={(e) => {
              setName(e.target.value);
              if (!slugTouched) setSlug(slugify(e.target.value));
            }}
          />
        </label>
        <label className="field">
          <span>{onSite ? "Tên ngắn" : "Tên miền con"}</span>
          <input
            className="mono"
            value={slug}
            required
            pattern="[a-z][a-z0-9\-]{1,30}[a-z0-9]"
            title="Chữ thường không dấu, số và dấu gạch, 3–32 ký tự"
            onChange={(e) => {
              setSlugTouched(true);
              setSlug(e.target.value);
            }}
          />
        </label>
        <label className="field">
          <span>Email quản trị</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <fieldset className="stack tight">
          <legend>Chạy ở đâu</legend>
          <label className="check"><input type="radio" name="place" checked={!onSite} onChange={() => setOnSite(false)} />Server của chúng ta</label>
          <label className="check"><input type="radio" name="place" checked={onSite} onChange={() => setOnSite(true)} />Server của khách</label>
          {onSite && <>
            <p className="muted small">Khách tự cài bằng một dòng lệnh, lấy ở trang doanh nghiệp sau khi tạo. Server không phải mở cổng vào từ Internet.</p>
            <label className="field"><span>Địa chỉ trang, nhân viên của khách sẽ mở</span>
              <input className="mono" type="url" required placeholder="https://viec.cong-ty.vn" pattern="https://.+" title="Bắt đầu bằng https://" value={address} onChange={(e) => setAddress(e.target.value)} /></label>
            <label className="check"><input type="checkbox" required checked={inVietnam} onChange={(e) => setInVietnam(e.target.checked)} />Server này đặt tại Việt Nam</label>
          </>}
        </fieldset>
        {!onSite && servers.length > 1 && (
          <label className="field">
            <span>Server</span>
            <select value={server} onChange={(e) => setServer(e.target.value)}>
              {servers.map((s) => (
                <option key={s.key} value={s.key} disabled={s.country !== "VN"}>
                  {s.name}{s.country !== "VN" && " (ngoài Việt Nam, không phát hành được)"}
                </option>
              ))}
            </select>
          </label>
        )}
        {templates.length > 0 && (
          <fieldset className="stack tight">
            <legend>Bắt đầu từ</legend>
            <label className="check"><input type="radio" name="template" checked={!template} onChange={() => setTemplate("")} />Tự khai từ đầu</label>
            {templates.map((t) => (
              <label key={t.key} className="check"><input type="radio" name="template" checked={template === t.key} onChange={() => setTemplate(t.key)} />Mẫu {t.name}</label>
            ))}
            {picked && <><p className="small">{picked.description}</p><p className="muted small">{picked.origin}.</p></>}
          </fieldset>
        )}
        {!template && <><fieldset>
          <legend>Loại hình kinh doanh</legend>
          {catalog?.business_types.map((t) => (
            <label key={t.key} className="check">
              <input type="checkbox" checked={types.includes(t.key)} onChange={() => setTypes(toggle(types, t.key))} />
              {t.label}
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend>Phân hệ</legend>
          {catalog?.module_types.map((m) => (
            <label key={m.key} className="check">
              <input type="checkbox" checked={modules.includes(m.key)} onChange={() => setModules(toggle(modules, m.key))} />
              {m.label}
            </label>
          ))}
        </fieldset></>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row">
          {onCancel && <button type="button" onClick={onCancel}>Huỷ</button>}
          <button type="submit" className="primary" disabled={busy || (!template && (!types.length || !modules.length))}>
            Tạo doanh nghiệp
          </button>
        </div>
      </form>
    </main>
  );
}
