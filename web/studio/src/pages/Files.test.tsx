import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { FileFeed } from "../api";
import { business, mockFetch, type Route } from "../testing";
import { Files } from "./Files";

const PATH = "/api/businesses/duc-anh/files";
const DEBT: FileFeed = { system_id: "sys_5", system: "Excel kế toán", entity: "receivable", label: "Công nợ phải thu", every: "1d", loads: [
  { rows: 1200, loaded_by: "thu@example.vn", loaded_at: "2026-12-30T01:00:00Z", current: true, totals: [{ label: "Số tiền còn nợ", value: 1500000000, before: null }] },
  { rows: 9, loaded_by: "thu@example.vn", loaded_at: "2026-12-29T01:00:00Z", current: false, totals: [] }] };

function open(files: FileFeed[], more: Route[] = []) {
  const routes: Route[] = [{ path: PATH, body: { available: true, reason: null, files } }, ...more];
  const mock = mockFetch(routes);
  const { container } = render(<Files business={business({ status: "running" })} />);
  return { ...mock, container, routes, user: userEvent.setup() };
}

test("thấy file đang dùng, lấy đường dẫn rồi mở ở thẻ khác", async () => {
  const link = { url: "https://duc-anh.example.vn/nap-file.html#abc", expires_at: "2026-12-30T03:15:00Z" };
  const { calls, routes, user } = open([DEBT], [{ method: "POST", path: `${PATH}/link`, body: link }]);
  expect(await screen.findByText(/nạp lúc 08:00 30\/12\/2026, 1.200 dòng, tổng số tiền còn nợ 1.500.000.000/)).toBeInTheDocument();
  expect(screen.getByText("Từ Excel kế toán, nạp mỗi 1 ngày")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Nạp file mới" }));
  expect(calls.at(-1)!.body).toEqual({ system_id: "sys_5", entity: "receivable" });
  const a = await screen.findByRole("link", { name: "Mở trang nạp file" });
  expect(a).toHaveAttribute("href", link.url);
  expect(a).toHaveAttribute("rel", expect.stringContaining("noreferrer"));
  expect(screen.getByText("Dùng một lần, tới 10:15")).toBeInTheDocument();
  routes[0].body = { available: true, reason: null, files: [{ ...DEBT, loads: [{ ...DEBT.loads[0], rows: 1300, loaded_at: "2026-12-30T03:05:00Z" }] }] };
  act(() => { window.dispatchEvent(new Event("focus")); }); // nạp xong quay lại thẻ này
  expect(await screen.findByText(/1.300 dòng/)).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole("link", { name: "Mở trang nạp file" })).toBeNull()); // đường dẫn đã dùng
  expect(screen.getByRole("button", { name: "Nạp file mới" })).toBeInTheDocument();
});

test("chưa nạp lần nào thì nói quy tắc sẽ chặn", async () => {
  open([{ ...DEBT, loads: [] }]);
  expect(await screen.findByText(/Quy tắc cần số này sẽ chặn/)).toBeInTheDocument();
});

test("không có gì lấy từ file thì không hiện phần này", async () => {
  const { container, fn } = open([]);
  await vi.waitFor(() => expect(fn).toHaveBeenCalled());
  await act(async () => {});
  expect(container).toBeEmptyDOMElement();
});
