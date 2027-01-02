import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { Doc } from "../../api";
import { CATALOG, KNOWN, design, mockFetch, type Route } from "../../testing";
import { DraftPages } from "./DraftPages";
import type { Step } from "./steps";

const DOC: Doc = {
  business: { name: "Đức Anh", business_types: ["wholesale"], structure: "single_company" },
  org_units: {
    ou_root: { kind: "company", name: "Đức Anh", parent_id: null },
    ou_kd: { kind: "department", name: "Kinh doanh", parent_id: "ou_root" },
    ou_kd1: { kind: "department", name: "Tổ 1", parent_id: "ou_kd" },
  },
  systems: { sys_1: { no: 1, name: "Phần mềm chính" } },
  module_instances: { mi_ban1: { type: "sales", code: "BAN-01", system_id: "sys_1", data: { order: { mode: "live" } } } },
  roles: {},
};
const AT = "/api/businesses/duc-anh/design";

function open(step: Step, ...more: Route[]) {
  const { calls } = mockFetch([...more, { path: `${AT}/doc`, body: { revision: 1, doc: DOC } }, { path: AT, body: design() }, { path: "/api/catalog", body: CATALOG }, { path: "/api/catalog/design", body: KNOWN },
    { method: "PATCH", path: `${AT}/items`, body: { revision: 2, doc: DOC } }]);
  render(<DraftPages slug="duc-anh" step={step} />);
  return { user: userEvent.setup(), sent: () => calls.filter((c) => c.method === "PATCH").map((c) => (c.body as { edits: unknown[] }).edits) };
}

test("thêm một phòng dưới một đơn vị", async () => {
  const { user, sent } = open("to-chuc");
  await user.click(await screen.findByRole("button", { name: "Thêm đơn vị dưới Đức Anh" }));
  await user.type(screen.getByLabelText("Tên"), " Phòng Kế toán ");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toEqual([[{ section: "org_units", key: "ou_phong_ke_toan", before: null, value: { kind: "department", name: "Phòng Kế toán", parent_id: "ou_root" } }]]);
  expect(await screen.findByRole("button", { name: "Sửa Kinh doanh" })).toBeInTheDocument();
});

test("không chuyển đơn vị vào bên dưới chính nó, và còn đơn vị con thì không bỏ được", async () => {
  const { user } = open("to-chuc");
  await user.click(await screen.findByRole("button", { name: "Sửa Kinh doanh" }));
  expect(within(screen.getByLabelText("Nằm dưới")).getAllByRole("option").map((o) => o.textContent)).toEqual(["Đức Anh"]);
  expect(screen.queryByRole("button", { name: "Bỏ" })).toBeNull();
});

test("người khác vừa sửa thì báo, và giữ chữ đang gõ", async () => {
  const { user } = open("to-chuc", { method: "PATCH", path: `${AT}/items`, status: 409, body: { detail: "“Tổ 9” vừa có người khác sửa" } });
  await user.click(await screen.findByRole("button", { name: "Sửa Tổ 1" }));
  await user.clear(screen.getByLabelText("Tên"));
  await user.type(screen.getByLabelText("Tên"), "Tổ bán lẻ");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Tổ 9");
  expect(screen.getByLabelText("Tên")).toHaveValue("Tổ bán lẻ");
});

// Khung mở giữa lúc lưu giữ bản cũ của phân hệ: lưu tiếp thì bị báo nhầm là người khác vừa sửa, và mất phần vừa khai.
test("đang lưu thì chưa mở được mục khác; lưu xong thì mục sau nối tiếp bản vừa lưu", async () => {
  const { user, sent } = open("ket-noi");
  const ban1 = { ...DOC.module_instances.mi_ban1, data: { order: { mode: "live" as const }, sales_target: { mode: "live" as const, master: true } } };
  await user.click(await screen.findByRole("button", { name: "Khai Chỉ tiêu bán hàng của BAN-01" }));
  const usual = fetch;
  let answer = () => {};
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const res = await usual(url, init);
    if (init?.method !== "PATCH") return res;
    await new Promise<void>((r) => { answer = r; });
    return new Response(JSON.stringify({ revision: 2, doc: { ...DOC, module_instances: { mi_ban1: ban1 } } }));
  });
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(screen.getByRole("button", { name: "Sửa Đơn bán của BAN-01" }).closest("[inert]")).not.toBeNull();
  await act(async () => answer());
  const next = await screen.findByRole("button", { name: "Sửa Đơn bán của BAN-01" });
  expect(next.closest("[inert]")).toBeNull();
  await user.click(next);
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()[1]).toMatchObject([{ key: "mi_ban1", before: ban1 }]);
});

test("lưu hỏng thì sửa lại được ngay", async () => {
  const { user } = open("to-chuc", { method: "PATCH", path: `${AT}/items`, status: 500, body: { detail: "Máy chủ bận" } });
  await user.click(await screen.findByRole("button", { name: "Sửa Tổ 1" }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Máy chủ bận");
  expect(screen.getByLabelText("Tên").closest("[inert]")).toBeNull();
});

test("bỏ một đơn vị phải hỏi lại", async () => {
  const { user, sent } = open("to-chuc");
  await user.click(await screen.findByRole("button", { name: "Sửa Tổ 1" }));
  await user.click(screen.getByRole("button", { name: "Bỏ" }));
  expect(sent()).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Bỏ hẳn" }));
  expect(sent()).toEqual([[{ section: "org_units", key: "ou_kd1", before: DOC.org_units.ou_kd1, value: null }]]);
});

test("thêm phân hệ thì mã đi tiếp số lớn nhất, sửa phân hệ thì giữ phần trang chưa hiện", async () => {
  const { user, sent } = open("phan-mem");
  await user.click(await screen.findByRole("button", { name: "Thêm phân hệ vào Phần mềm chính" }));
  expect(screen.getByText("Mã sẽ là BAN-02.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  await user.click(await screen.findByRole("button", { name: "Sửa BAN-01" }));
  await user.type(screen.getByLabelText(/^Tên riêng/), "Bán lẻ");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toEqual([
    [{ section: "module_instances", key: "mi_ban2", before: null, value: { type: "sales", code: "BAN-02", system_id: "sys_1" } }],
    [{ section: "module_instances", key: "mi_ban1", before: DOC.module_instances.mi_ban1, value: { ...DOC.module_instances.mi_ban1, label: "Bán lẻ" } }],
  ]);
});

test("còn lỗi thì trang nói trước", async () => {
  open("phan-mem", { path: AT, body: design({ findings: [{ code: "K16", message: "Phần mềm số 2 chưa có tên", blocking: true }] }) });
  expect(await screen.findByText("1 lỗi phải sửa trước khi phát hành")).toBeInTheDocument();
});

test("phần mềm đang cấp số liệu cho phân hệ ở nơi khác thì không bỏ được", async () => {
  const doc = structuredClone(DOC);
  doc.systems.sys_2 = { no: 2, name: "File Excel" };
  doc.module_instances.mi_ban1.data = { sales_target: { mode: "live", system_id: "sys_2" } };
  const { user } = open("phan-mem", { path: `${AT}/doc`, body: { revision: 1, doc } });
  expect(await screen.findByText("Đang cấp số liệu cho BAN-01.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Sửa File Excel" }));
  expect(screen.queryByRole("button", { name: "Bỏ" })).toBeNull();
});

test("khai kết nối: chọn phần mềm có bộ nối thì cách nối và phiên bản tự điền", async () => {
  const { user, sent } = open("ket-noi");
  await user.click(await screen.findByRole("button", { name: "Sửa kết nối Phần mềm chính" }));
  await user.selectOptions(screen.getByLabelText("Phần mềm"), "odoo");
  await user.selectOptions(screen.getByLabelText("Dữ liệu đặt ở"), "vietnam");
  await user.click(screen.getByRole("button", { name: "Thêm vai trò" }));
  await user.type(screen.getByLabelText("Vai trò 1"), "Kinh doanh");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toEqual([[{ section: "systems", key: "sys_1", before: DOC.systems.sys_1, value: { ...DOC.systems.sys_1,
    connection: { platform: "odoo", kind: "api", data_location: "vietnam", adapter_version: "0.1" }, external_roles: { xr_kinh_doanh: { label: "Kinh doanh" } } } }]]);
});

const ODOO: Doc = { ...DOC, systems: { sys_1: { no: 1, name: "Odoo Đức Anh", connection: { platform: "odoo", kind: "api", adapter_version: "0.1" }, external_roles: { xr_kd: { label: "Kinh doanh" } } } },
  module_instances: { ...DOC.module_instances, mi_crm1: { type: "crm", code: "CRM-01", system_id: "sys_1", data: { customer: { mode: "live", master: true } } } } };
const withDoc = (doc: Doc): Route => ({ path: `${AT}/doc`, body: { revision: 1, doc } });

test("loại số liệu bộ nối không hỏi thẳng được thì chỉ cho giữ bản sao, và luôn gửi kèm chu kỳ", async () => {
  const { user, sent } = open("ket-noi", withDoc(ODOO));
  await user.click(await screen.findByRole("button", { name: "Khai Chỉ tiêu bán hàng của BAN-01" }));
  expect(within(screen.getByLabelText("Cách lấy")).getAllByRole("option")).toHaveLength(1);
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toEqual([[{ section: "module_instances", key: "mi_ban1", before: ODOO.module_instances.mi_ban1,
    value: { ...ODOO.module_instances.mi_ban1, data: { order: { mode: "live" }, sales_target: { mode: "synced", every: "1h", master: true } } } }]]);
});

test("trường riêng phải điền đủ cả bảng và trường", async () => {
  const { user, sent } = open("ket-noi", withDoc(ODOO));
  await user.click(await screen.findByRole("button", { name: "Sửa Đơn bán của BAN-01" }));
  await user.click(screen.getByText("Trường riêng của công ty"));
  await user.type(screen.getByLabelText("Bảng của Ghi chú"), "sale.order");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("“Ghi chú”: điền cả bảng và trường");
  expect(sent()).toEqual([]);
  await user.type(screen.getByLabelText("Trường của Ghi chú"), "x_ghi_chu");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()[0][0]).toMatchObject({ value: { data: { order: { mode: "live", fields: { note: { table: "sale.order", field: "x_ghi_chu" } } } } } });
});

test("gợi ý trường cá nhân chưa khai, BA xem lại rồi mới lưu", async () => {
  const { user, sent } = open("du-lieu-ai", withDoc(ODOO));
  await user.click(await screen.findByRole("button", { name: "Khai bảng res.partner của Odoo Đức Anh" }));
  expect(sent()).toEqual([]);
  await user.selectOptions(screen.getByLabelText("Cách gửi phone"), "hide");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toEqual([[{ section: "data_objects", key: "obj_res_partner", before: null, value: { module_instance_id: "mi_crm1", table: "res.partner",
    people: { customer: { kind: "customer", key: "id" } }, fields: { name: { ai: "token", person: "customer", part: "name" }, phone: { ai: "hide" } } } }]]);
});

test("khai đủ rồi thì hết gợi ý; bỏ người mà trường còn dùng thì không lưu", async () => {
  const doc: Doc = { ...ODOO, data_objects: { obj_kh: { module_instance_id: "mi_crm1", table: "res.partner", label: "Khách", people: { kh: { kind: "customer", key: "id" } },
    fields: { name: { ai: "token", person: "kh", part: "name" }, phone: { ai: "hide" } } } } };
  const { user, sent } = open("du-lieu-ai", withDoc(doc));
  await user.click(await screen.findByRole("button", { name: "Sửa Khách" }));
  expect(screen.queryByText("Có vẻ là dữ liệu cá nhân mà chưa khai")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Bỏ người 1" }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Trường name: chọn đây là thông tin của ai");
  expect(sent()).toEqual([]);
});

test("thêm vai trò từ mẫu: chỉ phân hệ doanh nghiệp có, vai trò trong phần mềm tự chọn khi chỉ có một", async () => {
  const { user, sent } = open("vai-tro", withDoc(ODOO));
  await user.selectOptions(await screen.findByLabelText("Mẫu vai trò"), "sales_rep");
  await user.click(screen.getByRole("button", { name: "Thêm vai trò" }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toEqual([[{ section: "roles", key: "role_nhan_vien_kinh_doanh", before: null, value: { label: "Nhân viên kinh doanh", scope: "own", enabled: true, template: "sales_rep", source_module_type: "sales",
    system_access: { sys_1: { external_role_ids: ["xr_kd"], module_access: { mi_ban1: "write", mi_crm1: "write" } } },
    duties: { duty_tham_dai_ly: { name: "Thăm đại lý", module_instance_ids: ["mi_ban1"], writes: true, performed_by: "person", start: { manual: {} } } } } }]]);
});

test("phần mềm chưa khai vai trò nào thì tạo luôn, cùng một lần lưu", async () => {
  const { user, sent } = open("vai-tro");
  await user.click(await screen.findByRole("button", { name: "Thêm vai trò" }));
  await user.type(screen.getByLabelText("Tên vai trò"), "Thủ kho");
  await user.selectOptions(screen.getByRole("combobox", { name: /^Quyền ở .*BAN-01/ }), "read");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Chọn vai trò này là ai trong Phần mềm chính");
  await user.type(screen.getByLabelText("Trong Phần mềm chính, vai trò này tên là"), "Kho");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toEqual([[
    { section: "systems", key: "sys_1", before: DOC.systems.sys_1, value: { ...DOC.systems.sys_1, external_roles: { xr_kho: { label: "Kho" } } } },
    { section: "roles", key: "role_thu_kho", before: null, value: { label: "Thủ kho", scope: "own", enabled: true, system_access: { sys_1: { external_role_ids: ["xr_kho"], module_access: { mi_ban1: "read" } } } } },
  ]]);
});

test("sửa một việc thì giữ phần trang không hiện", async () => {
  const role = { label: "Kinh doanh", scope: "own", enabled: true, home: { the: { view_id: "view_don", block: "list", order: 0 } }, system_access: { sys_1: { external_role_ids: ["xr_kd"], module_access: { mi_ban1: "write" as const }, tools: { "order.create": "allow" as const } } },
    duties: { duty_don: { name: "Lập đơn", module_instance_ids: ["mi_ban1"], writes: true, performed_by: "person" as const, workflow_id: "wf_don", start: { schedule: { time: "$params.gio" } } } } };
  const { user, sent } = open("vai-tro", withDoc({ ...ODOO, roles: { role_kd: role } }));
  await user.click(await screen.findByRole("button", { name: "Sửa việc Lập đơn" }));
  await user.click(screen.getByRole("checkbox", { name: "Thứ Hai" }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toEqual([[{ section: "roles", key: "role_kd", before: role, value: { ...role, duties: { duty_don: { ...role.duties.duty_don, start: { schedule: { time: "$params.gio", days: ["mon"] } } } } } }]]);
});

test("câu báo lỗi dùng tên thay định danh và dẫn tới trang sửa được", async () => {
  open("to-chuc", { path: AT, body: design({ findings: [{ code: "K20", message: "mi_ban1: chưa có bản gốc", blocking: true }, { code: "K05", message: "wf_x: bước cuối không tới được", blocking: true }] }) });
  await screen.findByText("2 lỗi phải sửa trước khi phát hành");
  expect(screen.getByText(/“BAN-01”: chưa có bản gốc/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Mở trang Kết nối", hidden: true })).toHaveAttribute("href", "#/b/duc-anh/ket-noi");
  expect(screen.getByRole("link", { name: "Mở trang Luồng", hidden: true })).toHaveAttribute("href", "#/b/duc-anh/luong");
});

test("bộ nối chưa đọc được thì báo, và lưu không đổi ngầm cách lấy", async () => {
  const doc = structuredClone(ODOO);
  doc.module_instances.mi_ban1.data!.quotation = { mode: "live", master: true };
  const known = structuredClone(KNOWN);
  known.entities.quotation = { label: "Báo giá", shared: false, module_type: "sales", fields: {} };
  const { user, sent } = open("ket-noi", withDoc(doc), { path: "/api/catalog/design", body: known });
  await user.click(await screen.findByRole("button", { name: "Sửa Báo giá của BAN-01" }));
  expect(screen.getByText(/Odoo chưa đọc được báo giá/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()[0][0]).toMatchObject({ value: doc.module_instances.mi_ban1 });
});
