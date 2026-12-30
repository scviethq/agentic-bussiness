import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Doc } from "../../api";
import { CATALOG, design, mockFetch, type Route } from "../../testing";
import { DraftPages, type Step } from "./DraftPages";

const DOC: Doc = {
  business: { name: "Đức Anh", business_types: ["wholesale"], structure: "single_company" },
  org_units: {
    ou_root: { kind: "company", name: "Đức Anh", parent_id: null },
    ou_kd: { kind: "department", name: "Kinh doanh", parent_id: "ou_root" },
    ou_kd1: { kind: "department", name: "Tổ 1", parent_id: "ou_kd" },
  },
  systems: { sys_1: { no: 1, name: "Phần mềm chính" } },
  module_instances: { mi_ban1: { type: "sales", code: "BAN-01", system_id: "sys_1", data: { order: { mode: "live" } } } },
};
const AT = "/api/businesses/duc-anh/design";

function open(step: Step, ...more: Route[]) {
  const { calls } = mockFetch([...more, { path: `${AT}/doc`, body: { revision: 1, doc: DOC } }, { path: AT, body: design() }, { path: "/api/catalog", body: CATALOG },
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
  doc.module_instances.mi_ban1.data = { sales_target: { system_id: "sys_2" } };
  const { user } = open("phan-mem", { path: `${AT}/doc`, body: { revision: 1, doc } });
  expect(await screen.findByText("Đang cấp số liệu cho BAN-01.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Sửa File Excel" }));
  expect(screen.queryByRole("button", { name: "Bỏ" })).toBeNull();
});
