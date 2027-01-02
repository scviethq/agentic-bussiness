export type Me = {
  name: string; email: string; business: string; trial: boolean; is_admin: boolean;
  /** Còn phải làm gì trước khi vào. */
  next: "code" | "setup" | null;
};
export type Setup = { secret: string; held: string; qr: string[] };

export type Format = "text" | "number" | "money" | "percent" | "date" | "datetime" | "status" | "person";
export type Column = { label: string; format?: Format; order: number; total?: boolean };
export type Show = {
  value?: string; target?: string; compare_to?: string; format?: Format;
  columns?: Record<string, Column>; group_by?: string; search_first?: boolean;
  shape?: "column" | "stacked_column" | "bar" | "line"; x?: string; series?: Record<string, Column>; limit_line?: string;
  title?: string; start?: string; end?: string; person?: string; status?: string; submit?: string;
  row?: string; due?: string; column?: string; column_order?: string[]; fields?: Record<string, Column>;
  match?: Record<string, { left: string; right: string }>; values?: Record<string, { label: string; left: string; right: string }>; left_label?: string; right_label?: string;
};
export type BlockSpec = { key: string; kind: string; title: string | null; size: Size; show: Show; ready: boolean };
export type Size = "small" | "half" | "full";
export type FilterValue = string | [string, string] | null;
export type FilterSpec = { key: string; label: string; type: string; options: string[] | null; value: FilterValue };
export type FieldSpec = { key: string; label: string; type: string; required: boolean; default: unknown; pick: string | null };
export type Method = {
  key: string; label: string; kind: "start" | "open" | "export" | "write" | "ask"; block: string | null; event: string; confirm: string | null;
  with: Record<string, unknown>; target: string | null; units: Named[]; cannot: string | null; fields: FieldSpec[];
};
export type View = { label: string; blocks: BlockSpec[]; filters: FilterSpec[]; methods: Method[] };
export type Menu = {
  roles: string[];
  menu: { view_id: string; group: string | null; order: number }[];
  home: { view_id: string; block: string; size: Size }[];
  views: Record<string, View>;
  org_units: Record<string, string>;
  sample: boolean;
};
export type Row = Record<string, unknown>;
export type BlockData = { rows: Row[]; more: boolean; as_of: string | null; sources: string[]; notes: string[]; sample: boolean; reason: string | null };
export type Filters = Record<string, FilterValue>;

export type Held = { role_id: string; org_unit_id: string };
export type Named = { id: string; name: string };
export type Person = {
  id: string; name: string; email: string; trial: boolean; is_admin: boolean; active: boolean; has_password: boolean; sso: boolean;
  roles: Held[]; sources: Record<string, string>;
};
export type People = { people: Person[]; roles: Named[]; org_units: Named[]; systems: (Named & { linked: boolean })[] };
export type SsoKind = "google" | "microsoft" | "other";
export type SsoOffer = { on: boolean; kind: SsoKind | null; required: boolean };
export type SsoSetup = {
  kind: SsoKind | null; place: string; client_id: string; set_at: string | null; secret_lost: boolean; required: boolean; linked: number;
  back: string; moved: boolean; problem: string | null; problem_at: string | null;
};
export type NewPerson = { email: string; name: string; trial: boolean; is_admin: boolean; roles: Held[] };

export type Connection = {
  system_id: string; name: string; platform: string; way: "odoo" | "file" | "later"; holds: string[];
  url: string | null; database: string | null; login: string | null; key_set_at: string | null; key_lost: boolean; write_on: boolean; can_hold_orders: boolean;
  check: { at: string; version: number | null; reason: string | null; can_write: boolean; items: { label: string; reason: string | null; missing: string[] }[] } | null;
};
export type SourcePerson = { id: string; name: string; email: string };

export type Values = Record<string, unknown>;
export type Shown = { label: string; type: string; value: unknown };
export type Choice = { id: string; name: string; hint: string };
export type Preview = { figures: Shown[]; approval: string | null; problem: string | null };
export type Counts = { tasks: number; approvals: number; notices: number };
type Item = { id: string; title: string; input: Shown[] };
export type Inbox = {
  tasks: (Item & { run_id: string; kind: string; step: string; requester: string; note: string | null; due_at: string | null; created_at: string })[];
  approvals: (Item & { run_id: string; requester: string; due_at: string | null; created_at: string })[];
  mine: (Item & { status: string; started_at: string; ended_at: string | null; waiting: string | null })[];
  notices: { id: string; run_id: string; text: string; created_at: string; read_at: string | null }[];
};
export type Ask = {
  id: string; due_at: string | null; can_return: boolean; must_say_why: boolean; why: string; source: string | null; level: number; levels: number;
  facts: Shown[]; decided: { by: string; decision: string; reason: string | null; at: string }[];
};
export type RunTask = {
  id: string; kind: string; step: string; note: string | null; due_at: string | null; fields: FieldSpec[]; values: Values; needs: FieldSpec[]; can_skip: boolean; unclear: boolean;
  /** Số mà bước trước đã tính, để người này xem rồi mới đồng ý. */
  blocks: (Omit<BlockSpec, "ready"> & { rows: Row[]; more: boolean })[]; notes: string[];
};
export type Run = {
  id: string; title: string; status: string; reason: string | null; requester: string; org_unit: string; started_at: string; ended_at: string | null; waiting: string | null;
  input: Shown[]; lines: { at: string; step: string | null; text: string }[]; approvals: Ask[]; tasks: RunTask[];
  can_cancel: boolean; cancelling: boolean; can_pretend: boolean; sample: boolean;
};
export type Delegations = {
  roles: (Held & { name: string })[]; people: Named[];
  current: { id: number; mine: boolean; from_name: string; to_name: string; role: string; first_day: string; last_day: string }[];
};
export type NewDelegation = Held & { to_user: string; first_day: string; last_day: string };

export type Mention = { text: string; key: string; id: string };
export type Unsure = { text: string; choices: { code: string; hint: string }[] };
export type AiStep = { label: string; asked: { label: string; value: unknown }[]; at: string; sources?: string[]; as_of?: string; rows?: number; notes?: string[]; error?: string };
export type AiCard = { id: string; title: string; org_unit: string; input: Shown[]; status: "open" | "confirmed" | "dropped" | "old"; run_id: string | null };
export type AiTurn = { id: string; question: string; answer: string | null; status: "running" | "done" | "failed"; error: string | null; fake: boolean; at: string; steps: AiStep[]; cards: AiCard[] };
export type AiHome = { off: string | null; conversations: { id: string; at: string; title: string }[] };
export type AiSetup = {
  key: boolean; models: Record<string, string>; down: string | null; real_on_at: string | null;
  spent: number; calls: number; suspect: number; budget: number | null; stops: boolean; near: boolean;
};

export const UNAUTHORIZED_EVENT = "workspace:unauthorized";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Lấy câu thông báo từ "detail" của FastAPI: một câu, hoặc danh sách lỗi kiểm dữ liệu. */
function said(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const all = detail.map((d) => String((d as { msg?: string }).msg ?? "").replace(/^Value error, /, "")).filter(Boolean);
    if (all.length) return all.join("; ");
  }
  return status >= 500 ? "Máy chủ đang bận hoặc đang khởi động lại, hãy thử lại sau ít phút" : `Lỗi ${status}`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "Không kết nối được, hãy kiểm tra mạng rồi thử lại");
  }
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && path !== "/api/login" && path !== "/api/me") window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  if (!res.ok) throw new ApiError(res.status, said((data as { detail?: unknown }).detail, res.status));
  return data as T;
}

const connection = (id: string, what = "") => `/api/connections/${encodeURIComponent(id)}${what && `/${what}`}`;
const method = (view: string, key: string, what = "") => `/api/views/${encodeURIComponent(view)}/methods/${encodeURIComponent(key)}${what && `/${what}`}`;
const run = (id: string, what = "") => `/api/runs/${encodeURIComponent(id)}${what && `/${what}`}`;
const person = (id: string, what = "") => `/api/people/${encodeURIComponent(id)}${what && `/${what}`}`;

export const api = {
  me: () => request<Me>("GET", "/api/me"),
  login: (email: string, password: string) => request<Me>("POST", "/api/login", { email, password }),
  sso: () => request<SsoOffer>("GET", "/api/sso"),
  ssoSetup: () => request<SsoSetup>("GET", "/api/sso/setup"),
  saveSso: (body: { kind: SsoKind; place: string; client_id: string; secret: string | null }) => request<SsoSetup>("PUT", "/api/sso/setup", body),
  requireSso: (on: boolean) => request<SsoSetup>("POST", "/api/sso/required", { on }),
  dropSso: () => request<SsoSetup>("DELETE", "/api/sso/setup"),
  unlinkSso: (id: string) => request<Person[]>("DELETE", person(id, "sso")),
  logout: () => request<unknown>("POST", "/api/logout"),
  setPassword: (token: string, password: string) => request<Me>("POST", "/api/password", { token, password }),
  startSetup: () => request<Setup>("POST", "/api/second-step/setup"),
  secondStep: (code: string, held?: string) => request<Me>("POST", "/api/second-step", { code, held }),
  menu: () => request<Menu>("GET", "/api/me/menu"),
  block: (view: string, block: string, filters: Filters) =>
    request<BlockData>("GET", `/api/views/${encodeURIComponent(view)}/blocks/${encodeURIComponent(block)}?filters=${encodeURIComponent(JSON.stringify(filters))}`),
  start: (view: string, key: string, body: { request_id: string; org_unit_id: string; data: Values }) => request<{ run_id: string }>("POST", method(view, key), body),
  write: (view: string, key: string, body: { request_id: string; data: Values }) => request<unknown>("POST", method(view, key, "write"), body),
  preview: (view: string, key: string, body: { org_unit_id: string; data: Values }) => request<Preview>("POST", method(view, key, "preview"), body),
  pick: (key: string, q: string) => request<Choice[]>("GET", `/api/pick/${encodeURIComponent(key)}?q=${encodeURIComponent(q)}`),
  work: () => request<Inbox>("GET", "/api/work"),
  counts: () => request<Counts>("GET", "/api/work/counts"),
  readNotices: () => request<unknown>("POST", "/api/work/notices/read"),
  run: (id: string) => request<Run>("GET", run(id)),
  cancelRun: (id: string, reason: string) => request<unknown>("POST", run(id, "cancel"), { reason }),
  resolveRun: (id: string, body: { action: string; reason: string; data: Values; source_checked: boolean }) => request<unknown>("POST", run(id, "resolve"), body),
  pretend: (id: string) => request<unknown>("POST", run(id, "pretend")),
  completeTask: (id: string, data: Values) => request<unknown>("POST", `/api/tasks/${encodeURIComponent(id)}`, { data }),
  decide: (id: string, decision: string, reason: string | null) => request<unknown>("POST", `/api/approvals/${encodeURIComponent(id)}`, { decision, reason }),
  delegations: () => request<Delegations>("GET", "/api/delegations"),
  delegate: (body: NewDelegation) => request<unknown>("POST", "/api/delegations", body),
  endDelegation: (id: number) => request<unknown>("DELETE", `/api/delegations/${id}`),
  connections: () => request<Connection[]>("GET", "/api/connections"),
  saveConnection: (id: string, body: { url: string; database: string; login: string; key: string | null }) => request<Connection[]>("PUT", connection(id), body),
  checkConnection: (id: string) => request<Connection[]>("POST", connection(id, "check")),
  allowWriting: (id: string, on: boolean) => request<Connection[]>("POST", connection(id, "write"), { on }),
  removeConnection: (id: string) => request<Connection[]>("DELETE", connection(id)),
  sourcePeople: (id: string) => request<SourcePerson[]>("GET", connection(id, "people")),
  people: () => request<People>("GET", "/api/people"),
  addPerson: (body: NewPerson) => request<{ token: string | null }>("POST", "/api/people", body),
  newLink: (id: string) => request<{ token: string | null }>("POST", person(id, "link")),
  setRoles: (id: string, roles: Held[]) => request<Person[]>("PUT", person(id, "roles"), { roles }),
  setSources: (id: string, sources: Record<string, string>) => request<Person[]>("PUT", person(id, "sources"), { sources }),
  setRights: (id: string, change: { active?: boolean; is_admin?: boolean }) => request<Person[]>("PATCH", person(id), change),
  ai: () => request<AiHome>("GET", "/api/ai"),
  askAi: (body: { conversation_id: string | null; text: string; mentions: Mention[]; picked: Record<string, string> }) =>
    request<{ conversation_id: string; turn_id: string } | { unsure: Unsure[] }>("POST", "/api/ai/ask", body),
  talk: (id: string, version?: string) => request<{ version: string; running: boolean; turns: AiTurn[] | null }>("GET", `/api/ai/conversations/${encodeURIComponent(id)}${version ? `?version=${encodeURIComponent(version)}` : ""}`),
  removeTalk: (id: string) => request<unknown>("DELETE", `/api/ai/conversations/${encodeURIComponent(id)}`),
  decideCard: (id: string, yes: boolean) => request<{ run_id: string | null }>("POST", `/api/ai/cards/${encodeURIComponent(id)}`, { yes }),
  aiSetup: () => request<AiSetup>("GET", "/api/ai/settings"),
  saveAiKey: (key: string) => request<AiSetup>("PUT", "/api/ai/key", { key }),
  dropAiKey: () => request<AiSetup>("DELETE", "/api/ai/key"),
  allowAi: (on: boolean) => request<AiSetup>("POST", "/api/ai/real", { on }),
};
