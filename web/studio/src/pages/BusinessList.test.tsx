import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { business, mockFetch } from "../testing";
import { BusinessList } from "./BusinessList";

beforeEach(() => sessionStorage.setItem("controlToken", "tok"));
afterEach(() => vi.useRealTimers());

const old = { status: "running", bundle_version: "0.1.0", latest_version: "0.2.0", upgrade_available: true };
const ITEMS = [
  { ...business({ ...old, status: "paused" }), slug: "a", name: "Công ty A" },
  { ...business(old), slug: "b", name: "Công ty B" },
  { ...business({ ...old, operation: "pause" }), slug: "c", name: "Công ty C" },
  { ...business({ ...old, bundle_version: "0.2.0", upgrade_available: false }), slug: "d", name: "Công ty D" },
  { ...business(old), slug: "e", name: "Công ty E" },
];

test("Nâng cấp tất cả nói rõ bao nhiêu bản và bản nào thử trước", async () => {
  const { calls } = mockFetch([
    { path: "/api/businesses", body: ITEMS },
    { method: "POST", path: "/api/upgrades", status: 202, body: { target: "0.2.0", slugs: ["b", "e"] } },
  ]);
  render(<BusinessList onOpen={() => {}} onNew={() => {}} />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Nâng cấp tất cả" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/Nâng 2 bản chạy lên 0.2.0, lần lượt từng bản/)).toBeInTheDocument();
  expect(dialog.getByText(/Thử trước với Công ty B/)).toBeInTheDocument();
  await user.click(dialog.getByRole("button", { name: "Nâng cấp 2 bản" }));
  expect(calls.some((c) => c.method === "POST" && c.path === "/api/upgrades")).toBe(true);
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("không bản nào cần nâng thì không hiện nút", async () => {
  mockFetch([{ path: "/api/businesses", body: [ITEMS[3]] }]);
  render(<BusinessList onOpen={() => {}} onNew={() => {}} />);
  expect(await screen.findByText("Công ty D")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Nâng cấp tất cả" })).toBeNull();
});

test("danh sách hiện lý do và tự cập nhật", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const routes = [{ path: "/api/businesses", body: [ITEMS[1]] as unknown }];
  mockFetch(routes);
  render(<BusinessList onOpen={() => {}} onNew={() => {}} />);
  expect(await screen.findByText("Đang chạy")).toBeInTheDocument();
  routes[0].body = [business({ ...old, status_reason: "Nâng lên 0.2.0 không được, đã lùi về 0.1.0." })];
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(await screen.findByText(/đã lùi về 0.1.0/)).toBeInTheDocument();
});
