import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import example from "../../../../../schemas/blueprint/v1/examples/minh-phat.json?raw";
import type { Doc, Proposal, Turn } from "../../api";
import { CATALOG, KNOWN, design, mockFetch, type Route } from "../../testing";
import { Accounts } from "../Accounts";
import { DraftPages } from "./DraftPages";

const DOC = JSON.parse(example) as Doc, AT = "/api/businesses/duc-anh";
const STATUS = { key: false, down: null, spent_vnd: 0, month_vnd: 1_000_000 };
const PROPOSAL: Proposal = {
  reason: "Nới mức tự duyệt", document: "Quy chế bán hàng", clause: "4.2", findings: [], tests: [], stale: false,
  changes: [{ section: "params", name: "Mức chiết khấu tự duyệt", kind: "changed", details: [{ where: "Mặc định", before: "5", after: "6" }], more: 0 }],
};
const turn = (over: Partial<Turn> = {}, proposal: Partial<Proposal> | null = {}): Turn => ({
  id: "t1", asked_at: "2026-12-31T02:00:00Z", question: "cho tự duyệt tới 6%", status: "done", steps: ["Đọc bản nháp"], said: "Bạn xem đề xuất", fake: false,
  proposal: proposal && { ...PROPOSAL, ...proposal }, decided: null, ...over });

async function open(turns: Turn[], more: Route[] = [], status = STATUS) {
  const routes: Route[] = [...more, { path: `${AT}/design/doc`, body: { revision: 1, doc: DOC } }, { path: `${AT}/design`, body: design() }, { path: "/api/catalog", body: CATALOG }, { path: "/api/catalog/design", body: KNOWN },
    { path: "/api/assistant", body: status }, { path: `${AT}/assist`, body: turns }, { method: "POST", path: `${AT}/assist`, status: 202, body: turn({ status: "running" }, null) },
    { method: "POST", path: `${AT}/assist/t1/accept`, body: { revision: 2, doc: DOC } }, { method: "POST", path: `${AT}/assist/t1/drop`, status: 204 }];
  const { calls } = mockFetch(routes);
  render(<DraftPages slug="duc-anh" step="to-chuc" />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Trợ lý" }));
  return { user, calls, routes, panel: within(await screen.findByRole("complementary", { name: "Trợ lý thiết kế" })), posts: () => calls.filter((c) => c.method === "POST").map((c) => c.path) };
}

test("gửi câu hỏi rồi xóa ô viết", async () => {
  const { user, panel, calls } = await open([]);
  await user.type(panel.getByLabelText("Bạn muốn đổi gì?"), "cho tự duyệt tới 6%");
  await user.click(panel.getByRole("button", { name: "Gửi" }));
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ question: "cho tự duyệt tới 6%" });
  await waitFor(() => expect(panel.getByLabelText("Bạn muốn đổi gì?")).toHaveValue(""));
  expect(panel.getByText(/AI giả trả lời/)).toBeInTheDocument();
});

test("câu bị từ chối thì giữ chữ đã viết và nói vì sao", async () => {
  const { user, panel } = await open([], [{ method: "POST", path: `${AT}/assist`, status: 422, body: { detail: "Trong câu có số điện thoại" } }]);
  await user.type(panel.getByLabelText("Bạn muốn đổi gì?"), "gọi chị Hoa");
  await user.click(panel.getByRole("button", { name: "Gửi" }));
  expect(await panel.findByRole("alert")).toHaveTextContent("số điện thoại");
  expect(panel.getByLabelText("Bạn muốn đổi gì?")).toHaveValue("gọi chị Hoa");
});

test("xem khác biệt, nguồn, rồi nhận vào bản nháp", async () => {
  const { user, panel, posts, calls } = await open([turn()]);
  const box = within(await panel.findByRole("region", { name: "Đề xuất" }));
  expect(box.getByText("Sửa tham số: Mức chiết khấu tự duyệt")).toHaveTextContent("Mặc định: 5 → 6");
  expect(box.getByText("Theo Quy chế bán hàng, điều 4.2")).toBeInTheDocument();
  const reads = calls.filter((c) => c.path === `${AT}/design/doc`).length;
  await user.click(box.getByRole("button", { name: "Nhận" }));
  expect(await panel.findByText(/chưa đổi cho tới khi phát hành/)).toBeInTheDocument();
  expect(posts()).toEqual([`${AT}/assist/t1/accept`]);
  await waitFor(() => expect(calls.filter((c) => c.path === `${AT}/design/doc`).length).toBe(reads + 1));
});

test("mục mới thêm thì xem được nội dung", async () => {
  const details = ["Tên", "Loại", "Áp dụng", "Văn bản", "Điều khoản"].map((where) => ({ where, before: null, after: `giá trị ${where}` }));
  const { panel } = await open([turn({}, { changes: [{ section: "rules", name: "Đơn gấp", kind: "added", details, more: 0 }] })]);
  expect(await panel.findByText("Xem nội dung")).toBeInTheDocument();
  expect(panel.getByText("Loại: giá trị Loại")).toBeInTheDocument();
});

test("bỏ đề xuất thì không đụng tới bản nháp", async () => {
  const { user, panel, posts } = await open([turn()]);
  await user.click(await panel.findByRole("button", { name: "Bỏ" }));
  expect(posts()).toEqual([`${AT}/assist/t1/drop`]);
});

test("lỗi mới và kịch bản hỏng hiện trước khi nhận", async () => {
  const { panel } = await open([turn({}, { findings: [{ code: "K10", message: "rule_discount_approval: sai", blocking: true }], tests: [{ name: "Đúng 5%", wrong: ["thực tế cần duyệt"] }] })]);
  expect(await panel.findByText("Sinh ra 1 lỗi phải sửa")).toBeInTheDocument();
  expect(panel.getByText("Đúng 5%: thực tế cần duyệt")).toBeInTheDocument();
});

test("đề xuất đã cũ chỉ còn nút hỏi lại", async () => {
  const { user, panel, calls } = await open([turn({}, { stale: true })]);
  await user.click(await panel.findByRole("button", { name: "Hỏi lại" }));
  expect(panel.queryByRole("button", { name: "Nhận" })).toBeNull();
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ question: "cho tự duyệt tới 6%" });
});

test("đang trả lời thì hiện việc đang làm và chưa gửi câu khác được", async () => {
  const { user, panel } = await open([turn({ status: "running", said: null }, null)]);
  expect(await panel.findByRole("status")).toHaveTextContent("Đọc bản nháp…");
  await user.type(panel.getByLabelText("Bạn muốn đổi gì?"), "nữa");
  expect(panel.getByRole("button", { name: "Gửi" })).toBeDisabled();
});

test("Studio chưa có phần AI thì nói rõ", async () => {
  const { panel } = await open([], [], { ...STATUS, down: "Studio này chưa cài phần AI" } as never);
  expect(await panel.findByRole("alert")).toHaveTextContent("chưa cài phần AI");
});

const SIDES = [{ id: "anthropic", label: "Anthropic", model: "claude-opus-5-6", key: true }, { id: "openai", label: "OpenAI", model: "gpt-6.2-sol", key: false }, { id: "gemini", label: "Google Gemini", model: "gemini-4-carbon", key: true }];
async function openKeys(routes: Route[]) {
  const { calls } = mockFetch([{ path: "/api/users", body: [] }, { path: "/api/assistant", body: { ...STATUS, key: true, provider: "anthropic", providers: SIDES } }, ...routes]);
  render(<Accounts me={{ email: "a@example.vn", name: "", is_admin: true }} />);
  await screen.findByRole("radio", { name: /Anthropic/ });
  return { calls, user: userEvent.setup() };
}

test("quản trị lưu khóa của một bên khác, khóa không hiện lại", async () => {
  const { calls, user } = await openKeys([{ method: "PUT", path: "/api/assistant/key", body: { ...STATUS, key: true, provider: "openai", providers: SIDES.map((p) => ({ ...p, key: true })) } }]);
  expect(screen.getByText(/Anthropic đang trả lời/)).toBeInTheDocument();
  await user.click(screen.getByRole("radio", { name: /OpenAI/ }));
  expect(screen.getByText(/được gửi cho OpenAI, ở ngoài Việt Nam/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("Khóa OpenAI"), "khoa-thu");
  await user.click(screen.getByRole("button", { name: "Lưu khóa" }));
  expect(await screen.findByText(/OpenAI đang trả lời/)).toBeInTheDocument();
  expect(screen.getByLabelText("Khóa OpenAI")).toHaveValue("");
  expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ key: "khoa-thu", provider: "openai" });
});

test("bên đã có khóa thì chuyển sang không phải dán lại, và bỏ được khóa của đúng bên đó", async () => {
  const { calls, user } = await openKeys([{ method: "PUT", path: "/api/assistant/provider", body: { ...STATUS, key: true, provider: "gemini", providers: SIDES } }, { method: "DELETE", path: "/api/assistant/key?provider=gemini", body: { ...STATUS, key: false, provider: "gemini", providers: SIDES.map((p) => ({ ...p, key: false })) } }]);
  await user.click(screen.getByRole("radio", { name: /Gemini/ }));
  expect(screen.getByText(/tài khoản trả tiền/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Dùng Google Gemini" }));
  expect(await screen.findByText(/Google Gemini đang trả lời/)).toBeInTheDocument();
  expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ provider: "gemini" });
  await user.click(screen.getByRole("button", { name: "Bỏ khóa" }));
  expect(await screen.findByText(/AI giả để tập dùng/)).toBeInTheDocument();
});
