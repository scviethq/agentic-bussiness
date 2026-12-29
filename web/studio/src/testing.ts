import { vi } from "vitest";
import type { BusinessOut, DesignOut, InstanceOut, Me, TrialOffer } from "./api";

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
    { key: "sales", label: "Bán hàng" },
    { key: "inventory", label: "Kho" },
  ],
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
      removed_at: null, purge_after: null, purged_at: null, ...instance,
    },
  };
}

export function design(over: Partial<DesignOut> = {}): DesignOut {
  return { revision: 3, findings: [], changes: [], releases: [], sources: "fake", unanswered: null, ...over };
}

export const OFFER: TrialOffer = {
  available: true, reason: null,
  flows: [
    { workflow_id: "wf_quick_order", name: "Đơn nhân viên nhập tay",
      fields: [{ name: "discount", label: "Chiết khấu", type: "percent", required: true }] },
    { workflow_id: "wf_spend", name: "Đề nghị chi tiền", fields: [
      { name: "amount", label: "Số tiền", type: "money", required: true },
      { name: "urgent", label: "Gấp", type: "boolean", required: false },
      { name: "days", label: "Số ngày", type: "number", required: false }] },
  ],
};
