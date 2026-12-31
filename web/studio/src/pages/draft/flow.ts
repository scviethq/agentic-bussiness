import type { DesignCatalog, Doc, Flow, FlowEnd, Next, Step, StepType } from "../../api";
import { inputName, plainKey, partKey, type Names } from "./parts";

/** Tính toán trên sơ đồ luồng. Không có giao diện ở đây. */

export const STEP_TYPES: [StepType, string, string][] = [
  ["human_task", "Giao việc cho người", "Người làm nhập hoặc xác nhận rồi mới đi tiếp"], ["tool", "Dùng phần mềm", "Đọc hoặc ghi vào phần mềm công ty đang dùng"],
  ["rule", "Hỏi bảng quyết định", "Đi hướng nào do quy tắc trả lời"], ["approval", "Xin duyệt", "Chờ người có thẩm quyền"], ["notify", "Gửi thông báo", "Báo cho người trong công ty hoặc khách"],
  ["wait_event", "Chờ phần mềm báo", "Ví dụ chờ kho giao xong"], ["timer", "Chờ một thời gian", ""], ["parallel", "Làm song song", "Mọi nhánh xong mới đi tiếp"], ["agent", "Nhờ AI đọc hoặc soạn", "Phải có người kiểm trước khi ghi"], ["subflow", "Chạy một luồng khác", ""]];
export const typeLabel = (t: StepType) => STEP_TYPES.find(([k]) => k === t)![1];
const RESULT: Record<FlowEnd["result"], string> = { success: "Hoàn tất", stopped: "Dừng", exception: "Chờ người xử lý" };
const ON: Record<string, string> = { done: "làm xong", expired: "quá hạn", approved: "được duyệt", rejected: "bị từ chối", received: "đã báo", returned: "trả lại để sửa", blocked: "bị chặn", ok: "chạy được" };
export const onLabel = (k: string) => ON[k] ?? plainKey(k);
/** Nhánh đi theo lúc mọi việc suôn sẻ. */
export const GOOD: Partial<Record<StepType, string>> = { human_task: "done", approval: "approved", wait_event: "received" };

export type Outlet = { id: string; label: string; to: string };

const caseLabel = (field: string, value: string) => (value === "true" ? "có" : value === "false" ? "không" : field === "action" ? { auto: "tự cho qua", approve: "cần duyệt", reject: "từ chối" }[value] ?? plainKey(value) : plainKey(value));

/** Các đường ra của một bước. */
export function outlets(s: Step): Outlet[] {
  const out: Outlet[] = [];
  if (typeof s.next === "string") out.push({ id: "next", label: "", to: s.next });
  else if (s.next) {
    const { field, cases } = s.next;
    out.push(...Object.entries(cases).map(([v, to]) => ({ id: `case:${v}`, label: caseLabel(field, v), to })), { id: "default", label: "còn lại", to: s.next.default });
  }
  out.push(...Object.entries(s.on ?? {}).map(([k, to]) => ({ id: `on:${k}`, label: onLabel(k), to })));
  out.push(...(s.branches ?? []).map((to, i) => ({ id: `branch:${i}`, label: `nhánh ${i + 1}`, to })));
  if (s.on_blocked) out.push({ id: "blocked", label: ON.blocked, to: s.on_blocked });
  return out;
}

export function setOutlet(s: Step, id: string, to: string): Step {
  const [kind, key] = [id.split(":")[0], id.slice(id.indexOf(":") + 1)];
  if (kind === "next") return { ...s, next: to };
  if (kind === "blocked") return { ...s, on_blocked: to };
  if (kind === "on") return { ...s, on: { ...s.on, [key]: to } };
  if (kind === "branch") return { ...s, branches: s.branches!.map((b, i) => (i === Number(key) ? to : b)) };
  const n = s.next as Exclude<Next, string>;
  return { ...s, next: kind === "default" ? { ...n, default: to } : { ...n, cases: { ...n.cases, [key]: to } } };
}

/** Đường chính, dùng khi bỏ bước này hoặc chèn bước mới vào sau nó. */
export const mainOutlet = (s: Step): Outlet | undefined => (s.type === "parallel" ? { id: "join", label: "", to: s.join! } : outlets(s).find((o) => o.id === `on:${GOOD[s.type]}`) ?? outlets(s)[0]);

/** Mọi bước tới được từ một bước, kể cả chính nó. */
export function reach(flow: Flow, from: string, seen = new Set<string>()): Set<string> {
  const s = flow.steps[from];
  if (!s || seen.has(from)) return seen;
  seen.add(from);
  for (const o of outlets(s)) reach(flow, o.to, seen);
  if (s.join) reach(flow, s.join, seen);
  return seen;
}

/** Nối được tới đâu mà không tạo thành vòng. */
export const targets = (flow: Flow, from: string): string[] => [...Object.keys(flow.steps).filter((k) => k !== from && !reach(flow, k).has(from)), ...Object.keys(flow.ends)];

export function endLabel(flow: Flow, key: string): string {
  const e = flow.ends[key];
  if (!e) return key;
  const same = Object.values(flow.ends).filter((x) => x.result === e.result).length > 1;
  return `${RESULT[e.result]}${same ? ` (${e.message ?? plainKey(key)})` : ""}`;
}
export const nodeLabel = (flow: Flow, key: string): string => { const s = flow.steps[key]; return s ? s.name ?? typeLabel(s.type) : key in flow.ends ? endLabel(flow, key) : `${key} (không còn)`; };

/** Các bước xếp theo thứ tự đi, để đọc thành danh sách. Bước mồ côi nằm cuối. */
export function inOrder(flow: Flow): string[] {
  const done = new Set<string>(), out: string[] = [];
  const walk = (k: string) => {
    if (done.has(k) || !flow.steps[k]) return;
    done.add(k);
    const s = flow.steps[k], main = mainOutlet(s)?.to, rest = outlets(s).map((o) => o.to).filter((t) => t !== main);
    if (s.join) walk(s.join); else if (main) walk(main);
    for (const t of [...rest].reverse()) walk(t);
    out.unshift(k);
  };
  walk(flow.first);
  return [...out, ...Object.keys(flow.steps).filter((k) => !done.has(k))];
}

/** Điểm kết thúc loại này; chưa có thì thêm. */
function endOf(flow: Flow, result: FlowEnd["result"]): [Flow, string] {
  const at = Object.keys(flow.ends).find((k) => flow.ends[k].result === result);
  if (at) return [flow, at];
  const key = partKey({ success: "done", stopped: "stopped", exception: "stuck" }[result], { ...flow.ends, ...flow.steps });
  return [{ ...flow, ends: { ...flow.ends, [key]: { result } } }, key];
}

export type Fresh = { doc: Doc; known: DesignCatalog };

/** Bước mới đã đủ các ô bắt buộc. Trả câu báo lỗi khi bản thiết kế chưa có thứ bước này cần. */
function fresh(type: StepType, to: string, stuck: string, stopped: string, { doc, known }: Fresh, self?: string): Step | string {
  const role = Object.keys(doc.roles)[0], modules = Object.entries(doc.module_instances);
  if (type === "human_task") return role ? { type, name: "Việc mới", role_id: role, at: "unit", expires_after: "1wd", on: { done: to, expired: stuck } } : "Chưa có vai trò nào. Hãy thêm ở trang Vai trò trước.";
  if (type === "approval") return role ? { type, name: "Xin duyệt", levels: [[{ role_id: role, at: "company" }]], expires_after: "1wd", on: { approved: to, rejected: stopped, expired: stopped } } : "Chưa có vai trò nào. Hãy thêm ở trang Vai trò trước.";
  if (type === "tool") {
    for (const [mid, m] of modules) for (const [tool, t] of Object.entries(known.tools)) if (t.module_type === m.type) return { type, name: t.label, tool, module_instance_id: mid, as: "system", next: to };
    return "Chưa có phân hệ nào có công cụ dùng được. Hãy khai ở trang Phần mềm trước.";
  }
  if (type === "wait_event") {
    for (const [mid, m] of modules) for (const [event, e] of Object.entries(known.events)) if (e.module_type === m.type) return { type, name: e.label, event, module_instance_id: mid, match: {}, expires_after: "7d", on: { received: to, expired: stuck } };
    return "Các phân hệ đang có chưa báo được sự kiện nào.";
  }
  if (type === "rule") {
    const rule = Object.entries(doc.rules ?? {}).find(([, r]) => r.kind === "dynamic" && !r.replaces);
    return rule ? { type, name: rule[1].name, rule_id: rule[0], next: to } : "Chưa có bảng quyết định nào. Hãy thêm ở trang Quy tắc trước.";
  }
  if (type === "agent") {
    const agent = Object.entries(doc.agents ?? {}).find(([, a]) => a.kind === "workflow_step");
    return agent ? { type, name: agent[1].label, agent_id: agent[0], output: { ket_qua: { type: "string", label: "Kết quả" } }, next: to } : "Chưa có agent nào chạy trong luồng. Hãy thêm ở mục Agent của trang này trước.";
  }
  if (type === "subflow") {
    const other = Object.entries(doc.workflows ?? {}).find(([k]) => k !== self);
    return other ? { type, name: other[1].name, workflow_id: other[0], next: to } : "Chưa có luồng nào khác để gọi.";
  }
  if (type === "timer") return { type, name: "Chờ", wait: "1d", next: to };
  return { type: "notify", name: "Thông báo", to: "requester", text: "Hồ sơ của bạn đã được xử lý.", next: to };
}

/** Chèn một bước vào một đường ra; `after` trống là chèn vào đầu luồng. */
export function insert(flow: Flow, after: string | null, outlet: string, type: StepType, at: Fresh, self?: string): { flow: Flow; key: string } | string {
  const from = after ? flow.steps[after] : null;
  const to = !from ? flow.first : outlet === "join" ? from.join! : outlets(from).find((o) => o.id === outlet)?.to;
  if (!to) return "Không còn đường này nữa";
  let f = flow, stuck = "", stopped = "";
  if (type === "human_task" || type === "wait_event") [f, stuck] = endOf(f, "exception");
  if (type === "approval") [f, stopped] = endOf(f, "stopped");
  const steps = { ...f.steps }, name = (t: string) => partKey(t, { ...steps, ...f.ends });
  let made: Step;
  const key = name(type === "human_task" ? "viec" : { tool: "buoc", rule: "xet", approval: "duyet", notify: "bao", wait_event: "cho", timer: "hen", parallel: "song_song", agent: "ai", subflow: "luong_con" }[type]);
  if (type === "parallel") {
    const branches: string[] = [];
    for (const n of [1, 2]) {
      const b = name("bao");
      steps[b] = { ...(fresh("notify", to, stuck, stopped, at) as Step), name: `Nhánh ${n}` };
      branches.push(b);
    }
    made = { type, name: "Làm song song", branches, join: to };
  } else {
    const got = fresh(type, to, stuck, stopped, at, self);
    if (typeof got === "string") return got;
    made = got;
  }
  steps[key] = made;
  if (after && from) steps[after] = outlet === "join" ? { ...from, join: key } : setOutlet(from, outlet, key);
  // Chèn ngay trước điểm gộp thì các nhánh cũng phải gộp vào bước mới.
  if (after && from && outlet === "join") for (const [k, s] of Object.entries(steps)) if (k !== key && k !== after && reach(flow, after).has(k) && !reach(flow, to).has(k)) steps[k] = outlets(s).filter((o) => o.to === to).reduce((x, o) => setOutlet(x, o.id, key), s);
  return { flow: { ...f, first: after ? f.first : key, steps }, key };
}

/** Bỏ một bước: những gì trỏ tới nó thì trỏ sang bước kế tiếp trên đường chính. */
export function removeStep(flow: Flow, key: string): Flow {
  const to = mainOutlet(flow.steps[key])?.to ?? Object.keys(flow.ends)[0], { [key]: _, ...left } = flow.steps;
  const steps = Object.fromEntries(Object.entries(left).map(([k, s]) => {
    let x = outlets(s).filter((o) => o.to === key).reduce((y, o) => setOutlet(y, o.id, to), s);
    if (x.join === key) x = { ...x, join: to };
    if (x.return_to?.step === key) { const { return_to: __, ...rest } = x; x = rest; }
    if (x.review_of === key) { const { review_of: __, ...rest } = x; x = rest; }
    return [k, x];
  }));
  return { ...flow, first: flow.first === key ? to : flow.first, steps };
}

/** Một bước để lại những dữ liệu gì cho bước sau. */
export function fieldsOf(flow: Flow, key: string, doc: Doc, known: DesignCatalog): Names {
  const s = flow.steps[key];
  if (!s) return {};
  if (s.type === "tool") {
    const out = known.tools[s.tool!]?.outputs ?? {};
    if (!s.for_each) return out;
    return { items: { label: "Kết quả từng dòng", type: "list" }, ...Object.fromEntries(Object.entries(out).filter(([, f]) => f.type === "boolean").map(([k, f]) => [`all_${k}`, { label: `Mọi dòng ${f.label.toLowerCase()}`, type: "boolean" }])) };
  }
  if (s.type === "rule") {
    const rows = Object.entries(doc.rules ?? {}).filter(([k, r]) => k === s.rule_id || r.replaces === s.rule_id).flatMap(([, r]) => r.rows ?? []);
    return { action: { label: "Kết quả", type: "string" }, levels: { label: "Các cấp duyệt", type: "levels" }, ...Object.fromEntries(rows.flatMap((r) => Object.entries(r.then.values ?? {})).map(([k, v]) => [k, { label: plainKey(k), type: typeof v === "boolean" ? "boolean" : "number" }])) };
  }
  if (s.type === "approval") return { outcome: { label: "Kết quả duyệt", type: "string" }, approver: { label: "Người duyệt", type: "string" }, reason: { label: "Lý do", type: "string" } };
  if (s.type === "wait_event") return known.events[s.event!]?.outputs ?? {};
  if (s.type === "subflow") return { end: { label: "Kết thúc ở", type: "string" } };
  return named(s.output, known);
}
const named = (all: Step["output"], known: DesignCatalog): Names => Object.fromEntries(Object.entries(all ?? {}).map(([k, f]) => [k, { label: inputName(k, f, known), type: f.type }]));

export function startFields(flow: Flow, known: DesignCatalog): Names {
  return flow.start.event ? known.events[flow.start.event.name]?.outputs ?? {} : named(flow.start.manual?.input, known);
}

export type Source = { ref: string; label: string; type: string };
/** Mọi dữ liệu chắc chắn đã có khi tới bước này. `have` do máy chủ tính. */
export function sources(flow: Flow, key: string, have: Record<string, string[]>, doc: Doc, known: DesignCatalog): Source[] {
  const from = (root: string, title: string, all: Names) => Object.entries(all).map(([k, n]) => ({ ref: `$${root}.${k}`, label: `${title}: ${n.label.charAt(0).toLowerCase()}${n.label.slice(1)}`, type: n.type }));
  const s = flow.steps[key], item = s?.for_each ? Object.fromEntries(Object.entries(known.tools[s.tool!]?.inputs ?? {}).filter(([, f]) => f.type !== "list")) : {};
  return [...from("item", "Dòng đang xét", item), ...from("start", "Lúc bắt đầu", startFields(flow, known)),
    ...inOrder(flow).filter((k) => have[key]?.includes(k)).flatMap((k) => from(k, nodeLabel(flow, k), fieldsOf(flow, k, doc, known))),
    ...Object.entries(doc.params ?? {}).map(([k, p]) => ({ ref: `$params.${k}`, label: `Con số: ${p.label}`, type: p.type }))];
}
const KIN = (t: string) => (["money", "percent", "number"].includes(t) ? "number" : ["boolean", "list", "object", "levels", "duration"].includes(t) ? t : "text");
/** Chỉ đưa ra những dữ liệu cùng loại; đang chọn thứ khác loại thì vẫn giữ. */
export const refsFor = (all: Source[], type: string | undefined, now?: unknown): [string, string][] => all.filter((s) => !type || KIN(s.type) === KIN(type) || s.ref === now).map((s) => [s.ref, s.label]);

/** Các trường của bước này mà bước sau hoặc chỗ rẽ nhánh sẽ đọc. */
export function needed(flow: Flow, key: string): string[] {
  const text = JSON.stringify(flow.steps), next = flow.steps[key].next;
  return [...new Set([...[...text.matchAll(new RegExp(`"\\$${key}\\.([A-Za-z0-9_]+)`, "g"))].map((m) => m[1]), ...(next && typeof next === "object" ? [next.field] : [])])];
}

/** Bước này đứng ở làn nào: phần mềm nó đụng tới, hoặc làn chung. */
export const laneOf = (s: Step | undefined, doc: Doc): string => (s?.module_instance_id ? doc.module_instances[s.module_instance_id]?.system_id ?? "" : "");

export const NODE = { width: 220, height: 76, gapX: 32, gapY: 64 };
export type Spot = { x: number; y: number };
export type Lane = { id: string; label: string; x: number; width: number };

/** Tự xếp: mỗi phần mềm một làn, đi từ trên xuống. */
export function arrange(flow: Flow, doc: Doc): { spots: Record<string, Spot>; lanes: Lane[] } {
  const order = inOrder(flow), rank: Record<string, number> = {};
  for (const k of order) rank[k] ??= 0;
  for (const k of order) for (const o of [...outlets(flow.steps[k]), ...(flow.steps[k].join ? [{ to: flow.steps[k].join! }] : [])]) if (o.to in flow.steps && order.indexOf(o.to) > order.indexOf(k)) rank[o.to] = Math.max(rank[o.to] ?? 0, rank[k] + 1);
  const last = Math.max(0, ...Object.values(rank)) + 1;
  for (const e of Object.keys(flow.ends)) rank[e] = last;
  // Điểm dừng dở nằm cột riêng, để dây tới đó không cắt qua đường chính.
  const all = [...order, ...Object.keys(flow.ends)], lane = (k: string) => (flow.ends[k] && flow.ends[k].result !== "success" ? "stop" : laneOf(flow.steps[k], doc));
  const lanes: Lane[] = [], spots: Record<string, Spot> = {};
  let x = 0;
  for (const id of ["stop", "", ...Object.keys(doc.systems)]) {
    const here = all.filter((k) => lane(k) === id);
    if (!here.length) continue;
    const seats: Record<number, number> = {};
    const seat = Object.fromEntries(here.map((k) => { seats[rank[k]] ??= 0; return [k, seats[rank[k]]++]; }));
    const wide = Math.max(...Object.values(seats));
    for (const k of here) spots[k] = { x: x + (seat[k] + (wide - seats[rank[k]]) / 2) * (NODE.width + NODE.gapX), y: rank[k] * (NODE.height + NODE.gapY) };
    const width = wide * (NODE.width + NODE.gapX);
    lanes.push({ id, label: id === "stop" ? "Dừng giữa chừng" : id ? doc.systems[id].name : "Người, quy tắc và nền tảng", x: x - NODE.gapX / 2, width });
    x += width;
  }
  return { spots, lanes };
}
