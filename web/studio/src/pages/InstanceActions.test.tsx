import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LAN, business, mockFetch } from "../testing";
import { BusinessDetail } from "./BusinessDetail";

const URL_ = "/api/businesses/duc-anh";

function open(instance: Parameters<typeof business>[0], more: Parameters<typeof mockFetch>[0] = []) {
  const mock = mockFetch([{ path: URL_, body: business({ url: "http://127.0.0.1:20000", ...instance }) }, ...more]);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  return { ...mock, user: userEvent.setup() };
}

async function actions() {
  const group = within(await screen.findByRole("group", { name: "Thao tác" }));
  return [...group.queryAllByRole("link"), ...group.queryAllByRole("button")];
}

test.each([
  ["draft", ["Phát hành", "Gỡ"]],
  ["running", ["Mở bản chạy", "Nâng cấp", "Tạm dừng", "Khôi phục", "Gỡ"]],
  ["paused", ["Chạy lại", "Gỡ"]],
  ["removed", ["Dựng lại", "Xóa hẳn"]],
  ["error", ["Thử lại", "Khôi phục", "Gỡ"]],
])("nút theo trạng thái %s", async (status, names) => {
  open({ status });
  expect((await actions()).map((x) => x.textContent)).toEqual(names);
});

test("đang có thao tác thì mọi nút đều tắt", async () => {
  open({ status: "running", operation: "pause" });
  expect(await screen.findByText("Đang tạm dừng")).toBeInTheDocument();
  const buttons = (await actions()).filter((x) => x.tagName === "BUTTON");
  expect(buttons.length).toBeGreaterThan(0);
  for (const b of buttons) expect(b).toBeDisabled();
});

test.each([["Tạm dừng", "running", "pause"], ["Chạy lại", "paused", "resume"], ["Dựng lại", "removed", "rebuild"]])(
  "%s gọi đúng đường vào", async (label, status, path) => {
    const { calls, user } = open({ status }, [
      { method: "POST", path: `${URL_}/${path}`, status: 202, body: business({ status, operation: path }) },
    ]);
    await user.click(await screen.findByRole("button", { name: label }));
    expect(calls.some((c) => c.method === "POST" && c.path === `${URL_}/${path}`)).toBe(true);
  });

test("Nâng cấp chỉ bật khi có bản mới, và nói rõ từ bản nào lên bản nào", async () => {
  const { user, calls } = open({ status: "running", bundle_version: "0.1.0", latest_version: "0.2.0", upgrade_available: true }, [
    { method: "POST", path: `${URL_}/upgrade`, status: 202, body: business({ status: "upgrading", operation: "upgrade" }) },
  ]);
  expect(await screen.findByText("0.1.0, có bản mới 0.2.0")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Nâng cấp" }));
  expect(calls.some((c) => c.path === `${URL_}/upgrade`)).toBe(true);
  expect(await screen.findByText("Đang nâng cấp")).toBeInTheDocument();
});

test("đang ở bản mới nhất thì Nâng cấp tắt", async () => {
  open({ status: "running" });
  expect(await screen.findByRole("button", { name: "Nâng cấp" })).toBeDisabled();
});

test("trung tâm đang ở bản cũ hơn thì không mời nâng cấp", async () => {
  open({ status: "running", bundle_version: "0.2.0", latest_version: "0.1.0" });
  expect(await screen.findByRole("button", { name: "Nâng cấp" })).toBeDisabled();
  expect(screen.getByText("0.2.0")).toBeInTheDocument();
});

test("Gỡ: nói rõ hậu quả, gõ tên rồi mới gửi", async () => {
  const { user, calls } = open({ status: "running" }, [
    { method: "POST", path: `${URL_}/remove`, status: 202, body: business({ status: "running", operation: "remove" }) },
  ]);
  await user.click(await screen.findByRole("button", { name: "Gỡ" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/Dữ liệu được giữ 30 ngày/)).toBeInTheDocument();
  await user.type(dialog.getByRole("textbox"), "Công ty Đức Anh");
  await user.click(dialog.getByRole("button", { name: "Gỡ" }));
  expect(calls.find((c) => c.path === `${URL_}/remove`)?.body).toEqual({ confirm_name: "Công ty Đức Anh" });
  expect(await screen.findByText("Đang gỡ")).toBeInTheDocument();
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("đã lùi bản: hiện lý do dù trạng thái là Đang chạy", async () => {
  open({ status: "running", status_reason: "Nâng lên 0.2.0 không được, đã lùi về 0.1.0. api thoát mã 1" });
  expect(await screen.findByText("Đang chạy")).toBeInTheDocument();
  expect(screen.getByText(/đã lùi về 0.1.0/)).toBeInTheDocument();
});

test("Xóa hẳn bị tắt trước hạn và ghi rõ ngày", async () => {
  open({ status: "removed", removed_at: "2090-01-01T03:00:00Z", purge_after: "2090-01-31T03:00:00Z" });
  expect(await screen.findByRole("button", { name: "Xóa hẳn" })).toBeDisabled();
  expect(screen.getByText(/xóa hẳn được từ 31\/01\/2090/)).toBeInTheDocument();
});

test("Xóa hẳn quá hạn: nói rõ không lấy lại được", async () => {
  const { user, calls } = open({ status: "removed", purge_after: "2020-01-31T03:00:00Z" }, [
    { method: "POST", path: `${URL_}/purge`, status: 202, body: business({ status: "removed", operation: "purge" }) },
  ]);
  await user.click(await screen.findByRole("button", { name: "Xóa hẳn" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/Xóa cả dữ liệu và bản sao lưu, không lấy lại được/)).toBeInTheDocument();
  await user.type(dialog.getByRole("textbox"), "Công ty Đức Anh");
  await user.click(dialog.getByRole("button", { name: "Xóa hẳn" }));
  expect(calls.some((c) => c.path === `${URL_}/purge`)).toBe(true);
});

test("đã xóa hẳn thì không còn nút Xóa hẳn", async () => {
  open({ status: "removed", purged_at: "2027-01-31T03:00:00Z" });
  expect(await screen.findByText(/Dữ liệu đã được xóa hẳn/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Xóa hẳn" })).toBeNull();
});

test("BA không thấy Xóa hẳn", async () => {
  mockFetch([{ path: URL_, body: { ...business({ status: "removed", purge_after: "2020-01-31T03:00:00Z" }), can_purge: false } }]);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  expect((await actions()).map((x) => x.textContent)).toEqual(["Dựng lại"]);
  expect(screen.queryByText(/xóa hẳn được từ/)).toBeNull();
});
