import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { DesignOut } from "../api";
import { LAN, business, config, design, mockFetch, type Route } from "../testing";
import { BusinessDetail } from "./BusinessDetail";

const URL_ = "/api/businesses/duc-anh";
const RUNNING = business({ status: "running" });
const PUBLISHING = { method: "POST", path: `${URL_}/publish`, status: 202, body: business({ status: "running", operation: "release" }) };
const CHANGED = [{ section: "params", name: "Mức chiết khấu tự duyệt", kind: "changed" as const, details: [{ where: "Mặc định", before: "5", after: "7" }], more: 0 }];

async function open(over: Partial<DesignOut>, more: Route[] = [], b = RUNNING) {
  const mock = mockFetch([{ path: URL_, body: b }, { path: `${URL_}/design`, body: design(over) }, ...more]);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  const section = within(await screen.findByRole("region", { name: "Bản thiết kế" }));
  await section.findByRole("button", { name: "Phát hành" });
  return { ...mock, section, user: userEvent.setup() };
}

const sent = (calls: { method: string; path: string; body?: unknown }[], path: string) =>
  calls.filter((c) => c.method !== "GET" && c.path === `${URL_}/${path}`).map((c) => c.body);
const json = (value: unknown) => new File([JSON.stringify(value)], "ban.json", { type: "application/json" });

test("nói rõ khác gì với bản đang chạy, rồi phát hành", async () => {
  const { calls, section, user } = await open({ changes: [...CHANGED,
    { section: "rules", name: "Duyệt chi", kind: "added", details: [], more: 0 }, { section: "workflows", name: "Đơn cũ", kind: "removed", details: [], more: 0 }] }, [PUBLISHING]);
  expect(section.getByText(/Khác với bản 1 đang chạy/)).toBeInTheDocument();
  expect(section.getAllByRole("listitem").map((x) => x.textContent)).toEqual([
    "Sửa tham số: Mức chiết khấu tự duyệtMặc định: 5 → 7", "Mặc định: 5 → 7", "Thêm quy tắc: Duyệt chi", "Bỏ luồng: Đơn cũ"]);
  await user.click(section.getByRole("button", { name: "Phát hành" }));
  expect(sent(calls, "publish")).toEqual([{ revision: 3 }]);
  expect(await screen.findByText("Đang phát hành")).toBeInTheDocument();
});

test("còn lỗi phải sửa thì không phát hành được; điều nên xem thì gập lại", async () => {
  const { section } = await open({ changes: CHANGED, findings: [
    { code: "K25", message: "Kịch bản “8%” ra kết quả khác", blocking: true }, { code: "K13", message: "Vai trò chưa có việc", blocking: false }] });
  expect(section.getByRole("button", { name: "Phát hành" })).toBeDisabled();
  expect(section.getByText("Lỗi phải sửa (1)")).toBeInTheDocument();
  expect(section.getByText("Kịch bản “8%” ra kết quả khác")).toBeVisible();
  expect(section.getByText("Nên xem lại (1)").closest("details")).not.toHaveAttribute("open");
});

test("giống bản đang chạy thì không có gì để phát hành", async () => {
  const { section } = await open({});
  expect(section.getByText(/Bản nháp giống bản 1 đang chạy/)).toBeInTheDocument();
  expect(section.getByRole("button", { name: "Phát hành" })).toBeDisabled();
});

test.each([["paused", "Chạy lại"], ["removed", "Dựng lại"]])("%s thì phải %s trước rồi mới phát hành", async (status, first) => {
  const { section } = await open({ changes: CHANGED }, [], business({ status }));
  expect(section.getByRole("button", { name: "Phát hành" })).toBeDisabled();
  expect(section.getByText(new RegExp(`Hãy bấm ${first} trước`))).toBeInTheDocument();
});

test("tải file lên thay bản nháp", async () => {
  const doc = { schema_version: "1.3", business: {} };
  const { calls, section, user } = await open({}, [{ method: "PUT", path: `${URL_}/design/file`, body: design({ revision: 4, changes: CHANGED }) }]);
  await user.upload(section.getByLabelText("Tải file lên"), json(doc));
  expect(await section.findByText("Sửa tham số: Mức chiết khấu tự duyệt")).toBeInTheDocument();
  expect(sent(calls, "design/file")).toEqual([{ revision: 3, doc }]);
});

test.each([
  ["không phải JSON", new File(["đây là {"], "a.json"), /không phải file bản thiết kế/],
  ["JSON nhưng không phải bản thiết kế", json([1, 2]), /không phải file bản thiết kế/],
  ["quá 1 MB", new File(["x".repeat(1_000_001)], "a.json"), /lớn hơn 1 MB/],
])("file %s thì báo ngay, không gửi", async (_, file, message) => {
  const { calls, section, user } = await open({});
  await user.upload(section.getByLabelText("Tải file lên"), file);
  expect(await section.findByRole("alert")).toHaveTextContent(message);
  expect(sent(calls, "design/file")).toEqual([]);
});

test("file sai chỗ nào thì chỉ ra chỗ đó, và chọn lại được đúng file ấy sau khi sửa", async () => {
  const { calls, section, user } = await open({}, [{ method: "PUT", path: `${URL_}/design/file`, status: 422, body: {
    detail: { message: "File không đúng dạng bản thiết kế", problems: [{ path: "roles.role_x", message: "thiếu label" }] } } }]);
  const file = json({ schema_version: "1.3" });
  await user.upload(section.getByLabelText("Tải file lên"), file);
  expect(await section.findByRole("alert")).toHaveTextContent("File không đúng dạng bản thiết kế");
  expect(section.getByText("roles.role_x: thiếu label")).toBeInTheDocument();
  await user.upload(section.getByLabelText("Tải file lên"), file);
  expect(sent(calls, "design/file")).toHaveLength(2);
});

test("dùng mẫu thì hỏi lại, vì bản nháp đang có sẽ mất", async () => {
  const { calls, section, user } = await open({}, [{ method: "POST", path: `${URL_}/design/example`, body: design({ revision: 4, changes: CHANGED }) }]);
  await user.click(section.getByRole("button", { name: "Dùng mẫu Minh Phát" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/Bản nháp hiện tại sẽ bị thay/)).toBeInTheDocument();
  expect(sent(calls, "design/example")).toEqual([]);
  await user.click(dialog.getByRole("button", { name: "Thay bằng mẫu" }));
  expect(sent(calls, "design/example")).toEqual([{ revision: 3 }]);
  expect(await section.findByText("Sửa tham số: Mức chiết khấu tự duyệt")).toBeInTheDocument();
  expect(screen.queryByRole("dialog")).toBeNull();
});

const RELEASES = [
  { version: 2, created_at: "2026-12-29T03:00:00Z", created_by: "lan@example.vn", running: true, reason: null },
  { version: 1, created_at: "2026-12-28T03:00:00Z", created_by: "admin@example.vn", running: false, reason: null },
];

test("dùng lại bản cũ thì hỏi lại rồi gửi đúng số bản", async () => {
  const { calls, section, user } = await open({ releases: RELEASES }, [PUBLISHING]);
  const rows = section.getAllByRole("row").slice(1);
  expect(within(rows[0]).getByText("Đang chạy")).toBeInTheDocument();
  expect(within(rows[0]).queryByRole("button")).toBeNull();
  expect(within(rows[1]).getByRole("link", { name: "Tải xuống" })).toHaveAttribute("href", `${URL_}/releases/1/file`);
  await user.click(within(rows[1]).getByRole("button", { name: "Dùng lại bản này" }));
  const dialog = within(screen.getByRole("dialog", { name: "Dùng lại bản 1?" }));
  expect(dialog.getByText(/Bản nháp giữ nguyên/)).toBeInTheDocument();
  expect(dialog.getByRole("button", { name: "Dùng lại" })).toBeDisabled();
  await user.type(dialog.getByLabelText("Vì sao dùng lại"), " Tính sai chiết khấu ");
  await user.click(dialog.getByRole("button", { name: "Dùng lại" }));
  expect(sent(calls, "publish")).toEqual([{ version: 1, reason: "Tính sai chiết khấu" }]);
  expect(await screen.findByText("Đang phát hành")).toBeInTheDocument();
});

test("người khác vừa sửa bản nháp thì hiện bản của họ, chưa phát hành", async () => {
  const { calls, section, user } = await open({ changes: CHANGED }, [
    { method: "POST", path: `${URL_}/publish`, status: 409, body: { detail: "Bản nháp vừa có người sửa" } }]);
  calls.length = 0;
  await user.click(section.getByRole("button", { name: "Phát hành" }));
  expect(await screen.findByText("Bản nháp vừa có người sửa")).toBeInTheDocument();
  await waitFor(() => expect(calls.some((c) => c.method === "GET" && c.path === `${URL_}/design`)).toBe(true));
});

test("lần gửi trước không rõ kết quả thì nói ra, và gửi lại được bản đang chạy để bỏ nó", async () => {
  const releases = [{ ...RELEASES[0], running: false, reason: null }, { ...RELEASES[1], running: true, reason: null }];
  const { calls, section, user } = await open({ releases, unanswered: 2 }, [PUBLISHING]);
  expect(section.getByText(/Chưa rõ bản chạy đã nhận bản 2 chưa/)).toBeInTheDocument();
  const row = within(section.getAllByRole("row")[2]);
  await user.click(row.getByRole("button", { name: "Dùng lại bản này" }));
  await user.type(screen.getByLabelText("Vì sao dùng lại"), "Bỏ bản lỗi");
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Dùng lại" }));
  expect(sent(calls, "publish")).toEqual([{ version: 1, reason: "Bỏ bản lỗi" }]);
});

test("đang gửi thì chưa nói là không rõ kết quả", async () => {
  const { section } = await open({ releases: RELEASES, unanswered: 2 }, [], business({ status: "running", operation: "release" }));
  expect(section.queryByText(/Chưa rõ bản chạy/)).toBeNull();
});

test("đang có thao tác thì không phát hành hay dùng lại được, vẫn sửa được bản nháp", async () => {
  const { section } = await open({ releases: RELEASES, changes: CHANGED }, [], business({ status: "running", operation: "upgrade" }));
  for (const name of ["Phát hành", "Dùng lại bản này"]) expect(section.getByRole("button", { name })).toBeDisabled();
  expect(section.getByLabelText("Tải file lên")).toBeEnabled();
});

test("tải bản nháp xuống", async () => {
  const { section } = await open({});
  expect(section.getByRole("link", { name: "Tải file xuống" })).toHaveAttribute("href", `${URL_}/design/file`);
});

test("sửa mặc định của con số doanh nghiệp đang tự đặt thì nói trước là chưa có tác dụng", async () => {
  const { section } = await open({ changes: CHANGED }, [{ path: `${URL_}/config`, body: config({}, { held: ["Mức chiết khấu tự duyệt"] }) }]);
  expect(await section.findByText(/đang tự đặt Mức chiết khấu tự duyệt/)).toHaveTextContent("chưa có tác dụng");
});

test("mỗi khác biệt nói rõ chỗ nào, trước và sau; nhiều chỗ thì gập lại", async () => {
  const many = Array.from({ length: 5 }, (_, i) => ({ where: `Cột › ${i}`, before: null, after: "mới" }));
  const { section } = await open({ changes: [...CHANGED, { section: "views", name: "Đơn của tôi", kind: "changed", details: [...many], more: 3 }] });
  expect(await section.findByText(/Mặc định/)).toHaveTextContent("Mặc định: 5 → 7");
  expect(section.getByText("8 chỗ đổi")).toBeInTheDocument();
});

test("mẫu ngành có bản mới thì nhắc ngay ở trang doanh nghiệp", async () => {
  const { section } = await open({ template: { key: "ban-le", name: "Bán lẻ", version: 1, latest: 2 } });
  expect(section.getByRole("link", { name: "Mẫu đã có bản 2, xem khác gì" })).toHaveAttribute("href", "#/b/duc-anh/mau");
});
