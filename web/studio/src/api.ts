export type InstanceOut = {
  status: string;
  status_reason: string | null;
  url: string | null;
  operation: string | null;
  server: string;
  bundle_version: string;
  latest_version: string;
  upgrade_available: boolean;
  removed_at: string | null;
  purge_after: string | null;
  purged_at: string | null;
};

export type BusinessOut = {
  slug: string;
  name: string;
  business_types: string[];
  modules: string[];
  release_version: number;
  /** Người đang xem có quyền xóa hẳn hay không; chưa tới hạn thì vẫn phải chờ. */
  can_purge: boolean;
  instance: InstanceOut;
};

export type CatalogItem = { key: string; label: string };
export type Catalog = { business_types: CatalogItem[]; module_types: CatalogItem[] };

export type BusinessIn = {
  name: string;
  slug: string;
  admin_email?: string;
  business_types: string[];
  modules: string[];
  server?: string;
};

export type Server = { key: string; name: string; country: string; is_default: boolean };
export type Backup = { name: string; size: number; taken_at: string; label: string | null };

export type Me = { email: string; name: string; is_admin: boolean };
export type Account = Me & { id: string; active: boolean; has_password: boolean };
export type Member = { email: string; name: string };

/** Phiên đang dùng không còn nữa. Phiên nằm trong cookie mà mã trên trang không đọc được. */
export const UNAUTHORIZED_EVENT = "control-unauthorized";
const EXPECTS_401 = ["/api/login", "/api/me"];

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Lấy câu thông báo từ "detail" của FastAPI: chuỗi, {message}, hoặc danh sách lỗi kiểm dữ liệu. */
function detailMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => String((d as { msg?: string }).msg ?? "").replace(/^Value error, /, ""))
      .filter(Boolean)
      .join("; ");
  }
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  return `Lỗi ${status}`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !EXPECTS_401.includes(path)) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  if (!res.ok) throw new ApiError(res.status, detailMessage((data as { detail?: unknown }).detail, res.status));
  return data as T;
}

const at = (slug: string, action = "") => `/api/businesses/${encodeURIComponent(slug)}${action && `/${action}`}`;

export const api = {
  me: () => request<Me>("GET", "/api/me"),
  login: (email: string, password: string) => request<Me>("POST", "/api/login", { email, password }),
  logout: () => request<unknown>("POST", "/api/logout"),
  setPassword: (token: string, password: string) => request<Me>("POST", "/api/password", { token, password }),
  users: () => request<Account[]>("GET", "/api/users"),
  addUser: (body: Me) => request<{ user: Account; link: string }>("POST", "/api/users", body),
  newLink: (id: string) => request<{ link: string }>("POST", `/api/users/${id}/link`),
  setActive: (id: string, active: boolean) => request<Account>("PATCH", `/api/users/${id}`, { active }),
  members: (slug: string) => request<Member[]>("GET", at(slug, "members")),
  /** Chỉ gửi phần thay đổi: danh sách trên trang có thể đã cũ. */
  changeMembers: (slug: string, change: { add: string[] } | { remove: string[] }) =>
    request<Member[]>("PATCH", at(slug, "members"), change),
  catalog: () => request<Catalog>("GET", "/api/catalog"),
  listBusinesses: () => request<BusinessOut[]>("GET", "/api/businesses"),
  getBusiness: (slug: string) => request<BusinessOut>("GET", at(slug)),
  createBusiness: (body: BusinessIn) => request<BusinessOut>("POST", "/api/businesses", body),
  publish: (slug: string) => request<BusinessOut>("POST", at(slug, "publish")),
  retry: (slug: string) => request<BusinessOut>("POST", at(slug, "retry")),
  servers: () => request<Server[]>("GET", "/api/servers"),
  pause: (slug: string) => request<BusinessOut>("POST", at(slug, "pause")),
  resume: (slug: string) => request<BusinessOut>("POST", at(slug, "resume")),
  upgrade: (slug: string) => request<BusinessOut>("POST", at(slug, "upgrade")),
  upgradeAll: () => request<{ target: string; slugs: string[] }>("POST", "/api/upgrades"),
  remove: (slug: string, confirm_name: string) => request<BusinessOut>("POST", at(slug, "remove"), { confirm_name }),
  rebuild: (slug: string) => request<BusinessOut>("POST", at(slug, "rebuild")),
  purge: (slug: string, confirm_name: string) => request<BusinessOut>("POST", at(slug, "purge"), { confirm_name }),
  backups: (slug: string) => request<Backup[]>("GET", at(slug, "backups")),
  restore: (slug: string, backup: string, confirm_name: string) =>
    request<BusinessOut>("POST", at(slug, "restore"), { backup, confirm_name }),
};
