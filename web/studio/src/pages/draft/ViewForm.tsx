import { useState } from "react";
import type { Catalog, DesignCatalog, Edit, ReadTool, ViewBlock, ViewDoc, ViewFilter, ViewMethod } from "../../api";
import { Form, Pick, Text } from "./Form";
import { Move, moved, renumber, SIZE, sorted } from "./Screens";
import { KINDS, start, ShowFields } from "./ShowFields";
import { newKey, type Draft } from "./useDraft";

const PERIOD: [string, string][] = [["today", "Hôm nay"], ["yesterday", "Hôm qua"], ["this_week", "Tuần này"], ["last_week", "Tuần trước"], ["next_week", "Tuần sau"], ["this_month", "Tháng này"], ["last_month", "Tháng trước"], ["this_quarter", "Quý này"], ["last_quarter", "Quý trước"], ["this_year", "Năm nay"]];
const FILTER = { period: { label: "Kỳ", type: "date_range", default: "this_month" }, q: { label: "Tìm", type: "text" } } as const;
const KIND: Record<string, string> = { ...Object.fromEntries(KINDS.map(([k, l]) => [k, l])), compare: "So khớp hai nguồn", form: "Biểu mẫu", record: "Một hồ sơ", custom: "Khối riêng" };
const text = (x: string) => x.trim();

/** Nối đầu vào của công cụ với bộ lọc đang có, thiếu thì thêm bộ lọc. */
export function bind(tool: ReadTool, filters: Record<string, ViewFilter>): { with: Record<string, string>; filters: Record<string, ViewFilter> } {
  const out = { ...filters }, bound: Record<string, string> = {};
  for (const need of tool.filters as (keyof typeof FILTER)[]) {
    const want = FILTER[need];
    let key = Object.keys(out).find((k) => out[k].type === want.type);
    if (!key) { key = need in out ? `${need}_2` : need; out[key] = { ...want }; }
    bound[need] = `$filters.${key}`;
  }
  return { with: bound, filters: out };
}

/** Bỏ mọi chỗ trỏ tới những khối, nút không còn: nút của khối ấy, thẻ trang chủ, danh sách nút giấu. */
function cleanRoles(draft: Draft, id: string, view: ViewDoc | null): Edit[] {
  return Object.entries(draft.doc.roles).flatMap(([key, role]): Edit[] => {
    const { menu, home, ...rest } = role;
    const items = Object.entries(menu ?? {}).filter(([v]) => view || v !== id).map(([v, m]) => {
      if (v !== id || !m.hide_methods) return [v, m] as const;
      const { hide_methods, ...left } = m, kept = hide_methods.filter((x) => view?.methods?.[x]);
      return [v, kept.length ? { ...left, hide_methods: kept } : left] as const;
    });
    const cards = Object.entries(home ?? {}).filter(([, c]) => c.view_id !== id || view?.blocks[c.block]);
    const value = { ...rest, ...(items.length ? { menu: Object.fromEntries(items) } : {}), ...(cards.length ? { home: Object.fromEntries(cards) } : {}) };
    return JSON.stringify([menu ?? {}, home ?? {}]) === JSON.stringify([Object.fromEntries(items), Object.fromEntries(cards)]) ? [] : [{ section: "roles", key, before: role, value }];
  });
}

export function ViewForm({ draft, catalog, known, id, onClose }: { draft: Draft; catalog: Catalog; known: DesignCatalog; id?: string; onClose: (id?: string) => void }) {
  const { views = {}, module_instances: modules, roles, workflows = {} } = draft.doc;
  const [before] = useState<ViewDoc | null>(id ? views[id] : null);
  const [v, setV] = useState<ViewDoc>(before ?? { label: "", module_instance_id: Object.keys(modules)[0], blocks: {} });
  const [open, setOpen] = useState<string | null>(null);
  const [data, setData] = useState("");
  const [kind, setKind] = useState("");
  const [made, setMade] = useState<string | undefined>();
  const set = (change: Partial<ViewDoc>) => setV((old) => ({ ...old, ...change }));
  const blocks = sorted(v.blocks), filters = v.filters ?? {}, methods = v.methods ?? {};
  const named = (mid: string) => `${catalog.module_types.find((t) => t.key === modules[mid]?.type)?.label ?? ""} ${modules[mid]?.code ?? mid}`.trim();
  const tools = Object.keys(modules).flatMap((mid) => Object.entries(known.read_tools).filter(([, t]) => t.module_type === modules[mid].type).map(([k, t]) => ({ key: `${mid}|${k}`, mid, name: k, tool: t })));
  const chosen = tools.find((t) => t.key === data);
  const kinds = chosen ? KINDS.filter(([k]) => start(k, chosen.tool)) : [];
  const blockName = (b: ViewBlock) => b.title ?? KIND[b.kind] ?? b.kind;

  function addBlock() {
    if (!chosen) return;
    const use = kinds.some(([k]) => k === kind) ? kind : kinds[0][0];
    const bound = bind(chosen.tool, filters), key = newKey("", use, v.blocks), home = blocks.length ? v.module_instance_id : chosen.mid; // khối đầu tiên quyết định màn hình thuộc phân hệ nào
    set({
      module_instance_id: home,
      filters: bound.filters,
      blocks: { ...v.blocks, [key]: { kind: use, title: chosen.tool.label, order: blocks.length ? blocks[blocks.length - 1][1].order + 1 : 0, size: use === "metric" ? "small" : use === "chart" ? "half" : "full", show: start(use, chosen.tool)!,
        source: { tool: chosen.name, ...(chosen.mid !== home ? { module_instance_id: chosen.mid } : {}), ...(Object.keys(bound.with).length ? { with: bound.with } : {}) } } },
    });
    setOpen(key);
    setData("");
    setKind("");
  }
  const putBlock = (key: string, b: ViewBlock) => set({ blocks: { ...v.blocks, [key]: b } });
  function dropBlock(key: string) {
    const { [key]: _, ...left } = v.blocks;
    set({ blocks: renumber(sorted(left)), methods: Object.fromEntries(Object.entries(methods).filter(([, m]) => m.on.block !== key && m.run.export !== key)) });
  }
  const putMethod = (key: string, m: ViewMethod | null) => { const { [key]: _, ...left } = methods; set({ methods: m ? { ...methods, [key]: m } : left }); };
  function addOpen(block: string, target: string) {
    const fields = known.read_tools[v.blocks[block].source?.tool ?? ""]?.fields ?? {};
    const wants = Object.values(views[target].blocks).flatMap((b) => Object.keys((b.show as { inputs?: object }).inputs ?? {}));
    const carried = Object.fromEntries(wants.filter((w) => w in fields).map((w) => [w, `$row.${w}`]));
    putMethod(newKey("open_", target.replace(/^view_/, ""), methods), { label: views[target].label, on: { block, event: "row" }, run: { open_view_id: target }, ...(Object.keys(carried).length ? { with: carried } : {}) });
  }

  async function save() {
    if (!blocks.length) return "Thêm ít nhất một khối";
    const used = JSON.stringify([v.blocks, methods]);
    const was = JSON.stringify([before?.blocks, before?.methods]), points = (all: string, k: string) => all.includes(`"$filters.${k}"`);
    // Bộ lọc không còn khối nào dùng thì bỏ, trừ cái vốn đã để đó từ trước.
    const kept = Object.fromEntries(Object.entries(filters).filter(([k]) => points(used, k) || (before?.filters?.[k] && !points(was, k))));
    const { filters: _, methods: __, ...rest } = v;
    const tidy = Object.fromEntries(Object.entries(v.blocks).map(([k, b]) => { const { title, ...x } = b; return [k, title?.trim() ? { ...x, title: text(title) } : x]; }));
    const value: ViewDoc = { ...rest, label: text(v.label), blocks: tidy, ...(Object.keys(kept).length ? { filters: kept } : {}), ...(Object.keys(methods).length ? { methods } : {}) };
    const key = id ?? newKey("view_", v.label, views);
    const wrong = await draft.save([{ section: "views", key, before, value }, ...(id ? cleanRoles(draft, id, value) : [])]);
    if (!wrong) setMade(key);
    return wrong;
  }
  const users = id ? Object.values(roles).filter((r) => r.menu?.[id]).map((r) => r.label) : [];
  const tables = blocks.filter(([k, b]) => b.kind === "table" && !Object.values(methods).some((m) => m.run.export === k));
  const rowed = blocks.filter(([, b]) => ["table", "calendar", "board", "gantt"].includes(b.kind));
  const flows = Object.entries(workflows).filter(([k, w]) => w.start.manual && !Object.values(methods).some((m) => m.run.workflow_id === k));
  const period = Object.keys(filters).find((k) => filters[k].type === "date_range");
  const targets = Object.entries(views).filter(([k]) => k !== id && !Object.values(methods).some((m) => m.run.open_view_id === k));
  return (
    <Form title={before ? `Sửa màn hình ${before.label}` : "Màn hình mới"} onSave={save} onClose={() => onClose(made)}
      onRemove={before ? () => draft.save([{ section: "views", key: id!, before, value: null }, ...cleanRoles(draft, id!, null)]) : undefined}
      removeWarning={`Bỏ ${before?.label}?${users.length ? ` ${users.join(", ")} sẽ mất màn hình này.` : ""}`}>
      <Text label="Tên màn hình" value={v.label} required maxLength={80} autoFocus onChange={(label) => set({ label })} />
      {blocks.length > 0 && <Pick label="Lấy dữ liệu ở" value={v.module_instance_id} options={Object.keys(modules).filter((m) => modules[m].type === modules[v.module_instance_id]?.type || m === v.module_instance_id).map((m) => [m, named(m)])} onChange={(module_instance_id) => set({ module_instance_id })} />}

      <h3>Khối</h3>
      <ul className="plain">
        {blocks.map(([k, b], n) => {
          const tool = known.read_tools[b.source?.tool ?? ""];
          return (
            <li key={k} className="stack tight field-row">
              <div className="row">
                <span className="grow">{blockName(b)} <span className="muted small">{KIND[b.kind]}{tool ? `, ${tool.label.toLowerCase()}` : ""}</span></span>
                <Move name={blockName(b)} n={n} of={blocks.length} onMove={(by) => set({ blocks: renumber(moved(blocks, n, by)) })} />
                <button type="button" className="link" aria-expanded={open === k} aria-label={`${open === k ? "Thu gọn" : "Sửa khối"} ${blockName(b)}`} onClick={() => setOpen(open === k ? null : k)}>{open === k ? "Thu gọn" : "Sửa"}</button>
                <button type="button" className="link" aria-label={`Bỏ khối ${blockName(b)}`} onClick={() => dropBlock(k)}>Bỏ</button>
              </div>
              {open === k && (
                <>
                  <Text label="Tiêu đề khối" value={b.title ?? ""} maxLength={120} onChange={(title) => putBlock(k, { ...b, title })} />
                  <Pick label="Cỡ" value={b.size ?? "full"} options={SIZE} onChange={(size) => putBlock(k, { ...b, size: size as ViewBlock["size"] })} />
                  {tool && KINDS.some(([x]) => x === b.kind) ? <ShowFields kind={b.kind} tool={tool} show={b.show} onChange={(show) => putBlock(k, { ...b, show })} />
                    : <p className="muted small">Phần bên trong khối này sửa bằng file.</p>}
                </>
              )}
            </li>
          );
        })}
      </ul>
      <fieldset className="stack tight">
        <legend>Thêm khối</legend>
        <Pick label="Dữ liệu" value={data} onChange={(x) => { setData(x); setKind(""); }} options={[["", "Chọn dữ liệu"], ...[...tools].sort((a, b) => Number(b.mid === v.module_instance_id) - Number(a.mid === v.module_instance_id)).map((t): [string, string] => [t.key, `${named(t.mid)}: ${t.tool.label}`])]} />
        {chosen && <Pick label="Vẽ thành" value={kind || kinds[0][0]} options={kinds} onChange={setKind} />}
        <div><button type="button" disabled={!chosen} onClick={addBlock}>Thêm khối</button></div>
      </fieldset>

      {Object.keys(filters).length > 0 && <h3>Bộ lọc</h3>}
      {Object.entries(filters).map(([k, f]) => (
        <div key={k} className="row field-row">
          <input aria-label={`Tên bộ lọc ${f.label}`} value={f.label} required maxLength={60} onChange={(e) => set({ filters: { ...filters, [k]: { ...f, label: e.target.value } } })} />
          {f.type === "date_range" && <select aria-label={`Lúc mở, ${f.label} là`} value={String(f.default ?? "this_month")} onChange={(e) => set({ filters: { ...filters, [k]: { ...f, default: e.target.value } } })}>{PERIOD.map(([p, l]) => <option key={p} value={p}>{l}</option>)}</select>}
        </div>
      ))}

      {(Object.keys(methods).length > 0 || blocks.length > 0) && <h3>Nút</h3>}
      {Object.entries(methods).map(([k, m]) => (
        <div key={k} className="row field-row">
          <input aria-label={`Tên nút ${m.label}`} value={m.label} required maxLength={60} onChange={(e) => putMethod(k, { ...m, label: e.target.value })} />
          <span className="muted small">{does(m, views, workflows)}</span>
          {m.run.ask_agent !== undefined && <input aria-label={`Câu hỏi của nút ${m.label}`} className="grow" value={m.run.ask_agent} required maxLength={500} onChange={(e) => putMethod(k, { ...m, run: { ask_agent: e.target.value } })} />}
          <button type="button" className="link" aria-label={`Bỏ nút ${m.label}`} disabled={blocks.some(([, b]) => b.show.submit === k)} onClick={() => putMethod(k, null)}>Bỏ</button>
        </div>
      ))}
      {tables.map(([k, b]) => <div key={k}><button type="button" onClick={() => putMethod(newKey("export_", k, methods), { label: "Tải bảng tính", on: { event: "toolbar" }, run: { export: k } })}>Thêm nút tải bảng tính cho {blockName(b)}</button></div>)}
      {rowed.length > 0 && targets.length > 0 && (
        <select aria-label="Thêm nút mở màn hình khác" value="" onChange={(e) => { const [b, t] = e.target.value.split("|"); if (t) addOpen(b, t); }}>
          <option value="">Thêm nút trên từng dòng để mở màn hình khác</option>
          {rowed.flatMap(([k, b]) => targets.map(([t, x]) => <option key={`${k}|${t}`} value={`${k}|${t}`}>{rowed.length > 1 ? `${blockName(b)}: mở ${x.label}` : `Mở ${x.label}`}</option>))}
        </select>
      )}
      {blocks.length > 0 && flows.length > 0 && (
        <select aria-label="Thêm nút chạy luồng" value="" onChange={(e) => e.target.value && putMethod(newKey("run_", e.target.value.replace(/^wf_/, ""), methods), { label: workflows[e.target.value].name, on: { event: "toolbar" }, run: { workflow_id: e.target.value } })}>
          <option value="">Thêm nút chạy một luồng</option>
          {flows.map(([k, w]) => <option key={k} value={k}>{w.name}</option>)}
        </select>
      )}
      {blocks.length > 0 && <div><button type="button" onClick={() => putMethod(newKey("ask_", "ai", methods), { label: "Hỏi AI", on: { event: "toolbar" }, run: { ask_agent: "Có gì đáng chú ý ở màn hình này?" }, ...(period ? { with: { period: `$filters.${period}` } } : {}) })}>Thêm nút hỏi AI</button></div>}
    </Form>
  );
}

function does(m: ViewMethod, views: Record<string, ViewDoc>, workflows: Record<string, { name: string }>): string {
  const { run } = m;
  if (run.export) return "tải bảng tính";
  if (run.open_view_id) return `mở ${views[run.open_view_id]?.label ?? run.open_view_id}`;
  if (run.workflow_id) return `chạy luồng ${workflows[run.workflow_id]?.name ?? run.workflow_id}`;
  return run.ask_agent !== undefined ? "mở trang hỏi AI với câu" : m.on.event === "drag" ? "kéo trên lịch rồi ghi thẳng vào phần mềm" : "ghi thẳng vào phần mềm";
}
