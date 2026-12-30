import { useState } from "react";
import type { Catalog, Column, Connection, DataFeed, DesignCatalog, ModuleInstance, SourceSystem } from "../../api";
import { Form, Pick } from "./Form";
import { newKey, type Draft } from "./useDraft";

const OTHER = "other";
const WHERE: [string, string][] = [["unknown", "Chưa rõ"], ["vietnam", "Việt Nam"], ["abroad", "Nước ngoài"]];
const KIND: [string, string][] = [["api", "API"], ["database", "Đọc thẳng cơ sở dữ liệu"], ["file", "Nạp file"], ["mcp", "MCP"]];
const EVERY: [string, string][] = [["15m", "15 phút"], ["1h", "1 giờ"], ["4h", "4 giờ"], ["1d", "1 ngày"]];
export const every = (x: string) => EVERY.find(([k]) => k === x)?.[1] ?? x;
type Open = { system: string } | { module: string; entity: string } | null;

export function Connections({ draft, catalog, known }: { draft: Draft; catalog: Catalog; known: DesignCatalog }) {
  const [open, setOpen] = useState<Open>(null);
  const { systems, module_instances: modules } = draft.doc;
  const close = () => setOpen(null);
  const platform = (s: SourceSystem) => known.platforms.find((p) => p.key === s.connection?.platform);
  const soft = (s: SourceSystem) => !s.connection ? "Chưa chọn phần mềm" : platform(s)?.name ?? (s.connection.platform === OTHER ? "Phần mềm khác" : s.connection.platform);
  const lines = (id: string, m: ModuleInstance) => {
    const kinds = Object.keys(known.entities).filter((e) => known.entities[e].module_type === m.type || m.data?.[e]);
    if (!kinds.length) return <p className="muted small">Nền tảng chưa đọc số liệu của phân hệ này.</p>;
    return (
      <ul className="tree">
        {kinds.map((e) => {
          const feed = m.data?.[e], label = known.entities[e].label;
          if (open && "module" in open && open.module === id && open.entity === e) return <li key={e}><FeedForm draft={draft} known={known} id={id} entity={e} onClose={close} /></li>;
          return (
            <li key={e} className="row unit">
              <span className="grow">{label} <span className="muted small">{feed ? describe(feed) : "chưa khai"}</span></span>
              <button className="link" aria-label={`${feed ? "Sửa" : "Khai"} ${label} của ${m.code}`} onClick={() => setOpen({ module: id, entity: e })}>{feed ? "Sửa" : "Khai"}</button>
            </li>
          );
        })}
      </ul>
    );
  };
  const describe = (f: DataFeed) => [f.mode === "live" ? "hỏi trực tiếp" : `lấy bản sao mỗi ${every(f.every ?? "")}`, f.system_id && `từ ${systems[f.system_id]?.name ?? f.system_id}`,
    f.master && "bản gốc", f.fields && `${Object.keys(f.fields).length} trường riêng`].filter(Boolean).join(", ");
  return (
    <section className="stack section">
      <h2>Kết nối</h2>
      <p className="muted">Khai mỗi khối là phần mềm nào và số liệu nằm ở đâu. Địa chỉ và tài khoản không nhập ở đây, quản trị của doanh nghiệp nhập trên trang của họ.</p>
      {Object.entries(systems).sort(([, a], [, b]) => a.no - b.no).map(([id, s]) => (
        <article key={id} className="panel stack" aria-label={s.name}>
          {open && "system" in open && open.system === id ? <ConnectionForm draft={draft} known={known} id={id} onClose={close} /> : (
            <div className="row">
              <div className="grow"><h2>{s.no}. {s.name}</h2><span className="muted small">{soft(s)}{s.connection && `, ${{ vietnam: "dữ liệu ở Việt Nam", abroad: "dữ liệu ở nước ngoài", unknown: "chưa rõ dữ liệu đặt ở đâu" }[s.connection.data_location ?? "unknown"]}`}</span></div>
              <button className="link" aria-label={`Sửa kết nối ${s.name}`} onClick={() => setOpen({ system: id })}>Sửa</button>
            </div>
          )}
          {Object.entries(modules).filter(([, m]) => m.system_id === id).map(([mid, m]) => (
            <div key={mid}><h3>{catalog.module_types.find((t) => t.key === m.type)?.label ?? m.type}{m.label && ` ${m.label}`} <span className="muted small">{m.code}</span></h3>{lines(mid, m)}</div>
          ))}
        </article>
      ))}
    </section>
  );
}

function ConnectionForm({ draft, known, id, onClose }: { draft: Draft; known: DesignCatalog; id: string; onClose: () => void }) {
  const [before] = useState<SourceSystem>(draft.doc.systems[id]);
  const [c, setC] = useState<Partial<Connection>>(before.connection ?? { platform: "", data_location: "unknown" });
  const [roles, setRoles] = useState<[string, string][]>(Object.entries(before.external_roles ?? {}).map(([k, r]) => [k, r.label]));
  const adapter = known.platforms.find((p) => p.key === c.platform);
  const options: [string, string][] = [["", "Chưa chọn"], ...known.platforms.map((p): [string, string] => [p.key, p.name]), [OTHER, "Phần mềm khác, chưa có bộ nối"]];
  if (c.platform && !options.some(([k]) => k === c.platform)) options.push([c.platform, `${c.platform}, chưa có bộ nối`]);
  async function save() {
    const taken = Object.assign({}, ...Object.values(draft.doc.systems).map((s) => s.external_roles ?? {}), Object.fromEntries(roles));
    const kept: Record<string, { label: string }> = {};
    for (const [key, label] of roles) {
      if (!label.trim()) continue;
      const at = key.startsWith("xr_") ? key : newKey("xr_", label, taken);
      kept[at] = taken[at] = { label: label.trim() };
    }
    const { connection: _, external_roles: __, ...rest } = before;
    const connection = c.platform && { platform: c.platform, kind: adapter?.kind ?? c.kind ?? "api", data_location: c.data_location ?? "unknown", ...(adapter ? { adapter_version: adapter.version } : c.adapter_version ? { adapter_version: c.adapter_version } : {}) };
    return draft.save([{ section: "systems", key: id, before, value: { ...rest, ...(connection ? { connection } : {}), ...(Object.keys(kept).length ? { external_roles: kept } : {}) } }]);
  }
  return (
    <Form title={`Kết nối của ${before.name}`} onSave={save} onClose={onClose}>
      <Pick label="Phần mềm" value={c.platform ?? ""} options={options} onChange={(platform) => setC({ data_location: c.data_location, platform })} />
      {c.platform && !adapter && <Pick label="Cách nối" value={c.kind ?? "api"} options={KIND} onChange={(kind) => setC({ ...c, kind: kind as Connection["kind"] })} hint="Chưa có bộ nối nên số liệu chưa đọc được. Vẫn khai để giữ chỗ trong bản thiết kế." />}
      {c.platform && <Pick label="Dữ liệu đặt ở" value={c.data_location ?? "unknown"} options={WHERE} onChange={(x) => setC({ ...c, data_location: x as Connection["data_location"] })} />}
      <fieldset className="stack tight">
        <legend>Vai trò có sẵn trong phần mềm này</legend>
        {roles.map(([key, label], i) => (
          <div key={key} className="row">
            <input className="grow" aria-label={`Vai trò ${i + 1}`} maxLength={80} value={label} onChange={(e) => setRoles(roles.map((r, j) => (i === j ? [key, e.target.value] : r)))} />
            <button type="button" className="link" aria-label={`Bỏ vai trò ${label || i + 1}`} onClick={() => setRoles(roles.filter((_, j) => i !== j))}>Bỏ</button>
          </div>
        ))}
        <div><button type="button" onClick={() => setRoles([...roles, [`new${Date.now()}${roles.length}`, ""]])}>Thêm vai trò</button></div>
        <p className="muted small">Ví dụ “Kinh doanh” hay “Thủ kho” trong Odoo. Dùng khi phân quyền ở trang Vai trò.</p>
      </fieldset>
    </Form>
  );
}

function FeedForm({ draft, known, id, entity, onClose }: { draft: Draft; known: DesignCatalog; id: string; entity: string; onClose: () => void }) {
  const { systems, module_instances: modules } = draft.doc;
  const [before] = useState<ModuleInstance>(modules[id]);
  const kind = known.entities[entity];
  const was = before.data?.[entity];
  const elsewhere = Object.entries(modules).filter(([k, m]) => k !== id && m.data?.[entity]?.master).map(([, m]) => m.code);
  const [f, setF] = useState<DataFeed>(was ?? { mode: "live", master: !(kind.shared && elsewhere.length) });
  const [own, setOwn] = useState<Record<string, Column>>(f.fields ?? {});
  const at = f.system_id ?? before.system_id;
  const adapter = known.platforms.find((p) => p.key === systems[at]?.connection?.platform);
  const read = adapter ? adapter.entities[entity]?.read ?? "none" : null;
  const liveOk = read !== "list" && read !== "import"; // chưa đọc được thì để BA tự chọn, không đổi ngầm
  const mode = liveOk ? f.mode : "synced";
  const usual = adapter?.entities[entity]?.fields ?? {};
  async function save() {
    const fields: Record<string, Column> = {};
    for (const [k, x] of Object.entries(own)) {
      const table = x.table.trim(), field = x.field.trim();
      if (!table && !field) continue;
      if (!table || !field) return `“${kind.fields[k]?.label ?? k}”: điền cả bảng và trường, hoặc để trống cả hai`;
      fields[k] = { table, field };
    }
    const feed: DataFeed = { mode, ...(mode === "synced" ? { every: f.every ?? "1h" } : {}), ...(f.master ? { master: true } : {}),
      ...(at !== before.system_id ? { system_id: at } : {}), ...(Object.keys(fields).length ? { fields } : {}) };
    return draft.save([{ section: "module_instances", key: id, before, value: { ...before, data: { ...before.data, [entity]: feed } } }]);
  }
  function remove() {
    const { [entity]: _, ...left } = before.data ?? {};
    const { data: __, ...rest } = before;
    return draft.save([{ section: "module_instances", key: id, before, value: Object.keys(left).length ? { ...rest, data: left } : rest }]);
  }
  return (
    <Form title={`${kind.label} của ${before.code}`} onSave={save} onClose={onClose} onRemove={was && remove} removeWarning={`Không lấy ${kind.label.toLowerCase()} ở đây nữa?`}>
      <Pick label="Lấy từ" value={at} options={Object.entries(systems).map(([k, s]) => [k, s.name])} onChange={(system_id) => setF({ ...f, system_id })} />
      {read === "none" && <p className="note">{adapter!.name} chưa đọc được {kind.label.toLowerCase()}. Có thể lấy từ một khối dùng bảng tính Excel.</p>}
      <Pick label="Cách lấy" value={mode} options={[...(liveOk ? [["live", "Hỏi trực tiếp mỗi lần xem"] as [string, string]] : []), ["synced", read === "import" ? "Nạp file" : "Giữ một bản sao, cập nhật đều"]]} onChange={(x) => setF({ ...f, mode: x as DataFeed["mode"] })} />
      {mode === "synced" && <Pick label={read === "import" ? "Phải nạp mỗi" : "Cập nhật mỗi"} value={f.every ?? "1h"} options={EVERY.some(([k]) => k === (f.every ?? "1h")) ? EVERY : [...EVERY, [f.every!, f.every!]]} onChange={(x) => setF({ ...f, every: x })} />}
      <label className="check"><input type="checkbox" checked={!!f.master} onChange={(e) => setF({ ...f, master: e.target.checked })} />Đây là nơi giữ bản gốc</label>
      {elsewhere.length > 0 && <p className="muted small">{elsewhere.join(", ")} cũng đang giữ bản gốc. {kind.shared ? "Loại này cả doanh nghiệp chỉ có một nơi giữ." : "Mỗi đơn vị chỉ có một nơi giữ."}</p>}
      {read !== "import" && (
        <details open={Object.keys(own).length > 0}>
          <summary>Trường riêng của công ty</summary>
          <p className="muted small">Chỉ điền khi công ty dùng trường khác với mặc định, ví dụ trường tự thêm. Để trống là dùng mặc định ghi mờ trong ô.</p>
          <table><thead><tr><th>Thông tin</th><th>Bảng</th><th>Trường</th></tr></thead><tbody>
            {Object.entries(kind.fields).map(([k, x]) => {
              const now = own[k] ?? { table: "", field: "" };
              const cell = (part: keyof Column, name: string) => <input className="mono" aria-label={`${name} của ${x.label}`} placeholder={usual[k]?.[part] ?? "chưa có"} pattern="[A-Za-z_][A-Za-z0-9_.]{0,127}" title="Chữ không dấu, số, gạch dưới và dấu chấm" value={now[part]} onChange={(e) => setOwn({ ...own, [k]: { ...now, [part]: e.target.value } })} />;
              return <tr key={k}><td>{x.label}</td><td>{cell("table", "Bảng")}</td><td>{cell("field", "Trường")}</td></tr>;
            })}
          </tbody></table>
        </details>
      )}
    </Form>
  );
}
