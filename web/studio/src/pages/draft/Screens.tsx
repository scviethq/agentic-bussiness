import { useState } from "react";
import type { Catalog, DesignCatalog, Edit, HomeCard, MenuItem, Role, ViewDoc, ViewTemplate } from "../../api";
import { Checks, Form, Text } from "./Form";
import { Preview } from "./Preview";
import { filled, newKey, type Draft } from "./useDraft";
import { ViewForm } from "./ViewForm";

export const SIZE: [string, string][] = [["small", "Nhỏ"], ["half", "Nửa trang"], ["full", "Cả trang"]];
type Props = { slug: string; draft: Draft; catalog: Catalog; known: DesignCatalog };

/** Các khóa theo `order`, rồi đánh số lại từ 0. */
export const sorted = <T extends { order: number }>(all: Record<string, T> = {}): [string, T][] => Object.entries(all).sort((a, b) => a[1].order - b[1].order);
export const renumber = <T extends { order: number }>(all: [string, T][]): Record<string, T> => Object.fromEntries(all.map(([k, x], order) => [k, { ...x, order }]));
export function moved<T>(all: T[], at: number, by: number): T[] {
  const out = [...all], [one] = out.splice(at, 1);
  out.splice(at + by, 0, one);
  return out;
}

/** Phân hệ mà vai trò được đọc. */
const readable = (r: Role) => new Set(Object.values(r.system_access ?? {}).flatMap((a) => Object.keys(a.module_access)));

/** Mọi phân hệ mà các khối của màn hình đọc tới. */
const needs = (v: ViewDoc) => Object.values(v.blocks).flatMap((b) => [b.source, b.sources?.left, b.sources?.right].flatMap((s) => (s ? [s.module_instance_id ?? v.module_instance_id] : [])));

/** Đặt mẫu vào doanh nghiệp này: bỏ nút trỏ tới luồng hay màn hình chưa có. */
export function place(t: ViewTemplate, module: string, doc: Draft["doc"]): ViewDoc | null {
  const methods = Object.fromEntries(Object.entries(t.view.methods ?? {}).filter(([, m]) =>
    (!m.run.workflow_id || m.run.workflow_id in (doc.workflows ?? {})) && (!m.run.open_view_id || m.run.open_view_id in (doc.views ?? {}))));
  if (Object.values(t.view.blocks).some((b) => b.kind === "form" && !(b.show.submit! in methods))) return null;
  const { methods: _, ...rest } = t.view;
  return { ...rest, module_instance_id: module, ...(Object.keys(methods).length ? { methods } : {}) };
}

export function Screens({ slug, draft, catalog, known }: Props) {
  const { roles, views = {}, module_instances: modules } = draft.doc;
  const [role, setRole] = useState(() => Object.keys(roles).find((r) => roles[r].menu) ?? Object.keys(roles)[0] ?? "");
  const [editing, setEditing] = useState<string | null>(null); // khóa màn hình, "" là màn hình mới
  const [seen, setSeen] = useState<string | null>(null);
  const users = (id: string) => Object.values(roles).filter((r) => r.menu?.[id]).map((r) => r.label).join(", ");
  return (
    <>
      <section className="stack section">
        <h2>Từng vai trò thấy gì</h2>
        {!roles[role] ? <p className="muted">Chưa có vai trò nào. Hãy thêm ở trang Vai trò trước.</p> : (
          <>
            <label className="field"><span>Vai trò</span><select value={role} onChange={(e) => setRole(e.target.value)}>{Object.entries(roles).map(([k, r]) => <option key={k} value={k}>{r.label}</option>)}</select></label>
            <RoleScreens key={role} id={role} draft={draft} known={known} onAdded={setSeen} />
          </>
        )}
      </section>
      <section className="stack section">
        <h2>Các màn hình</h2>
        <p className="muted">Một màn hình dùng được cho nhiều vai trò. Sửa ở đây thì mọi vai trò có nó đều đổi theo.</p>
        <ul className="plain">
          {Object.entries(views).map(([id, v]) => editing === id ? (
            <li key={id}><ViewForm draft={draft} catalog={catalog} known={known} id={id} onClose={() => { setEditing(null); setSeen(id); }} /></li>
          ) : (
            <li key={id} className="stack tight">
              <div className="row unit">
                <span className="grow">{v.label} <span className="muted small">{modules[v.module_instance_id]?.code}{users(id) ? `, cho ${users(id)}` : ", chưa vai trò nào có"}</span></span>
                <button className="link" aria-expanded={seen === id} aria-label={`${seen === id ? "Đóng" : "Xem trước"} ${v.label}`} onClick={() => setSeen(seen === id ? null : id)}>{seen === id ? "Đóng" : "Xem trước"}</button>
                <button className="link" aria-label={`Sửa ${v.label}`} onClick={() => setEditing(id)}>Sửa</button>
              </div>
              {seen === id && <Preview slug={slug} id={id} view={v} />}
            </li>
          ))}
        </ul>
        {editing === "" ? <ViewForm draft={draft} catalog={catalog} known={known} onClose={(id) => { setEditing(null); if (id) setSeen(id); }} />
          : <div><button disabled={!Object.keys(modules).length} onClick={() => setEditing("")}>Màn hình mới</button></div>}
      </section>
    </>
  );
}

function RoleScreens({ id, draft, known, onAdded }: { id: string; draft: Draft; known: DesignCatalog; onAdded: (view: string) => void }) {
  const { roles, views = {}, module_instances: modules } = draft.doc;
  const role = roles[id], menu = sorted(role.menu), home = sorted(role.home);
  const [open, setOpen] = useState<string | null>(null);
  const [pick, setPick] = useState("");
  const [card, setCard] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const can = readable(role);
  const templates = known.view_templates.flatMap((t) => {
    const module = Object.keys(modules).find((m) => modules[m].type === t.module_type && can.has(m));
    const view = module && !Object.values(views).some((v) => v.template === t.view.template) && !(t.id in views) ? place(t, module, draft.doc) : null;
    return view ? [{ id: t.id, view }] : [];
  });
  const others = Object.entries(views).filter(([v, x]) => !role.menu?.[v] && can.has(x.module_instance_id) && needs(x).every((m) => can.has(m)));

  async function send(edits: Edit[]) {
    setBusy(true);
    const wrong = await draft.save(edits);
    setError(wrong);
    setBusy(false);
    return wrong;
  }
  function put(change: { menu?: Record<string, MenuItem>; home?: Record<string, HomeCard> }, first: Edit[] = []) {
    const { menu: m, home: h, ...rest } = { ...role, ...change };
    return send([...first, { section: "roles", key: id, before: role, value: { ...rest, ...(m && Object.keys(m).length ? { menu: m } : {}), ...(h && Object.keys(h).length ? { home: h } : {}) } }]);
  }
  async function add() {
    const t = templates.find((x) => `mau:${x.id}` === pick), at = t ? t.id : pick;
    const wrong = await put({ menu: { ...role.menu, [at]: { order: menu.length ? menu[menu.length - 1][1].order + 1 : 0 } } }, t ? [{ section: "views", key: at, before: null, value: t.view }] : []);
    if (!wrong) { setPick(""); onAdded(at); }
  }
  const drop = (v: string) => put({ menu: renumber(menu.filter(([k]) => k !== v)), home: renumber(home.filter(([, c]) => c.view_id !== v)) });
  const cards = menu.flatMap(([v]) => sorted(views[v]?.blocks).filter(([b, x]) => x.kind !== "form" && !home.some(([, c]) => c.view_id === v && c.block === b)).map(([b, x]): [string, string] => [`${v}|${b}`, `${views[v].label}${x.title ? ` › ${x.title}` : ""}`]));
  const [cardView, cardBlock] = card.split("|");
  return (
    <>
      {error && <p className="error" role="alert">{error}</p>}
      {!can.size && <p className="note">Vai trò này chưa được xem phân hệ nào nên chưa có màn hình để chọn. Hãy cấp quyền ở trang Vai trò.</p>}
      <h3>Menu</h3>
      <ul className="plain">
        {menu.map(([v, m], n) => open === v ? <li key={v}><MenuForm view={views[v]} item={m} onClose={() => setOpen(null)} onSave={(x) => put({ menu: { ...role.menu, [v]: x } })} onRemove={() => drop(v)} /></li> : (
          <li key={v} className="row">
            <span className="grow">{views[v]?.label ?? v} <span className="muted small">{[m.group, m.hide_methods && `giấu ${m.hide_methods.length} nút`].filter(Boolean).join(", ")}</span></span>
            <Move name={views[v]?.label ?? v} n={n} of={menu.length} busy={busy} onMove={(by) => void put({ menu: renumber(moved(menu, n, by)) })} />
            <button className="link" aria-label={`Sửa ${views[v]?.label ?? v} trong menu`} onClick={() => setOpen(v)}>Sửa</button>
          </li>
        ))}
      </ul>
      {(templates.length > 0 || others.length > 0) && (
        <div className="row">
          <select aria-label="Màn hình thêm vào menu" value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Chọn màn hình</option>
            {templates.length > 0 && <optgroup label="Mẫu có sẵn">{templates.map((t) => <option key={t.id} value={`mau:${t.id}`}>{t.view.label}</option>)}</optgroup>}
            {others.length > 0 && <optgroup label="Đã có trong bản nháp">{others.map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</optgroup>}
          </select>
          <button disabled={!pick || busy} onClick={() => void add()}>Thêm vào menu</button>
        </div>
      )}
      <h3>Trang chủ</h3>
      <ul className="plain">
        {home.map(([k, c], n) => {
          const view = views[c.view_id], name = `${view?.label ?? c.view_id}${view?.blocks[c.block]?.title ? ` › ${view.blocks[c.block].title}` : ""}`;
          return (
            <li key={k} className="row">
              <span className="grow">{name}</span>
              <select aria-label={`Cỡ của ${name}`} value={c.size ?? "half"} disabled={busy} onChange={(e) => void put({ home: { ...role.home, [k]: { ...c, size: e.target.value as HomeCard["size"] } } })}>{SIZE.map(([s, l]) => <option key={s} value={s}>{l}</option>)}</select>
              <Move name={name} n={n} of={home.length} busy={busy} onMove={(by) => void put({ home: renumber(moved(home, n, by)) })} />
              <button className="link" aria-label={`Bỏ ${name} khỏi trang chủ`} disabled={busy} onClick={() => void put({ home: renumber(home.filter(([x]) => x !== k)) })}>Bỏ</button>
            </li>
          );
        })}
      </ul>
      {cards.length > 0 ? (
        <div className="row">
          <select aria-label="Khối thêm vào trang chủ" value={card} onChange={(e) => setCard(e.target.value)}><option value="">Chọn khối</option>{cards.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          <button disabled={!cards.some(([k]) => k === card) || busy} onClick={async () => {
            const size = views[cardView].blocks[cardBlock].size;
            if (!await put({ home: { ...role.home, [newKey("card_", cardBlock, role.home ?? {})]: { view_id: cardView, block: cardBlock, order: home.length, ...(size ? { size } : {}) } } })) setCard("");
          }}>Thêm vào trang chủ</button>
        </div>
      ) : !home.length && <p className="muted">Thêm màn hình vào menu trước, rồi chọn khối nào hiện ngay ở trang chủ.</p>}
    </>
  );
}

export function Move({ name, n, of, busy, onMove }: { name: string; n: number; of: number; busy?: boolean; onMove: (by: number) => void }) {
  return <><button type="button" className="small" aria-label={`Đưa ${name} lên`} disabled={!n || busy} onClick={() => onMove(-1)}>↑</button><button type="button" className="small" aria-label={`Đưa ${name} xuống`} disabled={n === of - 1 || busy} onClick={() => onMove(1)}>↓</button></>;
}

function MenuForm({ view, item, onSave, onRemove, onClose }: { view?: ViewDoc; item: MenuItem; onSave: (m: MenuItem) => Promise<string | null>; onRemove: () => Promise<string | null>; onClose: () => void }) {
  const [m, setM] = useState(item);
  const buttons = Object.entries(view?.methods ?? {});
  return (
    <Form title={`${view?.label ?? "Màn hình"} trong menu`} onClose={onClose} onSave={() => onSave(filled({ ...m, group: m.group?.trim() }))} onRemove={onRemove} removeWarning="Bỏ khỏi menu và trang chủ của vai trò này? Màn hình vẫn còn trong bản nháp.">
      <Text label="Nhóm trong menu" value={m.group ?? ""} maxLength={60} autoFocus onChange={(group) => setM({ ...m, group })} hint="Các màn hình cùng nhóm đứng dưới một tiêu đề. Để trống cũng được." />
      {buttons.length > 0 && <Checks legend="Nút hiện cho vai trò này" value={buttons.map(([k]) => k).filter((k) => !m.hide_methods?.includes(k))} options={buttons.map(([k, x]) => [k, x.label])}
        onChange={(shown) => setM({ ...m, hide_methods: buttons.map(([k]) => k).filter((k) => !shown.includes(k)) })} hint="Giấu nút chỉ cho gọn. Quyền làm vẫn theo trang Vai trò." />}
    </Form>
  );
}
