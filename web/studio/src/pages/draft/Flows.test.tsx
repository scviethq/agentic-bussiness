import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, expect, test, vi } from "vitest";
import example from "../../../../../schemas/blueprint/v1/examples/minh-phat.json?raw";
import type { Agent, Doc, Edit, FlowTest, FlowTrial } from "../../api";
import { CATALOG, KNOWN, design, mockFetch } from "../../testing";
import { DraftPages } from "./DraftPages";

const DOC = JSON.parse(example) as Doc, AT = "/api/businesses/duc-anh/design", QUICK = DOC.workflows!.wf_quick_order;
const ALL = { have: Object.fromEntries(Object.keys(QUICK.steps).map((k, i, all) => [k, all.slice(0, i)])), findings: [] };
const DONE: FlowTrial = { path: [{ step: "quote", to: "decide", data: { total: 30_000_000 } }, { step: "decide", to: "approve", data: { action: "approve", levels: [[{ role_id: "role_dept_head" }]] } }], asks: "approve", missing: null, end: null, result: null, reason: null, error: null };

beforeAll(() => { vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} }); });

function open(trial: FlowTrial = DONE, check: object = ALL, doc: Doc = DOC) {
  const { calls } = mockFetch([{ path: `${AT}/doc`, body: { revision: 1, doc } }, { path: AT, body: design() }, { path: "/api/catalog", body: CATALOG }, { path: "/api/catalog/design", body: KNOWN },
    { path: `${AT}/tests`, body: { results: { test_quick_order_40: ["mong đợi kết thúc ở “stopped”"] } } }, { method: "POST", path: `${AT}/flow-check`, body: check }, { method: "POST", path: `${AT}/flow-trial`, body: trial }, { method: "PATCH", path: `${AT}/items`, body: { revision: 2, doc } }]);
  render(<DraftPages slug="duc-anh" step="luong" />);
  return { user: userEvent.setup(), calls, sent: () => calls.filter((c) => c.method === "PATCH").flatMap((c) => (c.body as { edits: Edit[] }).edits) };
}
const edit = async (user: ReturnType<typeof userEvent.setup>, name = QUICK.name) => { await user.click(await screen.findByRole("button", { name: `Sửa ${name}` })); return screen.findByRole("region", { name: "Cả luồng" }); };

test.each(Object.values(DOC.workflows!).map((w) => w.name))("mở luồng “%s”, mở từng bước rồi lưu thì không đổi chữ nào", async (name) => {
  const { user, sent } = open(), flow = Object.values(DOC.workflows!).find((w) => w.name === name)!;
  await edit(user, name);
  for (const s of Object.values(flow.steps)) {
    await user.click(within(screen.getByRole("region", { name: "Cả luồng" })).getByRole("button", { name: s.name }));
    await user.click(screen.getByRole("button", { name: "Về cả luồng" }));
  }
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()).toHaveLength(1);
  expect(sent()[0].value).toEqual(flow);
});

test.each(Object.values(DOC.agents!).map((a: Agent) => a.label))("mở agent “%s” rồi lưu thì không đổi", async (label) => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: `Sửa agent ${label}` }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()[0].value).toEqual(Object.values(DOC.agents!).find((a) => a.label === label));
});

test("thêm một bước chờ sau bước duyệt rồi lưu", async () => {
  const { user, sent } = open();
  await user.click(within(await edit(user)).getByRole("button", { name: "Theo cấp của quy tắc" }));
  await user.selectOptions(screen.getByLabelText("Chèn vào đâu"), screen.getByRole("option", { name: "Khi được duyệt, trước “Tạo đơn bán”" }));
  await user.selectOptions(screen.getByLabelText("Loại bước mới"), "timer");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  const { steps } = sent()[0].value as typeof QUICK;
  expect(steps.approve.on!.approved).toBe("hen");
  expect(steps.hen).toMatchObject({ type: "timer", next: "order" });
});

test("bỏ một bước thì câu trả lời của nó trong kịch bản mẫu cũng đi", async () => {
  const { user, sent } = open();
  await user.click(within(await edit(user)).getByRole("button", { name: "Theo cấp của quy tắc" }));
  await user.click(screen.getByRole("button", { name: "Bỏ bước này" }));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent().map((e) => e.key)).toEqual(["wf_quick_order", "test_quick_order_40"]);
  const t = sent()[1].value as FlowTest;
  expect(t.answers).not.toHaveProperty("approve");
  expect(t.expect.visits).toEqual([]);
});

test("đổi nơi bước đi tới bằng ô chọn", async () => {
  const { user, sent } = open();
  await user.click(within(await edit(user)).getByRole("button", { name: "Theo cấp của quy tắc" }));
  await user.selectOptions(screen.getByLabelText("quá hạn thì tới"), "stuck");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect((sent()[0].value as typeof QUICK).steps.approve.on!.expired).toBe("stuck");
});

test("chỗ hỏng trong luồng được nói bằng tên bước", async () => {
  const { user } = open(DONE, { have: {}, findings: [{ code: "K03", message: "wf_quick_order.order: có đường tới đây mà bước quote chưa chạy xong", blocking: true }] });
  await edit(user);
  expect(await screen.findByText(/bước “Tạo đơn bán”: có đường tới đây mà bước “Tính giá trị đơn” chưa chạy xong/)).toBeInTheDocument();
});

test("chạy thử: hỏi tới bước nào trả lời bước đó", async () => {
  const { user, calls } = open();
  await edit(user);
  await user.click(screen.getByRole("button", { name: "Chạy thử" }));
  const box = screen.getByRole("group", { name: "Chạy thử tình huống" });
  await user.click(within(box).getByRole("button", { name: "Chạy thử" }));
  expect(await within(box).findByText(/cần duyệt: Trưởng phòng/)).toBeInTheDocument();
  await user.click(within(box).getByRole("button", { name: "Bị từ chối" }));
  await waitFor(() => expect(calls.filter((c) => c.path.endsWith("flow-trial"))).toHaveLength(2));
  expect((calls.filter((c) => c.path.endsWith("flow-trial"))[1].body as FlowTest).answers).toEqual({ approve: { outcome: "rejected" } });
});

test("mở kịch bản mẫu đang sai, chạy tới cuối rồi lưu lại với kết quả mới", async () => {
  const { user, sent } = open({ ...DONE, path: [...DONE.path, { step: "approve", to: "stuck", data: {} }], asks: null, end: "stuck", result: "cancelled" });
  await user.click(await screen.findByRole("button", { name: /Mở kịch bản Nhân viên bấm Gửi đơn/ }));
  await user.click(await screen.findByRole("button", { name: "Lưu lại kịch bản với kết quả này" }));
  const t = sent()[0].value as FlowTest;
  expect(t.expect).toEqual({ end: "stuck", visits: ["approve"] });
  expect(t.answers).toEqual((DOC.tests!.test_quick_order_40 as FlowTest).answers);
});

test("bỏ luồng thì nói rõ đang dùng ở đâu và bỏ luôn kịch bản mẫu", async () => {
  const { user, sent } = open();
  await edit(user);
  await user.click(screen.getByRole("button", { name: "Bỏ luồng" }));
  expect(screen.getByText(/những chỗ đó sẽ báo lỗi/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Bỏ hẳn" }));
  expect(sent().map((e) => [e.section, e.value])).toEqual([["tests", null], ["workflows", null]]);
});

test("luồng mới có sẵn việc đầu tiên và lưu được", async () => {
  const { user, sent } = open();
  await user.click(await screen.findByRole("button", { name: "Thêm luồng" }));
  await user.type(screen.getByLabelText("Tên luồng"), "Xin nghỉ phép");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(sent()[0]).toMatchObject({ section: "workflows", key: "wf_xin_nghi_phep", before: null, value: { first: "viec" } });
});

test("bản đồ có mọi luồng và phần mềm", async () => {
  const { user } = open();
  await user.click(await screen.findByRole("button", { name: "Xem bản đồ doanh nghiệp" }));
  const map = await screen.findByRole("region", { name: "Bản đồ doanh nghiệp" });
  for (const x of [...Object.values(DOC.workflows!), ...Object.values(DOC.systems)]) expect(within(map).getAllByText(x.name).length).toBeGreaterThan(0);
});
