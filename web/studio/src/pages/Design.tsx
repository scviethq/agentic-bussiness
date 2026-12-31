import { useCallback, useEffect, useId, useState, type ChangeEvent } from "react";
import { ApiError, api, type BusinessOut, type Change, type DesignOut, type Problem } from "../api";
import { when } from "../format";
import { Panel } from "./Panel";

const MAX_BYTES = 1_000_000;
const KIND: Record<Change["kind"], string> = { added: "Thêm", changed: "Sửa", removed: "Bỏ" };
const SECTION: Record<string, string> = {
  business: "thông tin doanh nghiệp", org_units: "đơn vị", systems: "phần mềm nguồn", module_instances: "phân hệ",
  roles: "vai trò", data_objects: "bảng dữ liệu", params: "tham số", param_checks: "điều kiện của tham số", rules: "quy tắc",
  workflows: "luồng", agents: "agent", ai: "cấu hình AI", views: "màn hình", tests: "kịch bản mẫu",
};
const FIRST: Record<string, string> = { paused: "Hãy bấm Chạy lại trước.", removed: "Hãy bấm Dựng lại trước." };

type Props = {
  business: BusinessOut;
  busy: boolean;
  /** Gọi API rồi cập nhật trang; trả về false khi hỏng. */
  act: (call: () => Promise<BusinessOut>) => Promise<boolean>;
};
type Trouble = { message: string; problems: Problem[] };

/** Đọc file ngay trên trang. Trả về câu báo lỗi nếu file không thể là bản thiết kế. */
async function readDesign(file: File): Promise<object | string> {
  if (file.size > MAX_BYTES) return "File lớn hơn 1 MB";
  try {
    const doc: unknown = JSON.parse(await file.text());
    if (doc && typeof doc === "object" && !Array.isArray(doc)) return doc;
  } catch { /* báo ở dưới */ }
  return `“${file.name}” không phải file bản thiết kế`;
}

function changeText(c: Change): string {
  const what = `${KIND[c.kind]} ${SECTION[c.section] ?? c.section}`;
  return c.name ? `${what}: ${c.name}` : what;
}

/** Từng chỗ đổi, trước và sau. Nhiều quá thì gập lại. */
function Details({ change: c }: { change: Change }) {
  if (!c.details.length) return null;
  const list = (
    <ul className="bullets small-list">
      {c.details.map((d, i) => <li key={i}>{d.where}{d.where && ": "}{d.before === null ? <>thêm {d.after}</> : d.after === null ? <>bỏ {d.before}</> : <>{d.before} → <b>{d.after}</b></>}</li>)}
      {c.more > 0 && <li className="muted">và {c.more} chỗ nữa</li>}
    </ul>
  );
  return c.details.length > 4 ? <details><summary>{c.details.length + c.more} chỗ đổi</summary>{list}</details> : list;
}

export function Design({ business: b, busy, act }: Props) {
  const title = useId();
  const [design, setDesign] = useState<DesignOut | null>(null);
  const [trouble, setTrouble] = useState<Trouble | null>(null);
  const [held, setHeld] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [asking, setAsking] = useState<"example" | number | null>(null);
  const { status, operation } = b.instance;
  const [reason, setReason] = useState("");
  const close = () => { setAsking(null); setReason(""); };
  const fail = (e: Error) => setTrouble({ message: e.message, problems: e instanceof ApiError ? e.problems : [] });

  const load = useCallback(() => { api.design(b.slug).then(setDesign).catch(fail); }, [b.slug]);
  // Thao tác vừa xong thì bản đang chạy có thể đã khác.
  useEffect(load, [load, operation, b.running_version, b.release_version]);

  // Sửa mặc định của một con số mà doanh nghiệp đã tự đặt thì phát hành xong vẫn không thấy gì đổi: nói trước.
  const edited = !!design?.changes.some((c) => c.section === "params");
  const revision = design?.revision;
  useEffect(() => {
    if (!edited) return setHeld([]);
    api.config(b.slug).then((x) => setHeld(x.held), () => setHeld([]));
  }, [b.slug, edited, revision]);

  async function replace(call: () => Promise<DesignOut>) {
    setSaving(true);
    setTrouble(null);
    try {
      setDesign(await call());
    } catch (e) {
      fail(e as Error);
      if ((e as ApiError).status === 409) load(); // người khác vừa sửa: cho thấy bản của họ
    } finally {
      setSaving(false);
    }
  }

  async function upload(e: ChangeEvent<HTMLInputElement>) {
    const input = e.target;
    const file = input.files?.[0];
    if (!file || !design) return;
    const doc = await readDesign(file);
    input.value = ""; // chọn lại đúng file ấy vẫn phải nhận
    if (typeof doc === "string") setTrouble({ message: doc, problems: [] });
    else await replace(() => api.uploadDesign(b.slug, design.revision, doc));
  }

  const errors = design?.findings.filter((f) => f.blocking) ?? [];
  const notes = design?.findings.filter((f) => !f.blocking) ?? [];
  const live = b.running_version;
  const same = live !== null && design?.changes.length === 0;
  const lost = operation === null && live !== null ? design?.unanswered ?? null : null;
  const off = busy || saving || operation !== null || status in FIRST;

  return (
    <section className="stack section" aria-labelledby={title}>
      <h2 id={title}>Bản thiết kế</h2>
      <div className="row">
        <a className="button" href={`#/b/${b.slug}/to-chuc`}>Sửa trên trang</a>
        <span className="grow" />
        <a className="button" href={api.draftFile(b.slug)} download>Tải file xuống</a>
        <label className="button upload">
          Tải file lên
          <input type="file" accept=".json,application/json" disabled={!design || saving} onChange={upload} />
        </label>
        <button disabled={!design || saving} onClick={() => setAsking("example")}>Dùng mẫu Minh Phát</button>
      </div>
      {asking === "example" && design && (
        <Panel title="Dùng mẫu Minh Phát?" onCancel={close}>
          <p>Bản nháp hiện tại sẽ bị thay bằng ví dụ đầy đủ: vai trò, quy tắc, luồng bán buôn. Cần giữ bản nháp thì tải file xuống trước. Bản đang chạy không đổi.</p>
          <div className="row">
            <button onClick={close}>Thôi</button>
            <button className="primary" disabled={saving}
              onClick={() => { close(); void replace(() => api.useExample(b.slug, design.revision)); }}>Thay bằng mẫu</button>
          </div>
        </Panel>
      )}
      {trouble && (
        <div className="error" role="alert">
          {trouble.message}
          {trouble.problems.length > 0 && (
            <ul className="bullets">{trouble.problems.map((p) => <li key={p.path + p.message}>{p.path ? `${p.path}: ${p.message}` : p.message}</li>)}</ul>
          )}
        </div>
      )}
      {!design && !trouble && <p className="muted">Đang đọc bản thiết kế…</p>}
      {design && (
        <>
          {errors.length > 0 && (
            <div className="stack">
              <h3>Lỗi phải sửa ({errors.length})</h3>
              <ul className="bullets bad">{errors.map((f, i) => <li key={i} title={f.code}>{f.message}</li>)}</ul>
            </div>
          )}
          {notes.length > 0 && (
            <details>
              <summary>Nên xem lại ({notes.length})</summary>
              <ul className="bullets">{notes.map((f, i) => <li key={i} title={f.code}>{f.message}</li>)}</ul>
            </details>
          )}
          {design.changes.length > 0 && (
            <div className="stack">
              <h3>Khác với bản {live} đang chạy</h3>
              <ul className="bullets">{design.changes.map((c, i) => <li key={i}>{changeText(c)}<Details change={c} /></li>)}</ul>
            </div>
          )}
          {held.length > 0 && (
            <p className="note">Doanh nghiệp đang tự đặt {held.join(", ")}. Mặc định mới trong bản nháp chưa có tác dụng cho tới khi họ thôi tự đặt, ở phần Con số của doanh nghiệp.</p>
          )}
          {same && <p className="muted">Bản nháp giống bản {live} đang chạy.</p>}
          <div className="row">
            <button className="primary" disabled={off || errors.length > 0 || (same && lost === null)}
              onClick={async () => { if (!await act(() => api.publish(b.slug, { revision: design.revision }))) load(); }}>Phát hành</button>
            {status in FIRST && <span className="muted">{FIRST[status]}</span>}
          </div>
          {lost !== null && (
            <p className="error">
              Chưa rõ bản chạy đã nhận bản {lost} chưa. Lần Chạy lại hoặc Khôi phục tới sẽ gửi lại bản đó.
              {lost !== live && ` Không muốn dùng bản ${lost} nữa thì bấm “Dùng lại bản này” ở bản ${live}.`}
            </p>
          )}
          {design.releases.length > 0 && (
            <table>
              <thead><tr><th>Bản</th><th>Phát hành lúc</th><th></th><th></th></tr></thead>
              <tbody>
                {design.releases.map((r) => (
                  <tr key={r.version}>
                    <td>{r.version}</td>
                    <td>{when(r.created_at)}<br /><span className="muted small">{r.created_by}</span>{r.reason && <><br /><span className="small">Dùng lại vì: {r.reason}</span></>}</td>
                    <td><a href={api.releaseFile(b.slug, r.version)} download>Tải xuống</a></td>
                    <td>{r.running && <span className="badge badge-running">Đang chạy</span>}
                      {(!r.running || lost !== null) && <button disabled={off} onClick={() => setAsking(r.version)}>Dùng lại bản này</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {typeof asking === "number" && (
            <Panel title={`Dùng lại bản ${asking}?`} onCancel={close}>
              <p>Hồ sơ mới chạy theo bản {asking} ngay khi gửi xong. Hồ sơ đang dở đi tiếp theo bản cũ của nó. Bản nháp giữ nguyên.</p>
              <label className="field"><span>Vì sao dùng lại</span><input value={reason} maxLength={500} autoFocus onChange={(e) => setReason(e.target.value)} /></label>
              <div className="row">
                <button onClick={close}>Thôi</button>
                <button className="primary" disabled={off || !reason.trim()}
                  onClick={async () => { if (await act(() => api.publish(b.slug, { version: asking, reason: reason.trim() }))) close(); }}>Dùng lại</button>
              </div>
            </Panel>
          )}
        </>
      )}
    </section>
  );
}
