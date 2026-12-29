import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LAN, business, design, mockFetch } from "../testing";
import { BusinessDetail } from "./BusinessDetail";

afterEach(() => vi.useRealTimers());

test("detail shows error reason and retry calls /retry", async () => {
  const { calls } = mockFetch([
    { path: "/api/businesses/duc-anh", body: business({ status: "error", status_reason: "Cannot connect to the Docker daemon" }) },
    { method: "POST", path: "/api/businesses/duc-anh/retry", status: 202, body: business({ status: "provisioning" }) },
  ]);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  expect(await screen.findByText("Lỗi")).toBeInTheDocument();
  expect(screen.getByText("Cannot connect to the Docker daemon")).toBeInTheDocument();
  await userEvent.setup().click(screen.getByRole("button", { name: "Thử lại" }));
  expect(calls.some((c) => c.method === "POST" && c.path === "/api/businesses/duc-anh/retry")).toBe(true);
  expect(await screen.findByText("Đang tạo")).toBeInTheDocument();
});

test("draft shows publish button that posts /publish", async () => {
  const { calls } = mockFetch([
    { path: "/api/businesses/duc-anh", body: business({ status: "draft" }) },
    { path: "/api/businesses/duc-anh/design", body: design() },
    { method: "POST", path: "/api/businesses/duc-anh/publish", status: 202, body: business({ status: "provisioning" }) },
  ]);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  await userEvent.setup().click(await screen.findByRole("button", { name: "Phát hành" }));
  expect(calls.some((c) => c.method === "POST" && c.path === "/api/businesses/duc-anh/publish")).toBe(true);
  expect(await screen.findByText("Đang tạo")).toBeInTheDocument();
});

test("detail polls every 2s while provisioning and shows link when running", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const routes = [{ path: "/api/businesses/duc-anh", body: business({ status: "provisioning" }) as unknown }];
  const { calls } = mockFetch(routes);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  expect(await screen.findByText("Đang tạo")).toBeInTheDocument();
  const gets = () => calls.filter((c) => c.path === "/api/businesses/duc-anh").length;
  const before = gets();
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(gets()).toBe(before + 1);
  routes[0].body = business({ status: "running", url: "http://127.0.0.1:20000" });
  await act(() => vi.advanceTimersByTimeAsync(2000));
  const link = await screen.findByRole("link", { name: "Mở bản chạy" });
  expect(link).toHaveAttribute("href", "http://127.0.0.1:20000");
  const after = gets();
  await act(() => vi.advanceTimersByTimeAsync(6000));
  expect(gets()).toBe(after); // đã chạy thì thôi hỏi
});
