import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { CATALOG, business, mockFetch } from "../testing";
import { CreateBusiness } from "./CreateBusiness";


test("create form suggests slug and shows 409 message", async () => {
  const { calls } = mockFetch([
    { path: "/api/catalog", body: CATALOG },
    { method: "POST", path: "/api/businesses", status: 409, body: { detail: "Tên miền con này đã được dùng" } },
  ]);
  render(<CreateBusiness onCreated={() => {}} />);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Tên doanh nghiệp"), "Công ty Đức Anh");
  expect(screen.getByLabelText("Tên miền con")).toHaveValue("cong-ty-duc-anh");
  await user.click(await screen.findByLabelText("Bán buôn"));
  await user.click(screen.getByLabelText("Bán hàng"));
  await user.click(screen.getByRole("button", { name: "Tạo doanh nghiệp" }));
  expect(await screen.findByText("Tên miền con này đã được dùng")).toBeInTheDocument();
  const post = calls.find((c) => c.method === "POST");
  expect(post?.body).toEqual({
    name: "Công ty Đức Anh", slug: "cong-ty-duc-anh", business_types: ["wholesale"], modules: ["sales"],
  });
});

test("slug edited by hand is no longer overwritten by the name", async () => {
  mockFetch([{ path: "/api/catalog", body: CATALOG }]);
  render(<CreateBusiness onCreated={() => {}} />);
  const user = userEvent.setup();
  const slug = screen.getByLabelText("Tên miền con");
  await user.type(slug, "rieng");
  await user.type(screen.getByLabelText("Tên doanh nghiệp"), "Công ty Đức Anh");
  expect(slug).toHaveValue("rieng");
});

test("successful create calls onCreated with the slug", async () => {
  mockFetch([
    { path: "/api/catalog", body: CATALOG },
    { method: "POST", path: "/api/businesses", status: 201, body: business({ status: "draft" }) },
  ]);
  const onCreated = vi.fn();
  render(<CreateBusiness onCreated={onCreated} />);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Tên doanh nghiệp"), "Công ty Đức Anh");
  await user.type(screen.getByLabelText("Email quản trị"), "a@duc-anh.vn");
  await user.click(await screen.findByLabelText("Bán buôn"));
  await user.click(screen.getByLabelText("Bán hàng"));
  await user.click(screen.getByRole("button", { name: "Tạo doanh nghiệp" }));
  await vi.waitFor(() => expect(onCreated).toHaveBeenCalledWith("duc-anh"));
});

const LOCAL = { key: "local", name: "Máy này", country: "VN", is_default: true };

test("chỉ có một server thì form tạo không hỏi server", async () => {
  mockFetch([{ path: "/api/catalog", body: CATALOG }, { path: "/api/servers", body: [LOCAL] }]);
  render(<CreateBusiness onCreated={() => {}} />);
  await screen.findByLabelText("Bán buôn");
  expect(screen.queryByLabelText("Server")).toBeNull();
});

test("nhiều server: chọn sẵn mặc định, server ngoài Việt Nam không chọn được, gửi server đã chọn", async () => {
  const { calls } = mockFetch([
    { path: "/api/catalog", body: CATALOG },
    { path: "/api/servers", body: [
      { key: "hn-1", name: "Hà Nội 1", country: "VN", is_default: false }, LOCAL,
      { key: "sg", name: "Singapore", country: "SG", is_default: false },
    ] },
    { method: "POST", path: "/api/businesses", status: 201, body: business({ status: "draft" }) },
  ]);
  render(<CreateBusiness onCreated={() => {}} />);
  const user = userEvent.setup();
  const select = await screen.findByLabelText("Server");
  expect(select).toHaveValue("local");
  expect(screen.getByRole("option", { name: /Singapore/ })).toBeDisabled();
  await user.selectOptions(select, "hn-1");
  await user.type(screen.getByLabelText("Tên doanh nghiệp"), "Công ty Đức Anh");
  await user.click(await screen.findByLabelText("Bán buôn"));
  await user.click(screen.getByLabelText("Bán hàng"));
  await user.click(screen.getByRole("button", { name: "Tạo doanh nghiệp" }));
  expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ server: "hn-1" });
});

test("chọn mẫu ngành thì không phải chọn loại hình và phân hệ", async () => {
  const { calls } = mockFetch([
    { path: "/api/catalog", body: CATALOG },
    { path: "/api/templates", body: [{ key: "ban-le", version: 1, name: "Bán lẻ", description: "Vài cửa hàng", origin: "Rút từ bản ví dụ", todo: [] }] },
    { method: "POST", path: "/api/businesses", status: 201, body: business({ status: "draft" }) },
  ]);
  render(<CreateBusiness onCreated={() => {}} />);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Tên doanh nghiệp"), "Tạp hóa Lan");
  await user.click(await screen.findByLabelText("Mẫu Bán lẻ"));
  expect(screen.getByText("Vài cửa hàng")).toBeInTheDocument();
  expect(screen.queryByText("Phân hệ")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Tạo doanh nghiệp" }));
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Tạp hóa Lan", slug: "tap-hoa-lan", template: "ban-le" });
});
