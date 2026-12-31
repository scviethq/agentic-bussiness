import { useState } from "react";
import type { Catalog, DesignCatalog, Duty, Edit, Profile, Role, Schedule, SourceSystem, Start } from "../../api";
import { Checks, Form, Pick, Text } from "./Form";
import { DAYS } from "./Organisation";
import { filled, newKey, type Draft } from "./useDraft";

const SCOPE: [string, string][] = [["group", "Mọi công ty"], ["company", "Công ty của mình"], ["branch", "Chi nhánh của mình"], ["unit", "Đơn vị của mình và bên dưới"], ["assigned", "Kho, đơn vị, dự án được giao"], ["own", "Chỉ hồ sơ của mình"]];
const BY: Record<Duty["performed_by"], string> = { person: "người làm", agent_draft: "AI soạn, người xác nhận", agent: "AI tự làm, chỉ đọc" };
type Open = { role: string } | { start: Role } | { duty: string; of: string } | { newDuty: string } | "owner" | "pick" | null;

/** Điền sẵn một vai trò theo mẫu, chỉ với những phân hệ doanh nghiệp có. */
function fromTemplate(draft: Draft, known: DesignCatalog, key: string): Role {
  const t = known.role_templates.find((x) => x.key === key);
  if (!t) return { label: "", scope: "own", enabled: true };
  const { module_instances: modules, systems, roles } = draft.doc;
  const access: NonNullable<Role["system_access"]> = {};
  for (const [mid, m] of Object.entries(modules)) {
    if (!t.access[m.type]) continue;
    const has = Object.keys(systems[m.system_id]?.external_roles ?? {});
    (access[m.system_id] ??= { external_role_ids: has.length === 1 ? has : [], module_access: {} }).module_access[mid] = t.access[m.type];
  }
  const taken = Object.assign({}, ...Object.values(roles).map((r) => r.duties ?? {})), duties: Record<string, Duty> = {};
  for (const [name, type, writes] of t.duties) {
    const on = Object.keys(modules).filter((mid) => modules[mid].type === type);
    if (!on.length) continue;
    const at = newKey("duty_", name, taken);
    taken[at] = 1;
    duties[at] = { name, module_instance_ids: on, writes, performed_by: "person", start: { manual: {} } };
  }
  return { label: t.label, scope: t.scope, enabled: true, template: t.key, ...(t.source_module_type ? { source_module_type: t.source_module_type } : {}),
    ...(Object.keys(access).length ? { system_access: access } : {}), ...(Object.keys(duties).length ? { duties } : {}) };
}

export function Roles({ draft, catalog, known }: { draft: Draft; catalog: Catalog; known: DesignCatalog }) {
  const [open, setOpen] = useState<Open>(null);
  const [template, setTemplate] = useState("");
  const { roles, module_instances: modules, business } = draft.doc;
  const close = () => setOpen(null);
  const is = (k: string) => open && typeof open === "object" && k in open ? (open as Record<string, unknown>)[k] : undefined;
  const policy = business.approval_policy;
  return (
    <>
      <section className="stack section">
        <h2>Chủ doanh nghiệp</h2>
        {open === "owner" ? <OwnerForm draft={draft} onClose={close} /> : (
          <div className="row">
            <span className="grow">{policy?.owner_role_id ? <>{roles[policy.owner_role_id]?.label ?? policy.owner_role_id}{policy.owner_self_approve && ", được tự duyệt hồ sơ mình lập"}</> : <span className="muted">Chưa chọn vai trò nào là chủ doanh nghiệp.</span>}</span>
            <button className="link" aria-label="Sửa chủ doanh nghiệp" onClick={() => setOpen("owner")}>Sửa</button>
          </div>
        )}
      </section>
      <section className="stack section">
        <h2>Vai trò</h2>
        <p className="muted">Mỗi vai trò được xem gì, ghi gì và làm việc gì. Ai giữ vai trò nào thì quản trị gán trên trang của doanh nghiệp.</p>
        {Object.entries(roles).map(([id, r]) => (
          is("role") === id ? <RoleForm key={id} draft={draft} catalog={catalog} id={id} start={r} onClose={close} /> : (
            <article key={id} className="panel stack tight" aria-label={r.label}>
              <div className="row"><h2 className="grow">{r.label}{!r.enabled && <span className="muted small"> đang tắt</span>}</h2><button className="link" aria-label={`Sửa ${r.label}`} onClick={() => setOpen({ role: id })}>Sửa</button></div>
              <span className="muted small">{SCOPE.find(([k]) => k === r.scope)?.[1]}</span>
              <span>{summary(r, modules) || <span className="muted">Chưa có quyền ở phân hệ nào.</span>}</span>
              <ul className="tree">
                {Object.entries(r.duties ?? {}).map(([did, d]) => <li key={did}>{is("duty") === did ? <DutyForm draft={draft} role={id} id={did} onClose={close} /> : (
                  <div className="row unit"><span className="grow">{d.name} <span className="muted small">{BY[d.performed_by]}, {when(d.start)}</span></span><button className="link" aria-label={`Sửa việc ${d.name}`} onClick={() => setOpen({ duty: did, of: id })}>Sửa</button></div>
                )}</li>)}
              </ul>
              {is("newDuty") === id ? <DutyForm draft={draft} role={id} onClose={close} /> : <div><button aria-label={`Thêm việc cho ${r.label}`} onClick={() => setOpen({ newDuty: id })}>Thêm việc</button></div>}
            </article>
          )
        ))}
        {is("start") ? <RoleForm key="new" draft={draft} catalog={catalog} start={is("start") as Role} onClose={close} /> : (
          <div className="row">
            <select aria-label="Mẫu vai trò" value={template} onChange={(e) => setTemplate(e.target.value)}>
              <option value="">Không dùng mẫu</option>
              {known.role_templates.filter((t) => !Object.values(roles).some((r) => r.template === t.key)).map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
            </select>
            <button onClick={() => { setOpen({ start: fromTemplate(draft, known, template) }); setTemplate(""); }}>Thêm vai trò</button>
          </div>
        )}
      </section>
    </>
  );
}

function summary(r: Role, modules: Draft["doc"]["module_instances"]) {
  const all = Object.values(r.system_access ?? {}).flatMap((a) => Object.entries(a.module_access));
  const of = (level: string) => all.filter(([, l]) => l === level).map(([m]) => modules[m]?.code ?? m).join(", ");
  return [of("write") && `Ghi: ${of("write")}`, of("read") && `Xem: ${of("read")}`].filter(Boolean).join(". ");
}

export function when(s?: Start): string {
  if (!s) return "chưa khai lúc nào làm";
  if (s.schedule) {
    const { time, days, month_day } = s.schedule;
    const on = month_day ? (month_day === "last" ? "ngày cuối tháng" : `ngày ${month_day} hằng tháng`) : days ? DAYS.filter(([d]) => days.includes(d)).map(([, l]) => l).join(", ") : "mọi ngày";
    return `${on} ${time.startsWith("$") ? "theo giờ doanh nghiệp tự đặt" : `lúc ${time}`}`;
  }
  return s.event ? "khi phần mềm nguồn báo" : s.assigned ? "khi được giao" : "khi có người bấm";
}

function OwnerForm({ draft, onClose }: { draft: Draft; onClose: () => void }) {
  const [before] = useState<Profile>(draft.doc.business);
  const [p, setP] = useState(before.approval_policy ?? {});
  const { approval_policy: _, ...rest } = before;
  const value = filled(p);
  return (
    <Form title="Chủ doanh nghiệp" onClose={onClose} onSave={() => draft.save([{ section: "business", before, value: { ...rest, ...(Object.keys(value).length ? { approval_policy: value } : {}) } }])}>
      <Pick label="Vai trò của chủ" value={p.owner_role_id ?? ""} options={[["", "Chưa chọn"], ...Object.entries(draft.doc.roles).map(([k, r]): [string, string] => [k, r.label])]} onChange={(owner_role_id) => setP({ ...p, owner_role_id })} />
      <label className="check"><input type="checkbox" checked={!!p.owner_self_approve} onChange={(e) => setP({ ...p, owner_self_approve: e.target.checked })} />Chủ được tự duyệt hồ sơ mình lập</label>
      <Pick label="Khi chỉ một người có quyền đổi con số" value={p.second_approval_fallback ?? "block"} options={[["block", "Không đổi được"], ["delay_24h", "Đổi được, sau 24 giờ mới có hiệu lực"]]} onChange={(x) => setP({ ...p, second_approval_fallback: x as "block" | "delay_24h" })} />
    </Form>
  );
}

function RoleForm({ draft, catalog, id, start, onClose }: { draft: Draft; catalog: Catalog; id?: string; start: Role; onClose: () => void }) {
  const { module_instances: modules, systems, roles, business } = draft.doc;
  const [before] = useState<Role | null>(id ? roles[id] : null);
  const [seen] = useState<Record<string, SourceSystem>>(systems);
  const [r, setR] = useState(start);
  const [access, setAccess] = useState(start.system_access ?? {});
  // Vai trò có sẵn trong phần mềm là bắt buộc. Phần mềm chưa khai vai trò nào thì gõ luôn ở đây.
  const [fresh, setFresh] = useState<Record<string, string>>(() => Object.fromEntries(Object.keys(start.system_access ?? {}).filter((s) => !Object.keys(systems[s]?.external_roles ?? {}).length).map((s) => [s, start.label])));
  const set = (change: Partial<Role>) => setR({ ...r, ...change });
  const pairs: [string, string][] = Object.entries(modules).map(([mid, m]) => [m.system_id, mid]);
  for (const [s, a] of Object.entries(access)) for (const m of Object.keys(a.module_access)) if (!pairs.some(([x, y]) => x === s && y === m)) pairs.push([s, m]);
  const inUse = (s: string) => Object.keys(access[s]?.module_access ?? {}).length > 0;
  function level(s: string, m: string, to: string) {
    const a = access[s] ?? { external_role_ids: [], module_access: {} };
    const { [m]: _, ...left } = a.module_access;
    const all = Object.keys(systems[s]?.external_roles ?? {});
    setAccess({ ...access, [s]: { ...a, external_role_ids: a.external_role_ids.length || all.length !== 1 ? a.external_role_ids : all, module_access: to ? { ...left, [m]: to as "read" | "write" } : left } });
  }
  async function save() {
    const edits: Edit[] = [], out: NonNullable<Role["system_access"]> = {};
    const taken: Record<string, unknown> = Object.assign({}, ...Object.values(systems).map((s) => s.external_roles ?? {}));
    for (const [s, a] of Object.entries(access)) {
      if (!inUse(s)) continue;
      let ids = a.external_role_ids;
      const label = fresh[s]?.trim();
      if (label && seen[s]) {
        const xr = newKey("xr_", label, taken);
        taken[xr] = 1;
        edits.push({ section: "systems", key: s, before: seen[s], value: { ...seen[s], external_roles: { ...seen[s].external_roles, [xr]: { label } } } });
        ids = [...ids, xr];
      }
      if (!ids.length) return `Chọn vai trò này là ai trong ${systems[s]?.name ?? s}`;
      out[s] = { ...a, external_role_ids: ids };
    }
    const { system_access: _, ...rest } = r;
    const value = { ...filled({ ...rest, label: r.label.trim() }), ...(Object.keys(out).length ? { system_access: out } : {}) };
    return draft.save([...edits, { section: "roles", key: id ?? newKey("role_", r.label, roles), before, value }]);
  }
  const owner = id !== undefined && business.approval_policy?.owner_role_id === id;
  return (
    <Form title={before ? `Sửa ${before.label}` : "Thêm vai trò"} onSave={save} onClose={onClose}
      onRemove={before && !owner ? () => draft.save([{ section: "roles", key: id!, before, value: null }]) : undefined}
      removeWarning={`Bỏ ${before?.label}? Quy tắc và luồng đang gọi vai trò này sẽ báo lỗi cho tới khi sửa xong.`}>
      <Text label="Tên vai trò" value={r.label} required maxLength={80} autoFocus onChange={(label) => set({ label })} />
      <Pick label="Thấy dữ liệu của" value={r.scope} options={SCOPE} onChange={(scope) => set({ scope })} />
      <label className="check"><input type="checkbox" checked={r.enabled} onChange={(e) => set({ enabled: e.target.checked })} />Đang dùng</label>
      <Text label="Mô tả" value={r.description ?? ""} maxLength={2000} onChange={(description) => set({ description })} />
      {[...new Set(pairs.map(([s]) => s))].map((s) => {
        const xr = Object.entries(systems[s]?.external_roles ?? {});
        return (
          <fieldset key={s} className="stack tight">
            <legend>{systems[s]?.name ?? s}</legend>
            {pairs.filter(([x]) => x === s).map(([, m]) => {
              const name = modules[m] ? `${catalog.module_types.find((t) => t.key === modules[m].type)?.label ?? modules[m].type} ${modules[m].code}` : m;
              return <div key={m} className="row"><span className="grow">{name}</span><select aria-label={`Quyền ở ${name}`} value={access[s]?.module_access[m] ?? ""} onChange={(e) => level(s, m, e.target.value)}><option value="">Không có quyền</option><option value="read">Xem</option><option value="write">Xem và ghi</option></select></div>;
            })}
            {inUse(s) && (
              <>
                {xr.length > 0 && <Checks legend={`Trong ${systems[s].name}, vai trò này là`} value={access[s].external_role_ids} options={xr.map(([k, x]) => [k, x.label])} onChange={(external_role_ids) => setAccess({ ...access, [s]: { ...access[s], external_role_ids } })} />}
                <Text label={xr.length ? "Hoặc thêm vai trò khác" : `Trong ${systems[s]?.name ?? s}, vai trò này tên là`} value={fresh[s] ?? ""} maxLength={80} onChange={(x) => setFresh({ ...fresh, [s]: x })} />
              </>
            )}
          </fieldset>
        );
      })}
      {owner && <p className="muted small">Đây là vai trò của chủ doanh nghiệp nên không bỏ được.</p>}
    </Form>
  );
}

/** Chạy lúc nào. */
export function ScheduleFields({ value, onChange }: { value: Schedule; onChange: (v: Schedule) => void }) {
  return (
    <>
      {value.time.startsWith("$") ? <p className="muted">Giờ do doanh nghiệp tự đặt ở Con số của doanh nghiệp.</p> : <Text label="Lúc" type="time" required value={value.time} onChange={(time) => onChange({ ...value, time })} />}
      <Pick label="Ngày" value={value.month_day ? String(value.month_day) : ""} options={[["", "Theo thứ trong tuần"], ...Array.from({ length: 28 }, (_, i): [string, string] => [String(i + 1), `Ngày ${i + 1} hằng tháng`]), ["last", "Ngày cuối tháng"]]}
        onChange={(x) => { const { days: _, month_day: __, ...rest } = value; onChange(x ? { ...rest, month_day: x === "last" ? "last" : Number(x) } : rest); }} />
      {!value.month_day && <Checks legend="Thứ" value={value.days ?? []} options={DAYS} hint="Không chọn gì là mọi ngày." onChange={(days) => { const { days: _, ...rest } = value; onChange(days.length ? { ...rest, days: DAYS.map(([x]) => x).filter((x) => days.includes(x)) } : rest); }} />}
    </>
  );
}

function DutyForm({ draft, role, id, onClose }: { draft: Draft; role: string; id?: string; onClose: () => void }) {
  const { roles, module_instances: modules, workflows } = draft.doc;
  const [before] = useState<Role>(roles[role]);
  const was = id ? before.duties![id] : null;
  const mine = [...new Set(Object.values(before.system_access ?? {}).flatMap((a) => Object.keys(a.module_access)))];
  const [d, setD] = useState<Duty>(was ?? { name: "", module_instance_ids: mine.length === 1 ? mine : [], writes: false, performed_by: "person", start: { manual: {} } });
  const set = (change: Partial<Duty>) => setD({ ...d, ...change });
  const kind = d.start ? Object.keys(d.start)[0] : "";
  const plan = d.start?.schedule;
  const starts: [string, string][] = [["", "Chưa khai"], ["manual", "Có người bấm"], ["assigned", "Khi được giao"], ["schedule", "Theo lịch"]];
  if (was?.start?.event) starts.push(["event", "Khi phần mềm nguồn báo"]);
  const pick = (k: string) => set({ start: !k ? undefined : was?.start && k in was.start ? was.start : { [k]: k === "schedule" ? { time: "08:00" } : {} } });
  const keep = (duties: Record<string, Duty>) => { const { duties: _, ...rest } = before; return draft.save([{ section: "roles", key: role, before, value: Object.keys(duties).length ? { ...rest, duties } : rest }]); };
  async function save() {
    if (!d.module_instance_ids.length) return "Chọn ít nhất một phân hệ";
    const taken = Object.assign({}, ...Object.values(roles).map((r) => r.duties ?? {}));
    return keep({ ...before.duties, [id ?? newKey("duty_", d.name, taken)]: filled({ ...d, name: d.name.trim() }) });
  }
  const background = Object.entries(draft.doc.agents ?? {}).filter(([k, a]) => d.performed_by === "agent_draft" || a.kind === "background" || k === d.agent_id).map(([k, a]): [string, string] => [k, a.label]);
  const options = [...new Set([...mine, ...d.module_instance_ids])];
  return (
    <Form title={was ? `Sửa việc ${was.name}` : `Thêm việc cho ${before.label}`} onSave={save} onClose={onClose}
      onRemove={was ? () => { const { [id!]: _, ...left } = before.duties!; return keep(left); } : undefined} removeWarning={`Bỏ việc ${was?.name}?`}>
      <Text label="Tên việc" value={d.name} required maxLength={120} autoFocus onChange={(name) => set({ name })} />
      {options.length ? <Checks legend="Làm ở phân hệ" value={d.module_instance_ids} options={options.map((m) => [m, modules[m]?.code ?? m])} onChange={(module_instance_ids) => set({ module_instance_ids })} />
        : <p className="note">Vai trò này chưa có quyền ở phân hệ nào. Hãy cấp quyền trước.</p>}
      {d.performed_by !== "agent" && <label className="check"><input type="checkbox" checked={d.writes} onChange={(e) => set({ writes: e.target.checked })} />Có ghi dữ liệu</label>}
      <Pick label="Bắt đầu" value={kind} options={starts} onChange={pick} />
      {plan && <ScheduleFields value={plan} onChange={(schedule) => set({ start: { schedule } })} />}
      <Pick label="Ai làm" value={d.performed_by} options={Object.entries(BY)} onChange={(x) => { const { agent_id: _, ...rest } = d; setD({ ...rest, performed_by: x as Duty["performed_by"], ...(x === "person" ? {} : { agent_id: d.agent_id ?? background[0]?.[0] }), ...(x === "agent" ? { writes: false } : {}) }); }} />
      {d.performed_by !== "person" && (background.length ? <Pick label="Agent nào" value={d.agent_id ?? ""} options={background} onChange={(agent_id) => set({ agent_id })} /> : <p className="note">Chưa có agent nào. Hãy thêm ở trang Luồng trước.</p>)}
      <Pick label="Chạy luồng" value={d.workflow_id ?? ""} options={[["", "Không, làm trên màn hình"], ...Object.entries(workflows ?? {}).map(([k, w]): [string, string] => [k, w.name])]} onChange={(workflow_id) => set({ workflow_id })} hint={d.workflow_id ? "Người giữ vai trò này bắt đầu được luồng." : undefined} />
    </Form>
  );
}
