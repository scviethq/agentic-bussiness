import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Doc, Edit, ViewDoc } from "../../api";
import { CATALOG, KNOWN, design, mockFetch } from "../../testing";
import { DraftPages } from "./DraftPages";
import { bind } from "./ViewForm";
import { start } from "./ShowFields";

const ORDERS: ViewDoc = { ...KNOWN.view_templates[0].view, label: "Đơn hàng", template: "sales.khac", module_instance_id: "mi_ban1",
  methods: { tai: { label: "Tải", on: { event: "toolbar" }, run: { export: "list" } } } };
const DOC: Doc = {
  business: { name: "Đức Anh", business_types: ["wholesale"], structure: "single_company" }, org_units: { ou_root: { kind: "company", name: "Đức Anh", parent_id: null } },
  systems: { sys_1: { no: 1, name: "Phần mềm chính" } }, module_instances: { mi_ban1: { type: "sales", code: "BAN-01", system_id: "sys_1" }, mi_crm1: { type: "crm", code: "KH-01", system_id: "sys_1" } },
  roles: { role_nv: { label: "Nhân viên", scope: "own", enabled: true, system_access: { sys_1: { external_role_ids: ["xr"], module_access: { mi_ban1: "read" } } },
    menu: { view_don: { order: 0, hide_methods: ["tai"] } }, home: { card_list: { view_id: "view_don", block: "list", order: 0 } } }, role_kho: { label: "Thủ kho", scope: "own", enabled: true } },
  views: { view_don: ORDERS },
};
const AT = "/api/businesses/duc-anh/design";

function open(doc: Doc = DOC) {
  const shown = { label: "Đơn hàng", range: ["2026-12-01", "2026-12-31"], blocks: [{ key: "list", kind: "table", title: "Các đơn", size: "full", ready: true, rows: [{ order_code: "MAU-7" }], more: false, reason: null, missing: ["Đơn bán"], show: ORDERS.blocks.list.show },
    { key: "x", kind: "form", title: "Nhập", size: "full", ready: true, rows: [], more: false, reason: "Biểu mẫu nhập liệu", missing: [], show: {} }] };
  const { calls } = mockFetch([{ path: `${AT}/doc`, body: { revision: 1, doc } }, { path: AT, body: design() }, { path: "/api/catalog", body: CATALOG }, { path: "/api/catalog/design", body: KNOWN },
    { path: `${AT}/preview/view_don`, body: shown }, { path: `${AT}/preview/view_my_orders`, body: shown }, { method: "PATCH", path: `${AT}/items`, body: { revision: 2, doc } }]);
  render(<DraftPages slug="duc-anh" step="man-hinh" />);
  return { user: userEvent.setup(), sent: () => calls.filter((c) => c.method === "PATCH").flatMap((c) => (c.body as { edits: Edit[] }).edits) };
}

test("thêm một màn hình mẫu vào menu trong một lần lưu", async () => {
  const { user, sent } = open();
  await user.selectOptions(await screen.findByLabelText("Màn hình thêm vào menu"), "Đơn của tôi");
  await user.click(screen.getByRole("button", { name: "Thêm vào menu" }));
  const [view, role] = sent();
  expect([view.section, view.key, (view.value as ViewDoc).module_instance_id]).toEqual(["views", "view_my_orders", "mi_ban1"]);
  expect((role.value as { menu: unknown }).menu).toEqual({ view_don: { order: 0, hide_methods: ["tai"] }, view_my_orders: { order: 1 } });
});

test("vai trò chưa có quyền thì nói vì sao chưa có màn hình để chọn", async () => {
  const { user } = open();
  await user.selectOptions(await screen.findByLabelText("Vai trò"), "Thủ kho");
  expect(screen.getByText(/chưa được xem phân hệ nào/)).toBeInTheDocument();
  expect(screen.queryByLabelText("Màn hình thêm vào menu")).toBeNull();
});

test("bỏ khỏi menu thì bỏ luôn thẻ trang chủ của màn hình đó", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: "Sửa Đơn hàng trong menu" }));
  await user.click(screen.getByRole("button", { name: "Bỏ" }));
  await user.click(screen.getByRole("button", { name: "Bỏ hẳn" }));
  expect(Object.keys(sent()[0].value as object)).toEqual(["label", "scope", "enabled", "system_access"]);
});

test("mở ra rồi lưu lại thì màn hình không đổi chữ nào", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: "Sửa Đơn hàng" }));
  await user.click(screen.getByRole("button", { name: /^Sửa khối/ }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toHaveLength(1);
  expect(sent()[0].value).toEqual(ORDERS);
});

test("bỏ khối thì nút, thẻ trang chủ và bộ lọc của nó cũng đi theo", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: "Sửa Đơn hàng" }));
  await user.click(screen.getByRole("button", { name: /^Bỏ khối/ }));
  await user.selectOptions(screen.getByLabelText("Dữ liệu"), "KH-01: Tìm khách");
  await user.click(screen.getByRole("button", { name: "Thêm khối" }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  const [view, role] = sent(), v = view.value as ViewDoc;
  expect(v.methods).toBeUndefined();
  expect(v.filters).toEqual({ q: { label: "Tìm", type: "text" } });
  expect(v.blocks.table.source).toEqual({ tool: "crm.find", with: { q: "$filters.q" } });
  expect(v.module_instance_id).toBe("mi_crm1");
  expect(role.value).toMatchObject({ menu: { view_don: { order: 0 } } });
  expect(role.value).not.toHaveProperty("home");
});

test("màn hình mới phải có khối, và dùng chung bộ lọc kỳ", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: "Màn hình mới" }));
  await user.type(screen.getByLabelText("Tên màn hình"), "Doanh số");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Thêm ít nhất một khối");
  for (const kind of ["Một con số", "Biểu đồ"]) {
    await user.selectOptions(screen.getByLabelText("Dữ liệu"), "Bán hàng BAN-01: Các đơn bán");
    await user.selectOptions(screen.getByLabelText("Vẽ thành"), kind);
    await user.click(screen.getByRole("button", { name: "Thêm khối" }));
  }
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  const v = sent()[0].value as ViewDoc;
  expect(sent()[0].key).toBe("view_doanh_so");
  expect(Object.keys(v.filters!)).toEqual(["period"]);
  expect(Object.values(v.blocks).map((b) => [b.kind, b.source!.with!.period])).toEqual([["metric", "$filters.period"], ["chart", "$filters.period"]]);
});

test("xem trước vẽ bằng khối của Workspace, khối không vẽ được thì nói lý do", async () => {
  const { user } = open();
  await user.click(await screen.findByRole("button", { name: "Xem trước Đơn hàng" }));
  const root = (await screen.findByTestId("preview")).shadowRoot as unknown as HTMLElement;
  await waitFor(() => expect(within(root).getByText("MAU-7")).toBeTruthy());
  expect(within(root).getByText("Biểu mẫu nhập liệu")).toBeTruthy();
  expect(screen.getByText(/sẽ còn trống, vì chưa khai đơn bán/)).toBeInTheDocument();
});

test("chỉ gợi ý cách vẽ mà dữ liệu làm được", () => {
  const find = KNOWN.read_tools["crm.find"], orders = KNOWN.read_tools["sales.list_orders"];
  expect(["table", "metric", "chart", "calendar", "board", "gantt"].filter((k) => start(k, find))).toEqual(["table"]);
  expect(Object.keys(start("table", orders)!.columns!)).not.toContain("order_id");
  expect(bind(orders, { ngay: { label: "Ngày", type: "date_range" } }).with).toEqual({ period: "$filters.ngay" });
});

test("màn hình mới thuộc phân hệ của khối đầu tiên, và chỉ gợi ý cho vai trò đọc được mọi khối", async () => {
  const both: ViewDoc = { ...ORDERS, label: "Hai nguồn", blocks: { ...ORDERS.blocks, khach: { kind: "table", order: 1, source: { tool: "crm.find", module_instance_id: "mi_crm1" }, show: { columns: { customer_name: { label: "Tên", order: 0 } } } } } };
  const { user, sent } = open({ ...DOC, views: { ...DOC.views, view_hai: both } });
  expect(within(await screen.findByLabelText("Màn hình thêm vào menu")).queryByRole("option", { name: "Hai nguồn" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Màn hình mới" }));
  await user.type(screen.getByLabelText("Tên màn hình"), "Khách");
  await user.selectOptions(screen.getByLabelText("Dữ liệu"), "KH-01: Tìm khách");
  await user.click(screen.getByRole("button", { name: "Thêm khối" }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  const made = sent()[0].value as ViewDoc;
  expect([made.module_instance_id, made.blocks.table.source!.module_instance_id]).toEqual(["mi_crm1", undefined]);
});

test("thêm nút chạy luồng và nút hỏi AI, câu hỏi do BA gõ", async () => {
  const flow = (name: string, start: object) => ({ name, start, steps: {} });
  const { user, sent } = open({ ...DOC, workflows: { wf_xep: flow("Xếp lại lịch", { manual: { inputs: {} } }), wf_sang: flow("Mỗi sáng", { schedule: {} }) } } as unknown as Doc);
  await user.click(await screen.findByRole("button", { name: "Sửa Đơn hàng" }));
  const flows = screen.getByLabelText("Thêm nút chạy luồng");
  expect(within(flows).queryByRole("option", { name: "Mỗi sáng" })).toBeNull();
  await user.selectOptions(flows, "Xếp lại lịch");
  await user.click(screen.getByRole("button", { name: "Thêm nút hỏi AI" }));
  const question = screen.getByLabelText("Câu hỏi của nút Hỏi AI");
  await user.clear(question);
  await user.type(question, "Đơn nào sắp trễ?");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  const { methods } = sent()[0].value as ViewDoc;
  expect(methods!.run_xep).toEqual({ label: "Xếp lại lịch", on: { event: "toolbar" }, run: { workflow_id: "wf_xep" } });
  expect(methods!.ask_ai).toMatchObject({ label: "Hỏi AI", run: { ask_agent: "Đơn nào sắp trễ?" }, with: { period: "$filters.period" } });
});
