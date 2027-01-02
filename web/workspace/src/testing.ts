import { vi } from "vitest";
import type { BlockData, Me, Menu, People } from "./api";

export type Route = { method?: string; path: string | RegExp; status?: number; body?: unknown };

/** Thay fetch bằng bảng route; ghi lại các lần gọi. Trùng thì lấy cái đứng trước. */
export function mockFetch(routes: Route[]) {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, path: input, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const route = routes.find((r) => (typeof r.path === "string" ? r.path === input : r.path.test(input)) && (r.method ?? "GET") === method);
    if (!route) return new Response(JSON.stringify({ detail: `không có route giả ${method} ${input}` }), { status: 404 });
    return new Response(route.status === 204 ? null : JSON.stringify(route.body ?? {}), { status: route.status ?? 200 });
  }));
  return { calls };
}

export const LAN: Me = { name: "Lan", email: "lan@example.vn", business: "Minh Phát", trial: false, is_admin: false, next: null };
export const BOSS: Me = { ...LAN, name: "Thu", email: "thu@example.vn", is_admin: true };

export const data = (rows: BlockData["rows"], over: Partial<BlockData> = {}): BlockData =>
  ({ rows, more: false, as_of: "2026-12-30T03:00:00Z", sources: ["Odoo"], notes: [], sample: false, reason: null, ...over });

export const MENU: Menu = {
  roles: ["Nhân viên kinh doanh"], sample: false, org_units: {},
  menu: [{ view_id: "view_visits", group: "Đại lý", order: 0 }, { view_id: "view_stock", group: "Bán hàng", order: 1 }, { view_id: "view_kpi", group: "Bán hàng", order: 2 }],
  home: [{ view_id: "view_kpi", block: "revenue", size: "small" }],
  views: {
    view_visits: {
      label: "Lịch thăm đại lý", methods: [], filters: [{ key: "week", label: "Tuần", type: "date_range", options: null, value: ["2026-12-28", "2027-01-03"] }],
      blocks: [{ key: "calendar", kind: "calendar", title: null, size: "full", ready: true, show: { title: "customer_name", start: "start_at", end: "end_at", status: "status" } }],
    },
    view_stock: {
      label: "Tra tồn kho", methods: [], filters: [{ key: "q", label: "Mã hoặc tên hàng", type: "text", options: null, value: null }],
      blocks: [{ key: "list", kind: "table", title: null, size: "full", ready: true, show: { search_first: true, columns: {
        product_name: { label: "Tên hàng", order: 0 }, available: { label: "Bán được", format: "number", order: 1, total: true } } } },
      { key: "board", kind: "board", title: "Bảng", size: "full", ready: false, show: {} }],
    },
    view_kpi: {
      label: "KPI của tôi", methods: [], filters: [],
      blocks: [{ key: "revenue", kind: "metric", title: "Doanh số tháng", size: "small", ready: true, show: { value: "actual", target: "target", format: "money" } },
        { key: "by_week", kind: "chart", title: "Theo tuần", size: "half", ready: true, show: { shape: "column", x: "week", series: { actual: { label: "Doanh số", order: 0 } }, format: "money", limit_line: "target" } }],
    },
  },
};

export const PEOPLE: People = {
  people: [
    { id: "u1", name: "Thu", email: "thu@example.vn", trial: false, is_admin: true, active: true, has_password: true, sso: false, roles: [], sources: {} },
    { id: "u2", name: "Lan", email: "lan@example.vn", trial: false, is_admin: false, active: true, has_password: false, sso: false,
      roles: [{ role_id: "r_sale", org_unit_id: "ou_kd" }], sources: { sys_3: "17" } }],
  roles: [{ id: "r_sale", name: "Nhân viên kinh doanh" }, { id: "r_head", name: "Trưởng phòng" }],
  org_units: [{ id: "ou_1", name: "Minh Phát" }, { id: "ou_kd", name: "   Phòng Kinh doanh" }],
  systems: [{ id: "sys_3", name: "Odoo", linked: false }],
};
