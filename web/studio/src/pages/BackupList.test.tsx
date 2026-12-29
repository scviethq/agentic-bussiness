import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LAN, business, mockFetch } from "../testing";
import { BusinessDetail } from "./BusinessDetail";

const URL_ = "/api/businesses/duc-anh";
const BACKUPS = [
  { name: "20261227T100000Z-nang-cap.sql.gz", size: 2 * 1024 * 1024, taken_at: "2026-12-27T10:00:00Z", label: "nang-cap" },
  { name: "20261226T190000Z.sql.gz", size: 900, taken_at: "2026-12-26T19:00:00Z", label: null },
];

test("chọn một bản sao lưu, thấy mốc giờ sẽ mất, gõ tên rồi khôi phục", async () => {
  const { calls } = mockFetch([
    { path: URL_, body: business({ status: "running" }) },
    { path: `${URL_}/backups`, body: BACKUPS },
    { method: "POST", path: `${URL_}/restore`, status: 202, body: business({ status: "running", operation: "restore" }) },
  ]);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Khôi phục" }));
  const rows = (await screen.findAllByRole("row")).slice(1);
  expect(rows.map((r) => within(r).getAllByRole("cell").slice(0, 3).map((c) => c.textContent))).toEqual([
    ["17:00 27/12/2026", "Trước khi nâng cấp", "2 MB"],
    ["02:00 27/12/2026", "Hằng ngày", "1 KB"],
  ]);
  await user.click(within(rows[0]).getByRole("button"));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/Mọi thay đổi sau 17:00 27\/12\/2026 sẽ mất. Hệ thống sao lưu trước khi khôi phục/)).toBeInTheDocument();
  expect(dialog.getByText(/Chứng từ đã ghi sang phần mềm nguồn thì vẫn còn ở đó/)).toBeInTheDocument();
  await user.type(dialog.getByRole("textbox"), "Công ty Đức Anh");
  await user.click(dialog.getByRole("button", { name: "Khôi phục" }));
  expect(calls.find((c) => c.path === `${URL_}/restore`)?.body).toEqual({
    backup: "20261227T100000Z-nang-cap.sql.gz", confirm_name: "Công ty Đức Anh",
  });
  expect(await screen.findByText("Đang khôi phục")).toBeInTheDocument();
});

test("không đọc được danh sách thì nói lý do", async () => {
  mockFetch([
    { path: URL_, body: business({ status: "error" }) },
    { path: `${URL_}/backups`, status: 503, body: { detail: "Chưa đọc được danh sách sao lưu. hết giờ" } },
  ]);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  await userEvent.setup().click(await screen.findByRole("button", { name: "Khôi phục" }));
  expect(await screen.findByText(/hết giờ/)).toBeInTheDocument();
});
