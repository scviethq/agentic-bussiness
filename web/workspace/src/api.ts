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
  title?: string; start?: string; end?: string; person?: string; status?: string;
};
export type BlockSpec = { key: string; kind: string; title: string | null; size: Size; show: Show; ready: boolean };
export type Size = "small" | "half" | "full";
export type FilterValue = string | [string, string] | null;
export type FilterSpec = { key: string; label: string; type: string; options: string[] | null; value: FilterValue };
export type View = { label: string; blocks: BlockSpec[]; filters: FilterSpec[] };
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
  id: string; name: string; email: string; trial: boolean; is_admin: boolean; active: boolean; has_password: boolean;
  roles: Held[]; sources: Record<string, string>;
};
export type People = { people: Person[]; roles: Named[]; org_units: Named[]; systems: (Named & { linked: boolean })[] };
export type NewPerson = { email: string; name: string; trial: boolean; is_admin: boolean; roles: Held[] };

export type Connection = {
  system_id: string; name: string; platform: string; way: "odoo" | "file" | "later"; holds: string[];
  url: string | null; database: string | null; login: string | null; key_set_at: string | null; key_lost: boolean;
  check: { at: string; version: number | null; reason: string | null; can_write: boolean; items: { label: string; reason: string | null; missing: string[] }[] } | null;
};
export type SourcePerson = { id: string; name: string; email: string };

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
const person = (id: string, what = "") => `/api/people/${encodeURIComponent(id)}${what && `/${what}`}`;

export const api = {
  me: () => request<Me>("GET", "/api/me"),
  login: (email: string, password: string) => request<Me>("POST", "/api/login", { email, password }),
  logout: () => request<unknown>("POST", "/api/logout"),
  setPassword: (token: string, password: string) => request<Me>("POST", "/api/password", { token, password }),
  startSetup: () => request<Setup>("POST", "/api/second-step/setup"),
  secondStep: (code: string, held?: string) => request<Me>("POST", "/api/second-step", { code, held }),
  menu: () => request<Menu>("GET", "/api/me/menu"),
  block: (view: string, block: string, filters: Filters) =>
    request<BlockData>("GET", `/api/views/${encodeURIComponent(view)}/blocks/${encodeURIComponent(block)}?filters=${encodeURIComponent(JSON.stringify(filters))}`),
  connections: () => request<Connection[]>("GET", "/api/connections"),
  saveConnection: (id: string, body: { url: string; database: string; login: string; key: string | null }) => request<Connection[]>("PUT", connection(id), body),
  checkConnection: (id: string) => request<Connection[]>("POST", connection(id, "check")),
  removeConnection: (id: string) => request<Connection[]>("DELETE", connection(id)),
  sourcePeople: (id: string) => request<SourcePerson[]>("GET", connection(id, "people")),
  people: () => request<People>("GET", "/api/people"),
  addPerson: (body: NewPerson) => request<{ token: string }>("POST", "/api/people", body),
  newLink: (id: string) => request<{ token: string }>("POST", person(id, "link")),
  setRoles: (id: string, roles: Held[]) => request<Person[]>("PUT", person(id, "roles"), { roles }),
  setSources: (id: string, sources: Record<string, string>) => request<Person[]>("PUT", person(id, "sources"), { sources }),
  setRights: (id: string, change: { active?: boolean; is_admin?: boolean }) => request<Person[]>("PATCH", person(id), change),
};
