import { vi } from "vitest";
import type { BusinessNumber, BusinessOut, ConfigOut, DesignOut, InstanceOut, Me, NumbersState, NumberVersion, TrialOffer, DesignCatalog } from "./api";

export type Route = { method?: string; path: string; status?: number; body?: unknown };

/** Thay fetch bằng bảng route; ghi lại các lần gọi. */
export function mockFetch(routes: Route[]) {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const route = routes.find((r) => r.path === path && (r.method ?? "GET") === method);
    if (!route) return new Response(JSON.stringify({ detail: "không có route giả" }), { status: 404 });
    return new Response(route.status === 204 ? null : JSON.stringify(route.body ?? {}), {
      status: route.status ?? 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return { calls, fn };
}

export const ADMIN: Me = { email: "admin@example.vn", name: "", is_admin: true };
export const LAN: Me = { email: "lan@example.vn", name: "Lan", is_admin: false };

export const CATALOG = {
  business_types: [
    { key: "wholesale", label: "Bán buôn" },
    { key: "retail", label: "Bán lẻ" },
  ],
  module_types: [
    { key: "sales", label: "Bán hàng", code_prefix: "BAN" },
    { key: "inventory", label: "Kho", code_prefix: "KHO" },
  ],
};

export const KNOWN: DesignCatalog = {
  platforms: [
    { key: "odoo", name: "Odoo", version: "0.1", kind: "api", personal: { "res.partner": { name: "name", phone: "phone" } }, entities: {
      customer: { read: "live", fields: { customer_id: { table: "res.partner", field: "id" }, name: { table: "res.partner", field: "name" }, phone: { table: "res.partner", field: "phone" } } },
      order: { read: "live", fields: { order_id: { table: "sale.order", field: "id" } } }, sales_target: { read: "list", fields: {} } } },
    { key: "spreadsheet", name: "Bảng tính", version: "0.1", kind: "file", personal: {}, entities: { sales_target: { read: "import", fields: {} } } },
  ],
  entities: {
    order: { label: "Đơn bán", shared: false, module_type: "sales", fields: { order_id: { label: "Mã đơn", personal: null }, note: { label: "Ghi chú", personal: null } } },
    sales_target: { label: "Chỉ tiêu bán hàng", shared: false, module_type: "sales", fields: { amount: { label: "Chỉ tiêu", personal: null } } },
    customer: { label: "Khách hàng", shared: true, module_type: "crm", fields: { customer_id: { label: "Mã khách", personal: null }, name: { label: "Tên khách", personal: "name" }, phone: { label: "Điện thoại", personal: "phone" } } },
  },
  view_templates: [{ id: "view_my_orders", module_type: "sales", workflow_ids: [], view: { label: "Đơn của tôi", template: "sales.my_orders", filters: { period: { label: "Ngày đặt", type: "date_range", default: "this_month" } },
    blocks: { list: { kind: "table", order: 0, size: "full", source: { tool: "sales.list_orders", with: { period: "$filters.period" } }, show: { columns: { order_code: { label: "Số đơn", order: 0 } } } } } } }],
  tools: {
    "sales.quote_order": { label: "Tính giá trị một đơn", module_type: "sales", risk: "read", inputs: { customer_id: { label: "Khách", type: "string", required: true } }, outputs: { total: { label: "Giá trị đơn", type: "money", required: false }, below_floor: { label: "Có dòng dưới giá sàn", type: "boolean", required: false } } },
    "sales.create_order": { label: "Tạo đơn bán", module_type: "sales", risk: "confirm", inputs: { customer_id: { label: "Khách", type: "string", required: true }, discount: { label: "Chiết khấu", type: "percent", required: false } }, outputs: { order_id: { label: "Mã đơn", type: "string", required: false } }, undo: "sales.cancel_order" },
    "sales.cancel_order": { label: "Hủy đơn bán", module_type: "sales", risk: "confirm_strong", inputs: { order_id: { label: "Đơn", type: "string", required: true } }, outputs: {} },
    "inventory.reserve": { label: "Giữ hàng", module_type: "inventory", risk: "workflow_only", inputs: { order_value: { label: "Giá trị đơn", type: "money", required: true } }, outputs: { reserved: { label: "Đã giữ đủ hàng", type: "boolean", required: false } } },
  },
  events: {},
  read_tools: {
    "sales.list_orders": { label: "Các đơn bán", module_type: "sales", filters: ["period"], fields: { order_id: { label: "Mã đơn", format: "text" }, order_code: { label: "Số đơn", format: "text" }, ordered_at: { label: "Ngày đặt", format: "datetime" }, amount: { label: "Giá trị", format: "money" }, status: { label: "Trạng thái", format: "status" } } },
    "crm.find": { label: "Tìm khách", module_type: "crm", filters: ["q"], fields: { customer_name: { label: "Tên khách", format: "person" } } },
  },
  role_templates: [{ key: "sales_rep", label: "Nhân viên kinh doanh", scope: "own", source_module_type: "sales", access: { sales: "write", crm: "write" }, duties: [["Thăm đại lý", "sales", true]] }],
};

export function business(instance: Partial<InstanceOut> & { status: string }): BusinessOut {
  return {
    slug: "duc-anh",
    name: "Công ty Đức Anh",
    business_types: ["wholesale"],
    modules: ["sales"],
    can_purge: true,
    release_version: instance.status === "draft" ? 0 : 1,
    running_version: instance.status === "draft" || instance.status === "provisioning" ? null : 1,
    instance: {
      status_reason: null, url: null, operation: instance.status === "provisioning" ? "provision" : null,
      server: "local", bundle_version: "0.1.0", latest_version: "0.1.0", upgrade_available: false,
      removed_at: null, purge_after: null, purged_at: null, site: null, ...instance,
    },
  };
}

export function design(over: Partial<DesignOut> = {}): DesignOut {
  return { revision: 3, template: null, findings: [], changes: [], releases: [], sources: "fake", unanswered: null, ...over };
}

export const OFFER: TrialOffer = {
  available: true, reason: null, customer_from_file: false,
  flows: [
    { workflow_id: "wf_quick_order", name: "Đơn nhân viên nhập tay",
      fields: [{ name: "discount", label: "Chiết khấu", type: "percent", required: true }] },
    { workflow_id: "wf_spend", name: "Đề nghị chi tiền", fields: [
      { name: "amount", label: "Số tiền", type: "money", required: true },
      { name: "urgent", label: "Gấp", type: "boolean", required: false },
      { name: "days", label: "Số ngày", type: "number", required: false }] },
  ],
};

export function businessNumber(over: Partial<BusinessNumber> = {}): BusinessNumber {
  return {
    param: "self_approve_max", label: "Mức chiết khấu tự duyệt", type: "percent", description: null, unit: "%",
    default: 5, value: 5, min: 0, max: 10, options: null, version: null, fallen_back: false, held: false, planned: [],
    second_approval: true, per_org_unit: false, units: [], ...over,
  };
}

export function numberVersion(over: Partial<NumberVersion> = {}): NumberVersion {
  return {
    no: 1, kind: "params", status: "waiting", reason: "Khuyến mãi Tết", proposed_by: "lan@example.vn",
    proposed_at: "2026-12-30T02:00:00Z", effective_at: null, decided_by: null, decided_at: null, decision_note: null,
    changes: [{ param: "self_approve_max", org_unit_id: null, value: 7 }], ...over,
  };
}

export function config(state: Partial<NumbersState> = {}, over: Partial<ConfigOut> = {}): ConfigOut {
  return {
    available: true, reason: null, others: true, held: [], ...over,
    state: { base: 0, params: [businessNumber()], versions: [], holidays: [], org_units: { ou_kd: "Phòng Kinh doanh", ou_bd: "Chi nhánh Bình Dương" }, ...state },
  };
}
