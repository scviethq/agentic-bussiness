import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import example from "../../../../../schemas/blueprint/v1/examples/minh-phat.json?raw";
import type { Doc, Edit, Param, Rule, RuleTest } from "../../api";
import { CATALOG, KNOWN, design, mockFetch } from "../../testing";
import { DraftPages } from "./DraftPages";

const DOC = JSON.parse(example) as Doc;
const AT = "/api/businesses/duc-anh/design", RULES = DOC.rules!, DISCOUNT = "Thẩm quyền duyệt chiết khấu";
const TRIAL = { action: "approve", levels: [["role_dept_head"]], row: 2, values: {}, triggered: null, missing: null, error: null };

function open(doc: Doc = DOC, trial: object = TRIAL, results: Record<string, string[]> = { test_discount_small: [], test_discount_edge: ["mong đợi tự duyệt, thực tế cần duyệt"] }) {
  const { calls } = mockFetch([{ path: `${AT}/doc`, body: { revision: 1, doc } }, { path: AT, body: design() }, { path: "/api/catalog", body: CATALOG }, { path: "/api/catalog/design", body: KNOWN },
    { path: `${AT}/tests`, body: { results } }, { method: "POST", path: `${AT}/rule-trial`, body: trial }, { method: "PATCH", path: `${AT}/items`, body: { revision: 2, doc } }]);
  render(<DraftPages slug="duc-anh" step="quy-tac" />);
  return { user: userEvent.setup(), calls, sent: () => calls.filter((c) => c.method === "PATCH").flatMap((c) => (c.body as { edits: Edit[] }).edits) };
}

test.each(Object.values(RULES).map((r) => r.name))("mở quy tắc “%s” rồi lưu thì không đổi chữ nào", async (name) => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: `Sửa ${name}` }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()[0].value).toEqual(Object.values(RULES).find((r) => r.name === name));
});

test.each(Object.values(DOC.params!).map((p) => p.label))("mở con số “%s” rồi lưu thì không đổi", async (label) => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: `Sửa ${label}` }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()[0].value).toEqual(Object.values(DOC.params!).find((p) => p.label === label));
});

test("bảng quyết định đọc thành câu, kèm mức đang đặt", async () => {
  open();
  const card = await screen.findByRole("article", { name: DISCOUNT });
  expect(within(card).getByText("Chiết khấu trên mức chiết khấu Trưởng phòng duyệt (15%)")).toBeInTheDocument();
  expect(within(card).getByText(/Theo Quy chế bán hàng, điều 4.2/)).toBeInTheDocument();
  expect(await within(card).findByText(/thực tế cần duyệt/)).toBeInTheDocument();
  expect(within(card).getByText("Còn lại")).toBeInTheDocument();
});

test("thêm bảng quyết định mới từ đầu", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: "Thêm bảng quyết định" }));
  const form = screen.getByRole("form", { name: "Bảng quyết định mới" }), at = within(form);
  await user.type(at.getByLabelText("Tên quy tắc"), "Duyệt chi");
  await user.type(at.getByLabelText("Tên dữ liệu mới"), "Số tiền chi{Enter}");
  await user.click(at.getByRole("button", { name: "Thêm dòng" }));
  await user.click(at.getByRole("button", { name: "Lưu" }));
  expect(at.getByText("Dòng 1 chưa có điều kiện nào")).toBeInTheDocument();
  await user.selectOptions(at.getByLabelText("Thêm điều kiện"), "Số tiền chi");
  await user.clear(at.getByLabelText("Mức của Số tiền chi"));
  await user.type(at.getByLabelText("Mức của Số tiền chi"), "5000000");
  await user.click(at.getByRole("button", { name: "Lưu" }));
  expect(at.getByText("Dòng 1 xin duyệt mà chưa ghi ai duyệt")).toBeInTheDocument();
  await user.click(at.getByRole("button", { name: "Thêm cấp duyệt" }));
  await user.click(at.getByRole("button", { name: "Lưu" }));
  const [edit] = sent(), rule = edit.value as Rule;
  expect(edit.key).toBe("rule_duyet_chi");
  expect(rule.input).toEqual({ so_tien_chi: { type: "money", label: "Số tiền chi", required: true } });
  expect(rule.rows).toEqual([{ when: { so_tien_chi: { gt: 5000000 } }, then: { action: "approve", levels: [[{ role_id: Object.keys(DOC.roles)[0], at: "company" }]] } }, { when: {}, then: { action: "auto" } }]);
});

test("quy tắc chặn lấy sẵn những gì công cụ nhận", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: "Thêm quy tắc chặn" }));
  const at = within(screen.getByRole("form", { name: "Quy tắc chặn mới" }));
  await user.type(at.getByLabelText("Tên quy tắc"), "Chiết khấu quá cao");
  await user.click(at.getByLabelText("Tạo đơn bán"));
  await user.selectOptions(at.getByLabelText("Thêm điều kiện"), "Chiết khấu");
  await user.type(at.getByLabelText("Báo cho người đang làm"), "Không được bán quá 50%");
  await user.click(at.getByRole("button", { name: "Lưu" }));
  expect(sent()[0].value).toEqual({ name: "Chiết khấu quá cao", kind: "hard", apply: "immediately", on_tool: "sales.create_order", effect: "block", message: "Không được bán quá 50%",
    input: { customer_id: { type: "string", required: true }, discount: { type: "percent" } }, when: { discount: { gt: 0 } } });
});

test("thử rồi lưu thành kịch bản mẫu", async () => {
  const { user, sent, calls } = open();
  await user.click(await screen.findByRole("button", { name: `Thử ${DISCOUNT}` }));
  await user.type(screen.getByLabelText("Chiết khấu"), "8");
  await user.type(screen.getByLabelText(/^Giá trị đơn/), "50000000");
  await user.click(screen.getByRole("button", { name: "Thử" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Trưởng phòng duyệt");
  expect((calls.find((c) => c.path.endsWith("rule-trial"))!.body as { input: object }).input).toEqual({ discount: 8, order_value: 50000000 });
  await user.click(screen.getByRole("button", { name: "Lưu thành kịch bản mẫu" }));
  const t = sent()[0].value as RuleTest;
  expect(t.expect).toEqual({ action: "approve", levels: [["role_dept_head"]] });
  expect(t.name).toMatch(/^Chiết khấu 8%, .*50\.000\.000: .*duyệt$/);
});

test("nói rõ còn thiếu số nào", async () => {
  const { user } = open(DOC, { ...TRIAL, action: null, missing: "order_value" });
  await user.click(await screen.findByRole("button", { name: `Thử ${DISCOUNT}` }));
  await user.click(screen.getByRole("button", { name: "Thử" }));
  expect(await screen.findByText(/^Còn thiếu /)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Lưu thành kịch bản mẫu" })).toBeNull();
});

test("bỏ quy tắc thì kịch bản mẫu của nó đi theo", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: `Sửa ${DISCOUNT}` }));
  await user.click(screen.getByRole("button", { name: "Bỏ" }));
  await user.click(screen.getByRole("button", { name: "Bỏ hẳn" }));
  const gone = sent().map((e) => e.key), its = Object.entries(DOC.tests!).filter(([, t]) => "rule_id" in t && t.rule_id === "rule_discount_approval").map(([k]) => k);
  expect(gone).toEqual([...its, "rule_discount_approval"]);
  expect(sent().every((e) => e.value === null)).toBe(true);
});

test("mức riêng cho chi nhánh bắt đầu từ quy tắc chung", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: `Thêm mức riêng của ${DISCOUNT}` }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(screen.getByText("Chọn đơn vị dùng mức riêng này")).toBeInTheDocument();
  const [unit, u] = Object.entries(DOC.org_units)[1];
  await user.click(screen.getByLabelText(u.name));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  const r = sent()[0].value as Rule;
  expect([r.replaces, r.org_unit_ids, r.rows]).toEqual(["rule_discount_approval", [unit], RULES.rule_discount_approval.rows]);
});

test("thêm con số mới và ràng buộc", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: "Thêm con số" }));
  await user.type(screen.getByLabelText("Tên"), "Mức chi tự duyệt");
  await user.selectOptions(screen.getByLabelText("Loại"), "Số tiền");
  await user.clear(screen.getByLabelText(/^Mức ban đầu/));
  await user.type(screen.getByLabelText(/^Mức ban đầu/), "2000000");
  await user.type(screen.getByLabelText("Không được quá"), "10000000");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()[0]).toMatchObject({ section: "params", key: "muc_chi_tu_duyet", value: { label: "Mức chi tự duyệt", type: "money", unit: "đồng", default: 2000000, max: 10000000, apply: "on_start" } satisfies Param });
});
