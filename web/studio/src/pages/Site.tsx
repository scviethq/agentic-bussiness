import { useState } from "react";
import { api, type BusinessOut, type SiteOut } from "../api";

const at = (iso: string) => new Date(iso).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" });
const gb = (n: number | null) => (n === null ? "?" : n.toLocaleString("vi-VN"));
const LOW_DISK_GB = 10;

/** Vì sao chưa giao việc cho server được; null là được. */
export function siteProblem(site: SiteOut | null): string | null {
  if (!site || site.connected) return null;
  if (!site.joined) return "Chưa cài lên server của khách. Chạy lệnh cài ở khung bên dưới trước, rồi mới phát hành được.";
  return "Server của khách đang không kết nối tới Studio. Nhân viên của họ vẫn dùng được, nhưng từ đây chưa thao tác được.";
}

export function Site({ business: b, site, onChange }: { business: BusinessOut; site: SiteOut; onChange: () => void }) {
  const [install, setInstall] = useState<{ command: string; expires_at: string } | null>(null);
  const [address, setAddress] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { agent } = site;

  async function go(work: () => Promise<void>) {
    setError(null);
    try { await work(); } catch (e) { setError((e as Error).message); }
  }
  const getCommand = () => go(async () => { setCopied(false); setInstall(await api.installCommand(b.slug)); });

  return (
    <section className="stack section">
      <h2>Server của khách</h2>
      <dl className="facts">
        <dt>Kết nối</dt>
        <dd>{site.connected ? "Đang kết nối" : site.joined ? `Mất kết nối${site.seen_at ? ` từ ${at(site.seen_at)}` : ""}` : "Chưa cài"}</dd>
        <dt>Địa chỉ trang</dt><dd className="mono">{site.address}</dd>
        {site.joined && agent.version && <>
          <dt>Phiên bản trạm</dt><dd>{agent.version}</dd>
          <dt>Ổ đĩa còn trống</dt><dd>{gb(agent.disk_free_gb)} / {gb(agent.disk_total_gb)} GB</dd>
          <dt>RAM còn trống</dt><dd>{gb(agent.memory_free_gb)} / {gb(agent.memory_total_gb)} GB</dd>
          <dt>Sao lưu đầy đủ gần nhất</dt><dd>{agent.last_export_at ? at(agent.last_export_at) : "chưa có"}</dd>
        </>}
      </dl>
      {agent.export_problem && <p className="error">Lần sao lưu đầy đủ vừa rồi hỏng: {agent.export_problem}</p>}
      {agent.disk_free_gb !== null && agent.disk_free_gb < LOW_DISK_GB && <p className="error">Ổ đĩa sắp đầy. Báo khách dọn bớt trước khi nâng cấp.</p>}
      {site.joined
        ? <p className="muted small">Lấy lệnh cài mới khi cần nâng trạm, đổi địa chỉ, đổi chứng chỉ hoặc chuyển sang máy khác. Dữ liệu trên server giữ nguyên.</p>
        : <p>Gửi lệnh cài cho bộ phận kỹ thuật của khách. Server cần Docker, từ 4 GB RAM, và ra được Internet. Không phải mở cổng vào.</p>}
      {install && (
        <div className="stack tight">
          <pre className="command" aria-label="Lệnh cài">{install.command}</pre>
          <p className="muted small">Dùng được một lần, tới {at(install.expires_at)}. Ai có lệnh này cũng nối được server của họ vào doanh nghiệp này, nên chỉ gửi riêng cho người cài.</p>
          <p className="muted small">Lúc cài xong, màn hình của server hiện khóa khôi phục một lần duy nhất. Khách phải cất giữ: mất khóa thì không mở được bản sao lưu đầy đủ.</p>
        </div>
      )}
      {address !== null && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); void go(async () => { await api.changeAddress(b.slug, address); setAddress(null); onChange(); }); }}>
          <label className="field"><span>Địa chỉ mới</span>
            <input className="mono" type="url" required pattern="https://.+" title="Bắt đầu bằng https://" value={address} onChange={(e) => setAddress(e.target.value)} /></label>
          <button type="submit">Lưu địa chỉ</button>
          <button type="button" onClick={() => setAddress(null)}>Huỷ</button>
        </form>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row">
        <button className={site.joined || install ? undefined : "primary"} onClick={getCommand}>{install ? "Lấy lệnh khác" : "Lấy lệnh cài"}</button>
        {install && <button className="primary" onClick={() => go(async () => { await navigator.clipboard.writeText(install.command); setCopied(true); })}>{copied ? "Đã chép" : "Chép lệnh"}</button>}
        {address === null && <button onClick={() => setAddress(site.address)}>Đổi địa chỉ</button>}
      </div>
    </section>
  );
}
